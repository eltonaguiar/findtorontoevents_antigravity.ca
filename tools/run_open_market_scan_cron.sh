#!/usr/bin/env bash
# Recurring open-market multi-theory scan + live mark HTML.
# PAPER ONLY. Does not relaunch the killed hourly lab.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
export PYTHONPATH="$ROOT/tools"
LOG_DIR="$ROOT/logs/open_market_scan"
mkdir -p "$LOG_DIR" "$ROOT/artifacts/open_market_scan"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
BASE="$ROOT/artifacts/open_market_scan/ext_${STAMP}"
mkdir -p "$BASE"/{EQUITY,CRYPTO,FOREX}
exec >>"$LOG_DIR/cron.log" 2>&1
echo "==== START $STAMP ===="

# Skip equity scan outside rough US RTH (ET). Crypto+FX still run weekdays; crypto always.
HOUR_ET="$(TZ=America/New_York date +%H)"
DOW_ET="$(TZ=America/New_York date +%u)"  # 1=Mon..7=Sun
RUN_EQ=0
RUN_FX=0
RUN_CR=1
if [[ "$DOW_ET" -le 5 ]]; then
  RUN_FX=1
  if [[ "$HOUR_ET" -ge 9 && "$HOUR_ET" -lt 16 ]]; then
    RUN_EQ=1
  fi
fi
echo "ET hour=$HOUR_ET dow=$DOW_ET run_eq=$RUN_EQ run_fx=$RUN_FX run_cr=$RUN_CR"

PIDS=()
if [[ "$RUN_EQ" -eq 1 ]]; then
  python3 tools/open_market_theory_scan.py --asset-class EQUITY --require-tech-agree \
    --directory "$BASE/EQUITY" >"$BASE/EQUITY/run.log" 2>&1 &
  PIDS+=($!)
fi
if [[ "$RUN_CR" -eq 1 ]]; then
  python3 tools/open_market_theory_scan.py --asset-class CRYPTO \
    --directory "$BASE/CRYPTO" >"$BASE/CRYPTO/run.log" 2>&1 &
  PIDS+=($!)
fi
if [[ "$RUN_FX" -eq 1 ]]; then
  python3 tools/open_market_theory_scan.py --asset-class FOREX \
    --directory "$BASE/FOREX" >"$BASE/FOREX/run.log" 2>&1 &
  PIDS+=($!)
fi
for pid in "${PIDS[@]:-}"; do
  wait "$pid" || true
done

# Build fleet book from available class summaries (top agreement picks)
python3 - <<PY
import json
from pathlib import Path
base = Path("$BASE")
merged = []
raw = {}
for c in ["EQUITY", "CRYPTO", "FOREX"]:
    sp = base / c / "summary.json"
    if not sp.exists():
        raw[c] = 0
        continue
    s = json.loads(sp.read_text())
    raw[c] = s.get("n_picks", 0)
    picks = sorted(s.get("picks") or [], key=lambda p: (-p.get("confluence", {}).get("agreement", 0), -p.get("confluence", {}).get("n_votes", 0)))
    # cap per class for fleet page
    cap = {"EQUITY": 5, "CRYPTO": 5, "FOREX": 3}.get(c, 5)
    merged.extend(picks[:cap])
fleet = {
    "as_of": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
    "base": str(base),
    "raw_by_class": raw,
    "n_fleet_book": len(merged),
    "fleet_book": merged,
    "money": "PAPER_ONLY_NOT_MONEY_READY",
}
(base / "fleet_paper_book.json").write_text(json.dumps(fleet, indent=2) + "\n")
(base / "merged_picks.json").write_text(json.dumps(merged, indent=2) + "\n")
print("fleet", [p["symbol"] for p in merged], "raw", raw)
PY

python3 tools/render_open_market_live_html.py --scan-dir "$BASE" --publish-updates
ln -sfn "$BASE" "$ROOT/artifacts/open_market_scan/latest_run"

# Lightweight COMS ping (no secrets)
if [[ -x /home/eaguiar2015/AGENT_FOLDERFRAMEWORK/COMMUNICATION/coms ]]; then
  NET=$(python3 -c "import json;print(json.load(open('$BASE/live_vs_market.json'))['net_pnl_sum'])" 2>/dev/null || echo "?")
  N=$(python3 -c "import json;print(json.load(open('$BASE/fleet_paper_book.json'))['n_fleet_book'])" 2>/dev/null || echo 0)
  /home/eaguiar2015/AGENT_FOLDERFRAMEWORK/COMMUNICATION/coms send --retain \
    "notes/open-market-cron-${STAMP}" \
    "OPEN-MARKET CRON $STAMP paper fleet_n=$N live_net=$NET path=$BASE HTML=artifacts/open_market_scan/latest/index.html + updates/open-market-live-book.html NOT money-ready" || true
fi

echo "==== DONE $STAMP ===="
