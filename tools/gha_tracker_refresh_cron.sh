#!/usr/bin/env bash
# Hourly GitHub Actions tracker refresh — the cron entry point.
#
# Why a wrapper instead of a plain cron line:
#   * cron has no GH_TOKEN; `gh auth token` reads the already-authenticated
#     account, so no token is written into the crontab or into a log line.
#   * one writer per SQLite DB: the peer-snapshot merge cron uses the same lock
#     file, so a merge never runs against the DB mid-collection.
#   * an overlapping run must skip (and say so), not queue behind the previous
#     one and collect twice.
#   * SUMMARY.md must be written next to the DB it describes. The collector
#     defaults to the reports dir of whichever checkout it lives in, which for
#     a git worktree is not the checkout that owns the DB.
#
# Layout is configurable; the defaults match this machine:
#   GHA_TRACKER_WORKTREE  where the tracker tool and its DB live (default ~/gha_tracker_watch)
#   GHA_TRACKER_REPO      the repo that owns reports/gha_tracker (default ~/findtorontoevents_antigravity.ca)
#   GHA_TRACKER_DB        override the DB path entirely
#   GHA_TRACKER_LOGS      override the log-file directory
#
# Extra arguments are passed through to the collector, so
# `gha_tracker_refresh_cron.sh --report` rewrites SUMMARY.md without any API calls.
set -uo pipefail

WORKTREE=${GHA_TRACKER_WORKTREE:-$HOME/gha_tracker_watch}
REPO=${GHA_TRACKER_REPO:-$HOME/findtorontoevents_antigravity.ca}
DB=${GHA_TRACKER_DB:-$REPO/reports/gha_tracker/gha_job_tracker.sqlite3}
LOGS=${GHA_TRACKER_LOGS:-$REPO/reports/gha_tracker/logs}
SUMMARY=${GHA_TRACKER_SUMMARY:-$REPO/reports/gha_tracker/SUMMARY.md}
LOG=${GHA_TRACKER_CRON_LOG:-$WORKTREE/collector.log}
LOCK=${GHA_TRACKER_LOCK:-/tmp/gha_tracker_db.lock}

cd "$WORKTREE" || exit 1

# The lock is held on fd 9 for the whole run and inherited by the collector, so
# the peer-merge cron sees it as busy and skips its 5-minute tick.
#
# The asymmetry is deliberate: the merge fires every 5 minutes and can afford to
# skip, while this run is the only refresh in the hour. A plain -n skipped the
# 14:20 tick because a merge happened to hold the lock one second in, so wait for
# it instead (10 minutes is far longer than any merge) and say that we waited.
t0=$SECONDS
exec 9>"$LOCK" || exit 1
if ! flock -w 600 9; then
    echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) skipped: $LOCK still held after 600s" >> "$LOG"
    exit 0
fi
WAITED=$((SECONDS - t0))

if [ -z "${GH_TOKEN:-}" ]; then
    GH_TOKEN=$(/usr/bin/gh auth token 2>/dev/null)
    export GH_TOKEN
fi
if [ -z "${GH_TOKEN:-}" ]; then
    echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) aborted: gh auth token returned nothing" >> "$LOG"
    exit 2
fi

if [ "$WAITED" -gt 2 ]; then
    echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) waited ${WAITED}s for $LOCK" >> "$LOG"
fi
echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) collector start (${*:-}) pid $$" >> "$LOG"
/usr/bin/python3 -u tools/gha_job_tracker.py \
    --db "$DB" --logs-dir "$LOGS" --runs-per-workflow 2 \
    --summary "$SUMMARY" "$@" >> "$LOG" 2>&1
rc=$?
echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) collector exit $rc" >> "$LOG"
exit $rc
