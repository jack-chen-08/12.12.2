"""AC4：节目标题含 &、<、> 时，Feed 仍能被标准 XML 解析器解析。"""

from __future__ import annotations

import xml.etree.ElementTree as ET

SPECIAL_TITLE = "Q&A：<会员权益> 的「&」到底该怎么念"
IT = "{http://www.itunes.com/dtds/podcast-1.0.dtd}"


def test_feed_parses_with_stdlib_parser(client):
    resp = client.get("/feed/zh.xml")
    assert resp.status_code == 200

    # 标准库解析器（不是自写正则）能解析 -> AC4 的核心断言
    root = ET.fromstring(resp.content)
    assert root.tag == "rss"
    assert root.get("version") == "2.0"

    titles = [item.findtext("title") for item in root.findall("./channel/item")]
    assert len(titles) == 6
    assert SPECIAL_TITLE in titles


def test_special_chars_roundtrip_exactly(client):
    """转义必须是无损的：解析回来的字符串与 seed 里的原文逐字符相等。"""
    root = ET.fromstring(client.get("/feed/zh.xml").content)
    items = {item.findtext("guid"): item for item in root.findall("./channel/item")}
    item = items["urn:uuid:3f2a7c1e-9b4d-4a86-8e21-0c5d7b9a1e03"]

    assert item.findtext("title") == SPECIAL_TITLE
    assert item.findtext("description") == (
        "听众提问合集：A & B 双权益怎么组合？<分级> 会不会伤害老会员？5 > 3 的错觉从哪里来？"
    )
    assert item.findtext(f"{IT}duration") == "00:28:05"


def test_raw_body_contains_escaped_entities(client):
    body = client.get("/feed/zh.xml").content
    assert b"&amp;" in body
    assert b"&lt;" in body
    assert b"&gt;" in body
    # 标题原文里的 <会员权益> 绝不能裸着出现在 XML 里
    assert "<会员权益>".encode("utf-8") not in body  # 标题原文里的 < > 不能裸着出现


def test_channel_title_with_ampersand_parses(client):
    root = ET.fromstring(client.get("/feed/zh.xml").content)
    assert root.findtext("./channel/title") == "会员空间 · 中文声场 & 权益观察"


def test_en_feed_also_parses(client):
    root = ET.fromstring(client.get("/feed/en.xml").content)
    assert len(root.findall("./channel/item")) == 6
    assert root.findtext("./channel/title") == "Membership Spaces · English Feed"


def test_validator_accepts_feed_with_special_chars(client, tmp_path, validate_cli):
    """带 & < > 的 Feed 必须同时通过 validate_feed.py（AC1 与 AC4 的交叉验证）。"""
    target = tmp_path / "zh.xml"
    target.write_bytes(client.get("/feed/zh.xml").content)
    result = validate_cli(str(target))
    assert result.returncode == 0, result.stdout + result.stderr
    assert "RESULT: ALL PASSED (exit 0)" in result.stdout
