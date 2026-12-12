# 交付说明 · 2722（S6-POD-031）

## 交付内容

| 项 | 位置 |
|---|---|
| Feed 生成与 304 协商服务 | `app/feeds.py`、`app/main.py` |
| 校验脚本（每 Feed 66 项检查，exit code 0/1） | `validate_feed.py` |
| 两套 Feed 实测产物 | `docs/run/feeds/zh.xml`、`docs/run/feeds/en.xml` |
| 校验报告 | `docs/run/validate.log`（132/132 通过） |
| 测试 | `tests/`，27 例，全绿 |
| 真实 HTTP 冒烟（uvicorn + curl，非 TestClient） | `docs/run/live-http.log` |
| 依赖锁定 | `requirements.txt`、`docs/run/pip-freeze.txt`（22 行） |

## 复跑（按此顺序即可复现全部数字）

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m pytest -v                                        # 27 passed, 1 warning
.venv/bin/python scripts/export_feeds.py                             # 导出两个 Feed
.venv/bin/python validate_feed.py docs/run/feeds/zh.xml docs/run/feeds/en.xml   # exit 0
bash scripts/smoke_http.sh                                           # 起 uvicorn 并验证 200 / 304
```

## 交付时如实声明

1. 数据全部虚构，`enclosure` 是示例 CDN 地址，未接真实音频。
2. 未接 PostgreSQL/Redis，数据源为仓库内 `seed.json`；若需入库与缓存失效，属交付期工作量。
3. 校验脚本覆盖 RSS 2.0 必填项、iTunes 命名空间、guid 唯一性、pubDate RFC 822、enclosure 三属性、duration 格式，未覆盖 iTunes 全部可选字段语义。
4. 本机无真实播客客户端，iTunes/Apple Podcasts 端到端未实测；XML 侧用 Python 标准库解析器与校验脚本双向验证。
