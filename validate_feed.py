#!/usr/bin/env python3
"""validate_feed.py —— RSS 2.0 + iTunes 播客 Feed 校验器（零第三方依赖）。

用法：
    python3 validate_feed.py docs/run/feeds/zh.xml docs/run/feeds/en.xml
    python3 validate_feed.py "docs/run/feeds/*.xml"

行为：
    * 用 xml.etree.ElementTree 解析（标准 XML 解析器，能解析是 AC4 的前提）
    * 逐项输出 [PASS]/[FAIL]，末尾给每个文件的小计与总计
    * 全部 PASS -> 退出码 0；任一 FAIL -> 退出码 1

检查项（每个 Feed）：
    xml.well_formed / rss.root_is_rss / rss.version_2_0 / rss.itunes_namespace
    channel.title, channel.link, channel.description, channel.language,
    channel.lastBuildDate, channel.itunes_author, channel.itunes_explicit,
    channel.itunes_image, channel.itunes_category
    items.present, items.guid_unique
    item[i].title, item[i].guid, item[i].pubDate, item[i].description,
    item[i].enclosure_url, item[i].enclosure_type, item[i].enclosure_length,
    item[i].itunes_duration
"""

from __future__ import annotations

import glob
import re
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from email.utils import parsedate_to_datetime
from typing import List, Optional, Sequence

ITUNES_NS = "http://www.itunes.com/dtds/podcast-1.0.dtd"
IT = f"{{{ITUNES_NS}}}"

# RFC 822 / RFC 2822 日期时间：Thu, 10 Dec 2026 09:30:00 +0000
RFC822_RE = re.compile(
    r"^(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun), "
    r"(?:0[1-9]|[12]\d|3[01]) "
    r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) "
    r"\d{4} "
    r"(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d "
    r"[+-]\d{4}$"
)

# iTunes duration: HH:MM:SS / MM:SS / 纯秒数
DURATION_RE = re.compile(r"^(?:\d{1,3}:[0-5]\d:[0-5]\d|[0-5]?\d:[0-5]\d|\d+)$")

# enclosure 的 type 必须是合法 MIME
MIME_RE = re.compile(r"^[a-z0-9][a-z0-9!#$&^_.+-]*/[a-z0-9][a-z0-9!#$&^_.+-]*$")

URL_RE = re.compile(r"^https?://[^\s/$.?#][^\s]*$")


@dataclass
class Check:
    name: str
    ok: bool
    detail: str


@dataclass
class FeedReport:
    path: str
    checks: List[Check] = field(default_factory=list)

    def add(self, name: str, ok: bool, detail: str) -> None:
        self.checks.append(Check(name, ok, detail))

    @property
    def passed(self) -> int:
        return sum(1 for c in self.checks if c.ok)

    @property
    def failed(self) -> int:
        return sum(1 for c in self.checks if not c.ok)

    @property
    def total(self) -> int:
        return len(self.checks)

    def status_of(self, name: str) -> Optional[bool]:
        for c in self.checks:
            if c.name == name:
                return c.ok
        return None

    def failed_names(self) -> List[str]:
        return [c.name for c in self.checks if not c.ok]


def _short(value: object, limit: int = 56) -> str:
    text = "" if value is None else str(value)
    text = text.replace("\n", " ").strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _text(el, path: str) -> Optional[str]:
    node = el.find(path)
    if node is None or node.text is None:
        return None
    return node.text.strip()


def _is_http_url(value: Optional[str]) -> bool:
    return bool(value) and bool(URL_RE.match(value))


