"""AC3：带 If-None-Match 的请求在内容未变时返回 304。"""

from __future__ import annotations

import hashlib
import xml.etree.ElementTree as ET

ZH_EP03_GUID = "urn:uuid:3f2a7c1e-9b4d-4a86-8e21-0c5d7b9a1e03"


def test_etag_is_sha256_prefix_of_body(client):
    resp = client.get("/feed/en.xml")
    assert resp.status_code == 200
    digest = hashlib.sha256(resp.content).hexdigest()[:16]
    assert resp.headers["ETag"] == f'"{digest}"'
    assert len(digest) == 16
    assert resp.headers["content-type"] == "application/rss+xml; charset=utf-8"


def test_304_when_etag_matches(client):
    first = client.get("/feed/zh.xml")
    etag = first.headers["ETag"]
    assert etag.startswith('"') and etag.endswith('"')

    second = client.get("/feed/zh.xml", headers={"If-None-Match": etag})
    assert second.status_code == 304
    assert second.content == b"", "304 必须没有 body"
    assert second.headers.get("ETag") == etag


def test_304_accepts_weak_and_unquoted_etag(client):
    etag = client.get("/feed/zh.xml").headers["ETag"]
    bare = etag.strip('"')

    weak = client.get("/feed/zh.xml", headers={"If-None-Match": f"W/{etag}"})
    assert weak.status_code == 304

    unquoted = client.get("/feed/zh.xml", headers={"If-None-Match": bare})
    assert unquoted.status_code == 304

    multi = client.get("/feed/zh.xml", headers={"If-None-Match": f'"0000000000000000", {etag}'})
    assert multi.status_code == 304


def test_200_when_etag_differs(client):
    resp = client.get("/feed/zh.xml", headers={"If-None-Match": '"0000000000000000"'})
    assert resp.status_code == 200
    assert len(resp.content) > 1000


def test_304_flips_to_200_after_content_change(client, store):
    etag = client.get("/feed/zh.xml").headers["ETag"]
    assert client.get("/feed/zh.xml", headers={"If-None-Match": etag}).status_code == 304

    store.take_down(ZH_EP03_GUID)
    changed = client.get("/feed/zh.xml", headers={"If-None-Match": etag})
    assert changed.status_code == 200
    new_etag = changed.headers["ETag"]
    assert new_etag != etag
    assert new_etag == f'"{hashlib.sha256(changed.content).hexdigest()[:16]}"'

    # 新 ETag 再请求一次，又是 304
    assert client.get("/feed/zh.xml", headers={"If-None-Match": new_etag}).status_code == 304


def test_etag_stable_across_requests(client):
    """渲染必须确定性（lastBuildDate 来自 seed，不用 now()），否则 304 永远命中不了。"""
    etags = {client.get("/feed/zh.xml").headers["ETag"] for _ in range(3)}
    assert len(etags) == 1


def test_unknown_feed_returns_404(client):
    resp = client.get("/feed/jp.xml")
    assert resp.status_code == 404
    assert "unknown feed" in resp.text
    root = ET.fromstring(client.get("/feed/zh.xml").content)  # 服务仍然健康
    assert root.tag == "rss"
