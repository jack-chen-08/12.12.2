"""AC2：节目下架后重新请求 Feed，该期 item 消失。"""

from __future__ import annotations

import xml.etree.ElementTree as ET

IT = "{http://www.itunes.com/dtds/podcast-1.0.dtd}"

ZH_EP02_GUID = "urn:uuid:3f2a7c1e-9b4d-4a86-8e21-0c5d7b9a1e02"
EN_EP04_GUID = "urn:uuid:7b41d0a2-5c7e-4f13-9a6d-2e8f1c3b7a04"


def _guids(body: bytes):
    root = ET.fromstring(body)
    return [item.findtext("guid") for item in root.findall("./channel/item")]


def test_zh_feed_has_six_items_before_takedown(client):
    resp = client.get("/feed/zh.xml")
    assert resp.status_code == 200
    guids = _guids(resp.content)
    assert len(guids) == 6
    assert ZH_EP02_GUID in guids


def test_takedown_removes_item_and_changes_etag(client, store):
    before = client.get("/feed/zh.xml")
    assert before.status_code == 200
    assert len(_guids(before.content)) == 6
    etag_before = before.headers["ETag"]

    removed = store.take_down(ZH_EP02_GUID)
    assert removed == 1

    after = client.get("/feed/zh.xml")
    assert after.status_code == 200, "下架后内容变了，必须返回 200 而不是 304"
    guids_after = _guids(after.content)
    assert len(guids_after) == 5
    assert ZH_EP02_GUID not in guids_after
    assert after.headers["ETag"] != etag_before
    # 正文里连 guid 字符串都不该再出现
    assert ZH_EP02_GUID.encode() not in after.content


def test_takedown_is_per_feed(client, store):
    """下架英文栏目一期，中文 Feed 必须不受影响。"""
    store.take_down(EN_EP04_GUID)

    en = client.get("/feed/en.xml")
    zh = client.get("/feed/zh.xml")
    assert en.status_code == 200 and zh.status_code == 200
    assert len(_guids(en.content)) == 5
    assert EN_EP04_GUID not in _guids(en.content)
    assert len(_guids(zh.content)) == 6


def test_takedown_unknown_guid_is_noop(client, store):
    before = client.get("/feed/zh.xml")
    assert store.take_down("urn:uuid:does-not-exist") == 0
    after = client.get("/feed/zh.xml")
    assert after.headers["ETag"] == before.headers["ETag"]
    assert after.content == before.content


def test_takedown_after_304_flow_returns_fresh_body(client, store):
    """先拿到 304，再下架，再带旧 ETag 请求 -> 必须 200 + 新正文。"""
    first = client.get("/feed/zh.xml")
    etag = first.headers["ETag"]

    cached = client.get("/feed/zh.xml", headers={"If-None-Match": etag})
    assert cached.status_code == 304

    store.take_down(ZH_EP02_GUID)
    fresh = client.get("/feed/zh.xml", headers={"If-None-Match": etag})
    assert fresh.status_code == 200
    assert fresh.headers["ETag"] != etag
    assert len(fresh.content) > 0
    assert len(_guids(fresh.content)) == 5