def check_tree(root: ET.Element, report: FeedReport) -> None:
    """对已解析的 XML 树做结构与内容检查。"""
    # ---- RSS 版本 / 命名空间 ----
    report.add("rss.root_is_rss", root.tag == "rss", f"root=<{root.tag}>")
    report.add(
        "rss.version_2_0",
        root.get("version") == "2.0",
        f"version={_short(root.get('version'))}",
    )
    itunes_el = root.find(f"channel/{IT}author")
    report.add(
        "rss.itunes_namespace",
        itunes_el is not None,
        f"channel/itunes:author found={itunes_el is not None}",
    )

    channel = root.find("channel")
    if channel is None:
        report.add("channel.present", False, "no <channel> element")
        return
    report.add("channel.present", True, "ok")

    # ---- channel 必填项（RSS 2.0 规范：title/link/description 必填）----
    for tag in ("title", "link", "description", "language", "lastBuildDate"):
        value = _text(channel, tag)
        report.add(f"channel.{tag}", bool(value), _short(value))

    channel_link = _text(channel, "link")
    report.add("channel.link_is_url", _is_http_url(channel_link), _short(channel_link))

    # ---- channel 级 iTunes 标签 ----
    report.add("channel.itunes_author", bool(_text(channel, f"{IT}author")), _short(_text(channel, f"{IT}author")))
    report.add(
        "channel.itunes_explicit",
        _text(channel, f"{IT}explicit") in {"yes", "no", "true", "false"},
        _short(_text(channel, f"{IT}explicit")),
    )
    image_el = channel.find(f"{IT}image")
    image_href = image_el.get("href") if image_el is not None else None
    report.add("channel.itunes_image", _is_http_url(image_href), _short(image_href))
    report.add(
        "channel.itunes_category",
        channel.find(f"{IT}category") is not None,
        _short((channel.find(f"{IT}category").get("text") if channel.find(f"{IT}category") is not None else None)),
    )

    last_build = _text(channel, "lastBuildDate")
    report.add(
        "channel.lastBuildDate_rfc822",
        bool(last_build) and bool(RFC822_RE.match(last_build)),
        _short(last_build),
    )

    # ---- item ----
    items = channel.findall("item")
    report.add("items.present", len(items) > 0, f"count={len(items)}")

    guids = []
    for idx, item in enumerate(items):
        p = f"item[{idx}]"

        title = _text(item, "title")
        report.add(f"{p}.title", bool(title), _short(title))

        guid = _text(item, "guid")
        report.add(f"{p}.guid", bool(guid), _short(guid))
        if guid:
            guids.append(guid)

        pub = _text(item, "pubDate")
        ok = bool(pub) and bool(RFC822_RE.match(pub))
        if ok:  # 正则过了再用标准库复验一次，防止 31 Feb 这类假日期
            try:
                parsedate_to_datetime(pub)
            except (TypeError, ValueError):
                ok = False
        report.add(f"{p}.pubDate", ok, _short(pub))

        desc = _text(item, "description")
        report.add(f"{p}.description", bool(desc), _short(desc))

        enc = item.find("enclosure")
        if enc is None:
            report.add(f"{p}.enclosure_url", False, "no <enclosure>")
            report.add(f"{p}.enclosure_type", False, "no <enclosure>")
            report.add(f"{p}.enclosure_length", False, "no <enclosure>")
        else:
            url = enc.get("url")
            mime = enc.get("type")
            length = enc.get("length")
            report.add(f"{p}.enclosure_url", _is_http_url(url), _short(url))
            report.add(f"{p}.enclosure_type", bool(mime) and bool(MIME_RE.match(mime)), _short(mime))
            length_ok = bool(length) and length.isdigit() and int(length) > 0
            report.add(f"{p}.enclosure_length", length_ok, _short(length))

        duration = _text(item, f"{IT}duration")
        report.add(
            f"{p}.itunes_duration",
            bool(duration) and bool(DURATION_RE.match(duration)),
            _short(duration),
        )

    dup = len(guids) != len(set(guids))
    report.add(
        "items.guid_unique",
        not dup,
        f"{len(guids)} guids / {len(set(guids))} unique",
    )


def check_file(path: str) -> FeedReport:
    """校验单个 Feed 文件，返回报告（不打印）。"""
    report = FeedReport(path=path)
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
    except OSError as exc:
        report.add("xml.well_formed", False, f"cannot read: {exc}")
        return report

    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        report.add("xml.well_formed", False, f"ParseError: {exc}")
        return report

    report.add("xml.well_formed", True, f"parsed, {len(raw)} bytes")
    check_tree(root, report)
    return report


def print_report(report: FeedReport, out=sys.stdout) -> None:
    print(f"=== {report.path} ===", file=out)
    width = max((len(c.name) for c in report.checks), default=10)
    for c in report.checks:
        flag = "PASS" if c.ok else "FAIL"
        print(f"  [{flag}] {c.name.ljust(width)}  {c.detail}", file=out)
    print(
        f"  -- {report.total} checks: {report.passed} passed, {report.failed} failed",
        file=out,
    )
    print(file=out)


def main(argv: Sequence[str]) -> int:
    args = [a for a in argv if a not in ("-v", "--verbose")]
    paths: List[str] = []
    for a in args:
        matches = sorted(glob.glob(a)) if any(ch in a for ch in "*?[") else [a]
        if not matches:
            print(f"validate_feed: no such file: {a}", file=sys.stderr)
        paths.extend(matches)

    if not paths:
        print(__doc__.strip().splitlines()[2], file=sys.stderr)
        print("validate_feed: no input files", file=sys.stderr)
        return 1

    reports = []
    for path in paths:
        report = check_file(path)
        print_report(report)
        reports.append(report)

    total = sum(r.total for r in reports)
    passed = sum(r.passed for r in reports)
    failed = sum(r.failed for r in reports)

    print("-" * 64)
    for r in reports:
        verdict = "PASS" if r.failed == 0 else "FAIL"
        print(f"{r.path}: {r.total} checks, {r.passed} passed, {r.failed} failed -> {verdict}")
    print(f"TOTAL: {len(reports)} feed(s), {total} checks, {passed} passed, {failed} failed")
    if failed:
        print(f"RESULT: FAILED (exit 1). failing checks: "
              f"{[f'{r.path}:{n}' for r in reports for n in r.failed_names()]}")
        return 1
    print("RESULT: ALL PASSED (exit 0)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
