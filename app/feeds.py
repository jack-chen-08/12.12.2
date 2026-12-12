"""Feed 数据层 + RSS 2.0 / iTunes 渲染层。

设计要点（与订单 AC 对齐）：
- 渲染是**纯函数**：同一份数据永远渲染出同样的字节，因为 lastBuildDate 来自
  seed.json 而不是 datetime.now()。这是 If-None-Match / ETag 能稳定的前提。
- 文本节点全部交给 xml.etree 转义，所以标题含 & < > 时输出仍是合法 XML（AC4）。
- ETag = sha256(正文 bytes) 的前 16 位十六进制（订单硬性要求）。
- 下架（take_down）只改内存中的 offline 标记，下一次渲染 item 就从 Feed 里消失（AC2）。
"""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import xml.etree.ElementTree as ET

ITUNES_NS = "http://www.itunes.com/dtds/podcast-1.0.dtd"
DEFAULT_SEED = Path(__file__).resolve().parent.parent / "seed.json"

ET.register_namespace("itunes", ITUNES_NS)


def _it(tag: str) -> str:
    """iTunes 命名空间下的完整标签名。"""
    return f"{{{ITUNES_NS}}}{tag}"


def compute_etag(body: bytes) -> str:
    """订单要求：正文 sha256 前 16 位。"""
    return hashlib.sha256(body).hexdigest()[:16]


class FeedStore:
    """内存态 Feed 仓库；seed.json 是唯一数据来源。"""

    def __init__(self, data: Dict[str, Any]) -> None:
        self._data = copy.deepcopy(data)

    # ---------- 构造 ----------
    @classmethod
    def from_seed(cls, path: Optional[Path] = None) -> "FeedStore":
        seed_path = Path(path) if path is not None else DEFAULT_SEED
        with open(seed_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return cls(data)

    # ---------- 查询 ----------
    def languages(self) -> List[str]:
        return [feed["lang"] for feed in self._data["feeds"]]

    def feed(self, lang: str) -> Dict[str, Any]:
        for feed in self._data["feeds"]:
            if feed["lang"] == lang:
                return feed
        raise KeyError(lang)

    def items(self, lang: str, include_offline: bool = False) -> List[Dict[str, Any]]:
        items = self.feed(lang)["items"]
        if include_offline:
            return list(items)
        return [item for item in items if not item.get("offline")]

    def find_item(self, guid: str) -> Optional[Dict[str, Any]]:
        for feed in self._data["feeds"]:
            for item in feed["items"]:
                if item["guid"] == guid:
                    return item
        return None

    # ---------- 变更 ----------
    def take_down(self, guid: str) -> int:
        """下架一期节目；返回被改动的条数（0 或 1）。"""
        item = self.find_item(guid)
        if item is None:
            return 0
        item["offline"] = True
        return 1

    def restore(self, guid: str) -> int:
        item = self.find_item(guid)
        if item is None:
            return 0
        item["offline"] = False
        return 1

    # ---------- 渲染 ----------
    def render(self, lang: str) -> bytes:
        return render_feed(self.feed(lang), self.items(lang))

    def rendered(self, lang: str) -> Tuple[bytes, str]:
        """返回 (正文字节, etag)。"""
        body = self.render(lang)
        return body, compute_etag(body)


def render_feed(feed: Dict[str, Any], items: List[Dict[str, Any]]) -> bytes:
    """把一期栏目的数据渲染成 RSS 2.0 + iTunes 的 UTF-8 字节串。"""
    ch = feed["channel"]

    root = ET.Element("rss", {"version": "2.0"})
    channel = ET.SubElement(root, "channel")

    def text(tag: str, value: Any) -> None:
        el = ET.SubElement(channel, tag)
        el.text = "" if value is None else str(value)

    text("title", ch["title"])
    text("link", ch["link"])
    text("description", ch["description"])
    text("language", ch["language"])
    text("copyright", ch["copyright"])
    text("lastBuildDate", ch["lastBuildDate"])
    text("generator", "2722-podcast-rss/1.0 (FastAPI)")

    ET.SubElement(channel, _it("author")).text = ch["author"]
    ET.SubElement(channel, _it("explicit")).text = ch["explicit"]

    cat = ET.SubElement(channel, _it("category"), {"text": ch["category"]})
    if ch.get("subcategory"):
        ET.SubElement(cat, _it("category"), {"text": ch["subcategory"]})

    ET.SubElement(
        channel,
        _it("image"),
        {"href": ch["image"]["url"], "title": ch["image"]["title"], "link": ch["image"]["link"]},
    )

    for item in items:
        node = ET.SubElement(channel, "item")
        ET.SubElement(node, "title").text = item["title"]
        ET.SubElement(node, "link").text = item["link"]
        ET.SubElement(node, "guid", {"isPermaLink": "false"}).text = item["guid"]
        ET.SubElement(node, "pubDate").text = item["pubDate"]
        ET.SubElement(node, "description").text = item["description"]
        enc = item["enclosure"]
        ET.SubElement(
            node,
            "enclosure",
            {
                "url": enc["url"],
                "type": enc["type"],
                "length": str(enc["length"]),
            },
        )
        ET.SubElement(node, _it("duration")).text = item["duration"]
        ET.SubElement(node, _it("explicit")).text = item["explicit"]
        ET.SubElement(node, _it("author")).text = item.get("author", ch["author"])

    # 只为可读性加缩进：纯空白节点，不改变任何文本内容
    ET.indent(root, space="  ")
    payload = ET.tostring(root, encoding="utf-8")
    return b'<?xml version="1.0" encoding="UTF-8"?>\n' + payload


def main(argv: Optional[List[str]] = None) -> int:
    """命令行导出：python3 -m app.feeds <输出目录>"""
    import sys

    args = list(sys.argv[1:] if argv is None else argv)
    out_dir = Path(args[0]) if args else Path("docs/run/feeds")
    out_dir.mkdir(parents=True, exist_ok=True)
    store = FeedStore.from_seed()
    for lang in store.languages():
        body, etag = store.rendered(lang)
        target = out_dir / f"{lang}.xml"
        target.write_bytes(body)
        print(f"{target}  bytes={len(body)}  etag={etag}  items={len(store.items(lang))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
