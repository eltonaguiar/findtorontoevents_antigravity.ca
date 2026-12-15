#!/usr/bin/env bash
# fetch_sheet.sh — reliable read of a fleet Google Sheet tab.
# Usage:
#   fetch_sheet.sh <SHEET_ID> [first | gid:<n> | "<Tab Name>"] [outfile]
# Examples:
#   fetch_sheet.sh 1S8w3Potz8cQD6HM6o-LswswJOhlAd2TvmcLwTmt3VNY first
#   fetch_sheet.sh 1S8w3Potz8cQD6HM6o-LswswJOhlAd2TvmcLwTmt3VNY "Latest class plan" /tmp/latest.csv
#   fetch_sheet.sh 1Cdchwmj3Yu1qZ2cjXZZE2oQnvrY29Q44k7DOeSZmvgY gid:1736709346
# Prints HTTP code, byte size, line count, and first 200 bytes to stderr/stdout
# so wrong-tab fallbacks are caught immediately. Always uses -L (307 redirect).
set -euo pipefail

SID="${1:?usage: fetch_sheet.sh <SHEET_ID> [first|gid:<n>|Tab Name] [outfile]}"
TAB="${2:-first}"
OUT="${3:-/tmp/sheet_fetch.csv}"
BASE="https://docs.google.com/spreadsheets/d/${SID}"

tmp_meta="$(mktemp)"
trap 'rm -f "$tmp_meta"' EXIT

if [[ "$TAB" == "first" ]]; then
  # NO gid param: neither fleet workbook has a gid=0 tab (gid=0 -> HTTP 400)
  curl -sL -o "$OUT" -w "%{http_code}" "${BASE}/export?format=csv" > "$tmp_meta"
elif [[ "$TAB" == gid:* ]]; then
  curl -sL -o "$OUT" -w "%{http_code}" "${BASE}/export?format=csv&gid=${TAB#gid:}" > "$tmp_meta"
else
  # Per-tab by NAME via gviz; -G + --data-urlencode handles spaces/& safely
  curl -sL -G -o "$OUT" -w "%{http_code}" "${BASE}/gviz/tq" \
    --data-urlencode "tqx=out:csv" --data-urlencode "sheet=${TAB}" > "$tmp_meta"
fi

code="$(cat "$tmp_meta")"
echo "HTTP:${code} bytes:$(wc -c < "$OUT") lines:$(wc -l < "$OUT") -> ${OUT}"
head -c 200 "$OUT" | tr '\n' ' '; echo
if [[ "$code" != "200" ]]; then
  echo "FETCH FAILED (HTTP ${code}) — if 400: you likely need a real gid/name, never gid=0" >&2
  exit 1
fi
