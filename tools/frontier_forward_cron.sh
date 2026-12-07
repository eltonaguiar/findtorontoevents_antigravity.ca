#!/usr/bin/env bash
# Daily post-close tick for the pre-registered frontier survivors (H-316..H-322).
#
# Order matters: `forward_clock_frontier.py` reads
# `reports/forward/pit_universe_check.json` to decide whether a PASS is
# promotable, so the PIT check has to run first. Both steps are paper-only and
# both are safe to re-run:
#   * the clock's state is rewritten, its jsonl log is append-only and keyed on
#     (as_of, mode) -- a second run on the same day adds nothing;
#   * the PIT check overwrites its two report files.
#
# Neither step commits anything. The cron writes reports/forward/* and this
# wrapper's own log; committing artifacts stays a human/agent decision.
#
#   tools/frontier_forward_cron.sh
#
# Crontab (weekdays, after the US close and after the panel refresh at :00/:30):
#   10 22 * * 1-5 cd /home/eaguiar2015/findtorontoevents_antigravity.ca && \
#     /usr/bin/flock -n /tmp/frontier_forward.lock \
#     tools/frontier_forward_cron.sh >> reports/frontier_forward.log 2>&1
#
# Remove with: crontab -l | grep -v frontier_forward_cron.sh | crontab -
set -uo pipefail   # deliberately not -e: a failed PIT check must not hide the clock

cd "$(dirname "$0")/.." || exit 1
PY=${PYTHON:-/usr/bin/python3}
stamp() { date -u +"%Y-%m-%dT%H:%M:%SZ"; }

echo "=== $(stamp) frontier forward tick ==="

echo "--- pit_universe_check ---"
"$PY" tools/pit_universe_check.py
pit_rc=$?

echo "--- forward_clock_frontier ---"
"$PY" tools/forward_clock_frontier.py
clock_rc=$?

echo "=== $(stamp) done pit_rc=$pit_rc clock_rc=$clock_rc ==="
[ "$pit_rc" -eq 0 ] && [ "$clock_rc" -eq 0 ]
