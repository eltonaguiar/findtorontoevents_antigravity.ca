#!/usr/bin/env bash
# Daily price-cache refresh + forecast-ledger scoring.
#
# The live forecast ledger (research/live_forecasts_2026-11-30.jsonl) only resolves when the
# price caches contain bars NEWER than each forecast's entry bar. Before this job existed the
# caches were refreshed by hand, so all 11 rows sat PENDING for want of data.
#
# Runs `score_forecasts.py --refresh --publish` under a lock: it pulls fresh bars for every
# ledger symbol (Binance 1h for *USDT, Yahoo otherwise, never the forming bar), scores what
# can be scored, and rewrites research/FORECAST_SCOREBOARD.md. Safe to run repeatedly —
# refreshes are idempotent and the scoreboard is regenerated from scratch each time.
#
# Usage:
#   ./tools/research/refresh_forecast_ledger.sh            # one pass
#   ./tools/research/refresh_forecast_ledger.sh --retries 3 --sleep 600
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
LOG_DIR="${ROOT}/logs/forecast_ledger"
LOG="${LOG_DIR}/cron.log"
mkdir -p "${LOG_DIR}"

RETRIES=1
SLEEP=600
while [[ $# -gt 0 ]]; do
  case "$1" in
    --retries) RETRIES="$2"; shift 2 ;;
    --sleep) SLEEP="$2"; shift 2 ;;
    *) echo "unknown arg: $1" >&2; exit 2 ;;
  esac
done

PYTHON="${PYTHON:-python3}"
attempt=0
while [[ $attempt -lt $RETRIES ]]; do
  attempt=$((attempt + 1))
  {
    echo "=== $(date -u +%FT%TZ) attempt ${attempt}/${RETRIES}"
    if "${PYTHON}" "${ROOT}/tools/research/score_forecasts.py" --refresh --publish; then
      echo "=== $(date -u +%FT%TZ) ok"
      exit 0
    fi
    echo "=== $(date -u +%FT%TZ) attempt ${attempt} failed"
  } >> "${LOG}" 2>&1
  [[ $attempt -lt $RETRIES ]] && sleep "${SLEEP}"
done

echo "refresh_forecast_ledger: all ${RETRIES} attempts failed, see ${LOG}" >&2
exit 1
