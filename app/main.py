"""FastAPI 服务：GET /feed/zh.xml、GET /feed/en.xml，支持 If-None-Match -> 304。

选型说明：本机系统 Python 无 fastapi，项目内 .venv 实测安装 fastapi 0.168.0 /
starlette / httpx（见 docs/run/pip-freeze.txt），因此按订单要求走 FastAPI + starlette
TestClient，而不是标准库 WSGI 兜底实现。
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional, Tuple

from fastapi import FastAPI, Request, Response

from .feeds import FeedStore, compute_etag

MEDIA_TYPE = "application/rss+xml; charset=utf-8"
CACHE_CONTROL = "public, max-age=60"


def etag_matches(header_value: str, etag: str) -> bool:
    """If-None-Match 比较：容忍 W/ 弱校验前缀、双引号、逗号分隔多值。"""
    if not header_value:
        return False
    for raw in header_value.split(","):
        candidate = raw.strip()
        if candidate.startswith("W/"):
            candidate = candidate[2:].strip()
        candidate = candidate.strip('"').strip()
        if candidate == etag:
            return True
    return False


def create_app(store: Optional[FeedStore] = None, seed_path: Optional[Path] = None) -> FastAPI:
    store = store if store is not None else FeedStore.from_seed(seed_path)

    app = FastAPI(title="2722 Podcast RSS", version="1.0.0", docs_url=None, redoc_url=None)
    app.state.store = store

    @app.get("/feed/{lang}.xml")
    def get_feed(lang: str, request: Request) -> Response:
        lang = lang.lower()
        if lang not in store.languages():
            return Response(
                status_code=404,
                content=f"unknown feed: {lang}.xml (available: {', '.join(store.languages())})",
                media_type="text/plain; charset=utf-8",
            )

        body, etag = store.rendered(lang)
        headers = {"ETag": f'"{etag}"', "Cache-Control": CACHE_CONTROL}

        if etag_matches(request.headers.get("if-none-match", ""), etag):
            # 304 必须无 body（RFC 7232 §4.1）
            return Response(status_code=304, headers=headers)

        return Response(content=body, media_type=MEDIA_TYPE, headers=headers)

    @app.get("/healthz")
    def healthz() -> dict:
        return {"ok": True, "feeds": store.languages()}

    return app


app = create_app()
