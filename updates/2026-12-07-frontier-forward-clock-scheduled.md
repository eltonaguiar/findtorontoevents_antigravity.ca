# Frontier forward clock — now on a schedule

**Date:** 2026-12-07
**Related:** `tools/forward_clock_frontier.py`, `tools/pit_universe_check.py`,
`updates/2026-12-07-frontier-forward-clock-and-pit-check.md`

## What was missing

The forward clock for H-316…H-322 and the PIT universe check both worked, but
only when someone ran them by hand. A forward test that is only ticked manually
is a forward test that silently stops accumulating evidence — the exact failure
mode the registration exists to prevent. Scheduling was listed as the open item
in the previous update.

## What changed

New wrapper: [`tools/frontier_forward_cron.sh`](../tools/frontier_forward_cron.sh)

- Runs `tools/pit_universe_check.py` **first**, then
  `tools/forward_clock_frontier.py`, because the clock reads
  `reports/forward/pit_universe_check.json` to decide whether a PASS is
  promotable. Running them in the other order would grade a PASS against a
  stale universe verdict.
- Uses `set -uo pipefail` but deliberately **not** `-e`: if the PIT check fails,
  the clock must still tick (it degrades to `MISSING` and refuses to promote).
  The script exits non-zero if either step failed, so cron mail/log shows it.
- Writes nothing outside `reports/forward/`; it never commits.

Crontab entry installed (weekdays, 22:10 UTC — after the US close and after the
panel refresh that `tools/cron_explore_strategies.py` does at `:00`/`:30`):

```
10 22 * * 1-5 cd /home/eaguiar2015/findtorontoevents_antigravity.ca && /usr/bin/flock -n /tmp/frontier_forward.lock /bin/bash tools/frontier_forward_cron.sh >> reports/frontier_forward.log 2>&1
```

Data freshness is not this job's problem: `tools/cron_explore_strategies.py`
already re-downloads `data/cache/hub_scan/*_1d.csv` every 30 minutes, so new
bars appear without the tick doing any network I/O.

## Verification

- `./tools/frontier_forward_cron.sh` → exit **0** in 4 s, `pit_rc=0 clock_rc=0`.
- Clock state after the run: 7 rows, **all UNTESTED**, `0/24 trades, 0/24
  clusters` — correct, since `FORWARD_START` is 2026-12-08 and no trade has
  opened in the forward window yet.
- PIT verdicts unchanged: 6/6 `HOLDS_ON_PIT_UNIVERSE` (clustered t 5.90–7.85),
  still reported to the clock as `PIT_HOLDS_DELISTING_BIAS_REMAINS` — promotable,
  never "clean".
- Idempotency: `reports/forward/frontier_clock_log.jsonl` stayed at **2 rows**
  (one `FORWARD` @ 2026-12-07, one `SIMULATION` @ 2024-12-31) before and after
  the run, i.e. a second tick on the same day appends nothing.
- Crontab re-read after install shows exactly one `frontier_forward_cron.sh`
  line; pre-change crontab saved at
  `/tmp/crontab.backup.before_frontier_forward.txt`.

## Notes and limits

- The daily tick rewrites `reports/forward/frontier_clock.json` and
  `pit_universe_check.{json,md}` with a new `generated_at`, so those files stay
  dirty in the working tree. They are artefacts, not source, and are left
  uncommitted here (the only content change today is the timestamp).
- This does **not** fix delisting bias. The PIT check still rebuilds the
  universe from a panel that only contains symbols that exist today; a PASS
  remains promotable-but-flagged until a historical-constituent source exists.
- Disable with: `crontab -l | grep -v frontier_forward_cron.sh | crontab -`

PAPER ONLY. No capital, no orders.
