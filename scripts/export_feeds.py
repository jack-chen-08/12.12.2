#!/usr/bin/env python3
"""把 seed.json 渲染成的两个 Feed 落盘，供 validate_feed.py 直接校验。

    python3 scripts/export_feeds.py [输出目录，默认 docs/run/feeds]

它调用的是服务里同一份 render_feed()，所以校验的就是线上真实字节。
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.feeds import FeedStore  # noqa: E402


def main(argv: list[str]) -> int:
    out_dir = Path(argv[0]) if argv else ROOT / "docs" / "run" / "feeds"
    out_dir.mkdir(parents=True, exist_ok=True)

    store = FeedStore.from_seed(ROOT / "seed.json")
    for lang in store.languages():
        body, etag = store.rendered(lang)
        target = out_dir / f"{lang}.xml"
        target.write_bytes(body)
        print(
            f"[export] {target.relative_to(ROOT) if target.is_relative_to(ROOT) else target} "
            f"bytes={len(body)} items={len(store.items(lang))} etag={etag}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
