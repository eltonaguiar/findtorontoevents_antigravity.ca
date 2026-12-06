#!/usr/bin/env bash
# Daily: re-measure the hub rows that have code but no trades, then re-render.
# PAPER ONLY - reads vendor bars, writes local ledger + page, never trades.
#
# Why daily and not hourly: the panel is daily bars, so a second run inside the
# same session cannot produce a new closed trade - it only burns rate limit and
# rewrites identical numbers. 06:40 UTC runs after the US close and before the
# next open, so each run sees exactly one new bar per symbol.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
LOG_DIR="$ROOT/logs/hub_observe_scan"
mkdir -p "$LOG_DIR"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
exec >>"$LOG_DIR/cron.log" 2>&1
echo "==== START $STAMP ===="

PY="$(command -v python3 || echo /usr/bin/python3)"

# 1. measure (refreshes only bars older than 2 days unless REFRESH=1)
"$PY" tools/hub_observe_scan.py || echo "SCAN_FAILED rc=$?"

# 2. re-render page + payload so the hub reflects the new measurements
"$PY" tools/strategy_hub.py --seed-self || echo "RENDER_FAILED rc=$?"

# 2b. Integrity gate, WARN-ONLY. It runs on the artefacts this render just wrote,
#     so a number that cannot be backed is named in this log instead of shipping
#     silently. It never blocks the run yet: today's artefacts fail invariants 1, 3
#     and 4 (see updates/2026-12-06-hub-gate-warnonly-invariant4-and-crypto-halts.md),
#     and a gate that fails on day one teaches everyone to ignore it. Drop
#     --warn-only to arm it once those counts are zero.
#     Docs: updates/2026-12-06-hub-integrity-guard-canonical-write-path.md
"$PY" tools/hub_flaw_audit.py \
  --hub docs/strategy_hub/strategies_hub.json \
  --trades docs/strategy_hub/all_trades.json \
  --trade-log docs/strategy_hub/trade_log.csv \
  --warn-only || echo "GATE_CRASHED rc=$?"

# 2c. Invariant 2 (aggregate reconciliation) is not re-implemented: the export tool
#     already recomputes mean/t/pf/clusters with the hub's own clustered_stats().
#     Warn-only for the same reason as above.
"$PY" tools/hub_ledger_export.py --no-sidecars --check >"$LOG_DIR/ledger_check.txt" 2>&1 \
  || echo "WARN invariant-2 ledger drift (see $LOG_DIR/ledger_check.txt)"

# 3. a one-line health record, so a silent stop is visible in the log itself
"$PY" - <<'PYEOF'
import json, datetime
d=json.load(open("docs/strategy_hub/strategies_hub.json"))
zeros=sum(1 for r in d["strategies"] if not (r.get("evidence") or {}).get("n"))
print("HEALTH %s rows=%d n0=%d status=%s" % (
    datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
    len(d["strategies"]), zeros, d.get("status_counts")))
PYEOF
echo "==== END $STAMP ===="
