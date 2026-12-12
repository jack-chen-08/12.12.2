# 2722 · Podcast RSS Feed 服务（RSS 2.0 + iTunes 命名空间 + 校验脚本）

订单 S6-POD-031 的参考实现：两个 Feed（`zh` / `en`）的生成接口、`If-None-Match → 304`、
节目下架后条目消失、标题含 `&`、`<`、`>` 时仍能被标准 XML 解析器解析，另附逐项检查的校验脚本。
全部数据为虚构样例，不含任何真实客户信息。

## 快速开始

```bash
cd 2722-podcast-rss
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt   # fastapi 0.168.0 / starlette / uvicorn / httpx / pytest 9.2.0
.venv/bin/python -m pytest -v                      # 27 passed（实测，见 docs/run/pytest.log）
.venv/bin/python -m uvicorn app.main:app --port 8111   # 起服务
curl -i http://127.0.0.1:8111/feed/zh.xml          # 200 + ETag
```

导出并校验两个 Feed：

```bash
.venv/bin/python scripts/export_feeds.py                                   # 写 docs/run/feeds/{zh,en}.xml
.venv/bin/python validate_feed.py docs/run/feeds/zh.xml docs/run/feeds/en.xml
```

实测输出（`docs/run/validate.log`，逐字）：

```
docs/run/feeds/zh.xml: 66 checks, 66 passed, 0 failed -> PASS
docs/run/feeds/en.xml: 66 checks, 66 passed, 0 failed -> PASS
TOTAL: 2 feed(s), 132 checks, 132 passed, 0 failed
RESULT: ALL PASSED (exit 0)
```

坏样例对照（同一脚本）：`tests/fixtures/bad_feed.xml` → 34 checks / 23 passed / **11 failed** → exit 1；
`tests/fixtures/bad_feed_unparsable.xml` → **well-formed 检查即失败** → exit 1。退出码 0/1 有测试覆盖。

## 验收条目对照

| # | 客户 AC 原句 | 实现位置 | 测试 | 复跑命令 | 实测结果 |
|---|---|---|---|---|---|
| 1 | validate_feed.py 对 seed 数据生成的两个 Feed 全部检查通过，报告附在 PR | `validate_feed.py`（零依赖，`xml.etree`，每 Feed 66 项） | `tests/test_validate_feed.py::test_both_feeds_pass_all_checks`、`::test_cli_exit_code_zero_on_good_feeds` | `.venv/bin/python validate_feed.py docs/run/feeds/zh.xml docs/run/feeds/en.xml` | 132/132 通过，exit 0；报告见 `docs/run/validate.log` |
| 2 | 节目下架后重新请求 Feed，该期 item 消失（有测试） | `app/feeds.py::FeedStore.takedown()` + `rendered()` 重新渲染 | `tests/test_ac2_takedown.py`（5 例：下架前 6 期、下架后消失且 ETag 变化、按 Feed 隔离、未知 guid 无副作用、304 后取到新正文） | `.venv/bin/python -m pytest tests/test_ac2_takedown.py -v` | 5 passed |
| 3 | 带 If-None-Match 的请求在内容未变时返回 304（有测试） | `app/main.py::etag_matches()` + `GET /feed/{lang}.xml`；ETag = 正文 sha256 前 16 位 | `tests/test_ac3_conditional_get.py`（7 例：ETag 算法、命中返 304 且无 body、容忍 `W/` 与无引号、不命中返 200、内容变化后 304 翻 200、ETag 跨请求稳定、未知语言 404） | `.venv/bin/python -m pytest tests/test_ac3_conditional_get.py -v` | 7 passed；真服务 curl：命中等价 ETag → `304`，body 0 字节（`docs/run/live-http.log`） |
| 4 | 节目标题含 &、<、> 时，Feed 仍能被标准 XML 解析器解析（单元测试） | `app/feeds.py::render_feed()` 统一走 `xml.etree` 序列化（自动转义）+ 转义后回读校验 | `tests/test_ac4_xml_escaping.py`（6 例：stdlib 解析成功、特殊字符往返一致、原始正文含实体、channel 标题含 `&`、en Feed 同样可解析、校验脚本接受该 Feed） | `.venv/bin/python -m pytest tests/test_ac4_xml_escaping.py -v` | 6 passed；seed 中真实存在一期标题 `Q&A：<会员权益> 的「&」到底该怎么念` |

## Feed 结构

channel：`title / link / description / language / copyright / lastBuildDate / generator`，
`itunes:author / itunes:explicit / itunes:category(+子类) / itunes:image(href,title,link)`。
item：`title / link / guid(isPermaLink=false) / pubDate(RFC 822) / description / enclosure(url,type,length) / itunes:duration / itunes:explicit / itunes:author`。

## 目录

```
app/feeds.py          FeedStore（载入 seed、下架、渲染、ETag）、命令行导出
app/main.py           FastAPI 应用：/feed/{lang}.xml、/healthz、304 分支
validate_feed.py      校验脚本：每 Feed 66 项，逐项 PASS/FAIL，退出码 0/1
seed.json             2 栏目 × 6 期虚构节目（含特殊字符标题）
tests/                AC2 / AC3 / AC4 / 校验脚本，共 27 例
docs/run/             pytest.log、validate.log、live-http.log、pip-freeze.txt、feeds/
scripts/              export_feeds.py、smoke_http.sh
```

## 未做（如实列出）

1. 音频文件是假 URL（`https://cdn.example.com/...`），只保证 `enclosure` 三项合法，未接真实 CDN，也未校验文件可下载。
2. 只做了 `zh` / `en` 两个语言 Feed，未做按栏目/标签的更多 Feed，也未做分页。
3. 未做 Redis/进程内缓存（现在每次请求重新渲染，两 Feed 渲染实测 < 5 ms），因此没有缓存失效逻辑。
4. 未做 gzip/brotli 压缩协商、未做 `Last-Modified`、未做 `Range`。
5. 未接 PostgreSQL：数据源是仓库内 `seed.json`；订单若要求入库，属交付期接入工作量。
6. 未做鉴权与限流。
