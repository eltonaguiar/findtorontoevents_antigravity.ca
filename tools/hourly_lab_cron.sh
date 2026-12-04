#!/usr/bin/env bash
# One cron entry for the whole hourly paper lab.
#
# Runs the cycle, closes anything that matured, scores the ledger, then mirrors
# it to COMS in the fleet's notes/hourly-paper/ standard. Kept as a script so the
# operator's crontab stays one line and the order cannot drift:
#
#   40 * * * * cd /home/eaguiar2015/findtorontoevents_antigravity.ca \
#       && tools/hourly_lab_cron.sh >> reports/hourly_edge_lab/cron.log 2>&1
#
# :40 rather than :07 so consecutive runs are 60 min apart and never collide with
# the lab's own 50-minute duplicate-cohort guard. FORCE=1 overrides the guard,
# SKIP_CYCLE=1 verifies the resolve/report/publish chain without a new cohort.
#
# Failure policy: the cycle failing is fatal (nothing new to publish, and a
# silent skip would look like a quiet market). Resolve/report are non-fatal
# because they legitimately have nothing to do for the first 30 h. COMS publish
# is non-fatal: the broker being down must not stop the next cycle.
set -uo pipefail

cd "$(dirname "$0")/.." || exit 1
PY=${PYTHON:-python3}
STAMP=$(date -u +%Y-%m-%dT%H:%M:%SZ)
echo "=== [$STAMP] hourly lab cron ==="

CYCLE_ARGS="--cycle"
[ "${FORCE:-0}" = "1" ] && CYCLE_ARGS="--cycle --force"
if [ "${SKIP_CYCLE:-0}" = "1" ]; then
  echo "(SKIP_CYCLE=1: verification run, no new cohort)"
  CYCLE_RC=0
else
  $PY tools/hourly_multi_edge_lab.py $CYCLE_ARGS
  CYCLE_RC=$?
fi
if [ "$CYCLE_RC" -ne 0 ]; then
  echo "! cycle failed rc=$CYCLE_RC -- not publishing"
  exit "$CYCLE_RC"
fi

$PY tools/hourly_multi_edge_lab.py --resolve || echo "! resolve rc=$?"
$PY tools/hourly_multi_edge_lab.py --report || echo "! report rc=$? (expected until a cohort closes)"
# Persist a dated snapshot every cycle, closed book or not: the tracker has to
# show the zero-result days too, or the record only starts once it looks good.
$PY tools/hourly_multi_edge_lab.py --scorecard || echo "! scorecard rc=$?"
# Alarm only when a book records a NEW hold overrun. An unchanged counter is not
# news, and the topic is retained (last-writer-wins), so republishing it every
# hour would train everyone to ignore it. Non-fatal: a dead broker must not stop
# the cycle, and the ledger still records the overrun.
$PY tools/hourly_lab_alarm.py || echo "! alarm rc=$? (overrun not published, ledger still authoritative)"

if $PY tools/hourly_lab_coms.py --standard --performance; then
  echo "coms: published"
else
  echo "! coms publish failed (broker unreachable?) -- ledger is still authoritative in Git"
fi

echo "=== done $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="
