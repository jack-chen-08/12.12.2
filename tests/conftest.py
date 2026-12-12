"""共享 fixture：真实的 FastAPI TestClient + 独立的 FeedStore 实例。"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.feeds import FeedStore  # noqa: E402
from app.main import create_app  # noqa: E402

SEED = ROOT / "seed.json"
FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture()
def store() -> FeedStore:
    """每个用例一份独立内存副本，互不污染。"""
    return FeedStore.from_seed(SEED)


@pytest.fixture()
def client(store: FeedStore) -> TestClient:
    app = create_app(store=store)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def validate_cli():
    """真实调用 validate_feed.py 子进程，返回 CompletedProcess。"""

    def _run(*paths: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(ROOT / "validate_feed.py"), *paths],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=120,
        )

    return _run


@pytest.fixture()
def fixtures_dir() -> Path:
    return FIXTURES
