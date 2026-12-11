# blacklist-reconciler: it was reconciling against a file that is not in the repo

**Date:** 2026-12-10

## What failed

Run 48472444878 (schedule, 2026-12-10T04:30Z) failed on the gate added for exactly this:

```
NO_LIVE_DATA 27/27
::error::Vacuous reconciliation: 27/27 rows NO_LIVE_DATA (live systems block missing/empty)
```

History shows the workflow had been **green every day** from 2026-12-01 to 2026-12-09 while
producing that same all-null output — the gate is the first thing that ever looked at it.

## Root cause

`tools/blacklist_reconciler.py`:

```python
SYSTEMS_PATH = REPO_ROOT / "audit_dashboard" / "data" / "dashboard_data.json"
...
def load_systems():
    if not SYSTEMS_PATH.exists():
        return {}
```

`audit_dashboard/data/dashboard_data.json` is **not committed** — `GET /contents/audit_dashboard/data/dashboard_data.json`
returns 404. The generated payload only exists on the site (`https://findtorontoevents.ca/audit/data/dashboard_data.json`).
So in CI `load_systems()` returned `{}` on every run, `classify()` returned `NO_LIVE_DATA` for
every row, and the output was 27 rows of nulls. Nothing was ever reconciled.

## Change

`.github/workflows/blacklist-reconciler.yml`:

- new step **before** the reconciler fetches the served snapshot:
  `curl -sS --compressed -o audit_dashboard/data/dashboard_data.json https://findtorontoevents.ca/audit/data/dashboard_data.json`,
  then asserts the payload actually has a non-empty `systems` block
- the snapshot is explicitly removed again in the commit step so the 28.8 MB generated payload
  can never be committed

## Verification (real run of the real script, not a simulation)

With the served snapshot in place, `python tools/blacklist_reconciler.py` produces:

```
Reconciled 27 blacklist entries:
  KILL_CONFIRMED: 21
  RESURRECTION_CANDIDATE: 0
  MUTATE_FIRST: 1
  NO_LIVE_DATA: 5

  * MUTATE_FIRST: stocks_competition  blacklist_PF=None live_PF=1.41 live_WR=45.9 live_n=1421
    silent_since=2026-12-04T16:15:53Z
```

`NO_LIVE_DATA 5/27 = 19%` → the >50% gate **passes**, and the run now yields a real finding:
one blacklisted strategy trading at PF 1.41 over 1,421 closed picks since going silent.

## Note on the five remaining

`quan_engine_scalp`, `futures_momentum`, `cta_golden_cross_200`, `approach_b_ml_breakout`,
`copy_trader_bybit` are not in the payload's `systems` block — genuinely absent, correctly
reported as `NO_LIVE_DATA`.
