#!/usr/bin/env bash
# Install the daily forecast-ledger refresh crontab lines (idempotent; --force replaces).
#
# Two runs, both after the US session so a *closed* daily bar exists:
#   22:10 UTC — straight after the 21:00 close; resolves the same evening when Yahoo has settled
#   08:35 UTC — the retry window that empirically succeeds when 22:4x fetches do not
#               (see .github/workflows/daily-prices-yf-refresh.yml, 2026-11-16 evidence)
#
# Usage: ./tools/research/install_forecast_cron.sh [--print|--force]
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
MARKER="# forecast-ledger/daily-refresh"
EVENING="10 22 * * * cd ${ROOT} && flock -n /tmp/forecast_ledger.lock ./tools/research/refresh_forecast_ledger.sh --retries 3 --sleep 600 >> ${ROOT}/logs/forecast_ledger/cron.log 2>&1"
MORNING="35 8 * * * cd ${ROOT} && flock -n /tmp/forecast_ledger.lock ./tools/research/refresh_forecast_ledger.sh >> ${ROOT}/logs/forecast_ledger/cron.log 2>&1"

if [[ "${1:-}" == "--print" ]]; then
  echo "$MARKER"; echo "$EVENING"; echo "$MORNING"; exit 0
fi

mkdir -p "${ROOT}/logs/forecast_ledger"
chmod +x "${ROOT}/tools/research/refresh_forecast_ledger.sh"
EXISTING="$(crontab -l 2>/dev/null || true)"

if echo "$EXISTING" | grep -Fq "$MARKER"; then
  if [[ "${1:-}" != "--force" ]]; then
    echo "Cron already installed ($MARKER). Use --force to replace."
    exit 0
  fi
  EXISTING="$(printf '%s\n' "$EXISTING" | awk -v m="$MARKER" '
    $0 == m { skip=2; next }
    skip > 0 { skip--; next }
    { print }
  ')"
fi

{
  printf '%s\n' "$EXISTING"
  echo ""
  echo "$MARKER"
  echo "$EVENING"
  echo "$MORNING"
} | crontab -
echo "Installed forecast-ledger refresh cron (22:10 UTC + 08:35 UTC daily)"
