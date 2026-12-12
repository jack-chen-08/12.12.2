#!/usr/bin/env bash
# 真实 HTTP 冒烟：对已启动的 uvicorn 发起 curl 请求（不依赖 TestClient）。
#   用法：bash scripts/smoke_http.sh [base_url]
set -u
BASE="${1:-http://127.0.0.1:8722}"
OUT="$(mktemp)"

echo "# 真实 HTTP 冒烟：uvicorn 起服务后 curl 请求（非 TestClient）"
echo "# base=$BASE   $(date -u '+%Y-%m-%dT%H:%M:%SZ')"
echo

echo "\$ curl -s -D - -o /dev/null $BASE/feed/zh.xml"
curl -s -D - -o /dev/null "$BASE/feed/zh.xml"
echo

ETAG=$(curl -s -D - -o /dev/null "$BASE/feed/zh.xml" | awk 'tolower($1)=="etag:"{print $2}' | tr -d '\r')
echo "ETAG=$ETAG"
echo

echo "\$ curl -s -D - -H 'If-None-Match: $ETAG' $BASE/feed/zh.xml"
curl -s -D - -H "If-None-Match: $ETAG" -o "$OUT" "$BASE/feed/zh.xml"
echo "304 response body bytes = $(wc -c < "$OUT" | tr -d ' ')"
echo

echo "\$ curl -s -D - -H 'If-None-Match: \"0000000000000000\"' $BASE/feed/en.xml"
curl -s -D - -H 'If-None-Match: "0000000000000000"' -o "$OUT" "$BASE/feed/en.xml"
echo "200 response body bytes = $(wc -c < "$OUT" | tr -d ' ')"
echo

echo "\$ curl -s -o /dev/null -w '%{http_code}' $BASE/feed/jp.xml"
echo "status=$(curl -s -o /dev/null -w '%{http_code}' "$BASE/feed/jp.xml")"

rm -f "$OUT"
