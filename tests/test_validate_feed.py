"""validate_feed.py 自身的测试：好 Feed 全绿（AC1）、坏样例必须报 FAIL。"""

from __future__ import annotations

import xml.etree.ElementTree as ET

import pytest

import validate_feed


def _export(client, lang: str, tmp_path):
    path = tmp_path / f"{lang}.xml"
    path.write_bytes(client.get(f"/feed/{lang}.xml").content)
    return path


def test_both_feeds_pass_all_checks(client, tmp_path):
    """AC1：seed 生成的两个 Feed，每个 66 项检查全部 PASS（共 132 项）。"""
    reports = []
    for lang in ("zh", "en"):
        path = _export(client, lang, tmp_path)
        report = validate_feed.check_file(str(path))
        reports.append(report)
        assert report.failed == 0, report.failed_names()
        assert report.total == 66, f"{lang} 检查项数变了：{report.total}"
        assert report.passed == 66

    total = sum(r.total for r in reports)
    assert total == 132


def test_cli_exit_code_zero_on_good_feeds(client, tmp_path, validate_cli):
    zh = _export(client, "zh", tmp_path)
    en = _export(client, "en", tmp_path)
    result = validate_cli(str(zh), str(en))

    assert result.returncode == 0, result.stdout + result.stderr
    assert "RESULT: ALL PASSED (exit 0)" in result.stdout
    assert "TOTAL: 2 feed(s), 132 checks, 132 passed, 0 failed" in result.stdout
    assert "[FAIL]" not in result.stdout


def test_cli_exit_code_one_on_bad_feed(tmp_path, validate_cli, fixtures_dir):
    result = validate_cli(str(fixtures_dir / "bad_feed.xml"))
    assert result.returncode == 1, result.stdout + result.stderr
    assert "RESULT: FAILED (exit 1)" in result.stdout
    assert "[FAIL]" in result.stdout


def test_bad_feed_fails_the_expected_checks(fixtures_dir):
    report = validate_feed.check_file(str(fixtures_dir / "bad_feed.xml"))
    expected_failures = {
        "channel.description",
        "channel.itunes_explicit",
        "channel.itunes_image",
        "channel.itunes_category",
        "channel.lastBuildDate",
        "channel.lastBuildDate_rfc822",
        "item[0].pubDate",
        "item[0].enclosure_length",
        "item[1].description",
        "item[1].itunes_duration",
        "items.guid_unique",
    }
    assert set(report.failed_names()) == expected_failures
    assert report.total == 34
    assert report.passed == 23
    assert report.failed == 11

    # 具体到值，确认不是「碰巧」报错
    assert report.status_of("items.guid_unique") is False
    assert report.status_of("item[0].pubDate") is False
    assert report.status_of("item[1].itunes_duration") is False
    assert report.status_of("item[0].enclosure_length") is False
    # 这份坏样例的 XML 本身是合法，所以这两项应该是 PASS
    assert report.status_of("xml.well_formed") is True
    assert report.status_of("rss.version_2_0") is True


def test_unparsable_feed_fails_only_on_well_formed(fixtures_dir):
    report = validate_feed.check_file(str(fixtures_dir / "bad_feed_unparsable.xml"))
    assert report.total == 1
    assert report.failed == 1
    assert report.failed_names() == ["xml.well_formed"]


def test_missing_file_is_a_failure(tmp_path):
    report = validate_feed.check_file(str(tmp_path / "nope.xml"))
    assert report.failed == 1
    assert report.failed_names() == ["xml.well_formed"]


def test_cli_without_args_exits_one(validate_cli):
    result = validate_cli()
    assert result.returncode == 1
    assert "no input files" in result.stderr


def test_rfc822_check_rejects_non_rfc822(tmp_path):
    """单独验证日期校验不会放过 ISO 风格的时间戳。"""
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">
  <channel>
    <title>t</title><link>https://e.example.com</link>
    <description>d</description><language>en-us</language>
    <lastBuildDate>Sat, 12 Dec 2026 02:00:00 +0000</lastBuildDate>
    <itunes:author>a</itunes:author><itunes:explicit>no</itunes:explicit>
    <itunes:image href="https://cdn.example.com/c.jpg"/>
    <itunes:category text="Technology"/>
    <item>
      <title>i</title>
      <guid isPermaLink="false">g1</guid>
      <pubDate>2026-12-12T10:00:00Z</pubDate>
      <description>d</description>
      <enclosure url="https://cdn.example.com/a.mp3" type="audio/mpeg" length="1"/>
      <itunes:duration>00:01:00</itunes:duration>
    </item>
  </channel>
</rss>
"""
    path = tmp_path / "iso_date.xml"
    path.write_text(xml, encoding="utf-8")
    report = validate_feed.check_file(str(path))
    assert report.total == 26  # 18 个结构项 + 1 期 x 8 项
    assert report.failed_names() == ["item[0].pubDate"]


def test_report_dataclass_counts(client, tmp_path):
    path = _export(client, "zh", tmp_path)
    report = validate_feed.check_file(str(path))
    assert isinstance(report, validate_feed.FeedReport)
    assert report.total == report.passed + report.failed
    assert report.path == str(path)
    assert isinstance(ET.fromstring(path.read_bytes()), ET.Element)
