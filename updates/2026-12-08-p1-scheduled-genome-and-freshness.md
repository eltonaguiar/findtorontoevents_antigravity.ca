# P1 scheduled reds: genome interpreter mismatch, and a misleading freshness message

**Date:** 2026-12-08
**Priority tier:** P1 (scheduled cron) — the owner's stated first priority.

Two of the three currently-red scheduled workflows are addressed here. The third
(`eq-forward-tracker`) needs a data decision and is documented, not patched.

---

## 1. `genome-daily-pipeline.yml` — numpy 2.5.5 has no cp311 wheel

**Run:** 48168663555 (2026-12-08T21:44Z), job `strategy-permutation`

```
Collecting pandas>=3.1.2 ... Using cached pandas-3.1.2-cp311-...whl
ERROR: Could not find a version that satisfies the requirement numpy>=2.5.5
       (from versions: ..., 2.4.1, 2.4.2, ... 2.6.0)
ERROR: No matching distribution found for numpy>=2.5.5
```

`genome/requirements.txt` now pins `numpy>=2.5.5` (and `pandas>=3.1.2`,
`scipy>=1.18.1`) after the dependabot genome bumps, but numpy 2.5.x publishes
`Requires-Python >=3.12` wheels only. The three genome jobs pinned
`python-version: '3.11'`, so the resolution is unsatisfiable — every run fails at
"Install dependencies", before any work happens.

**Fix:** all three jobs (`data-collection`, `strategy-permutation`,
`quality-scoring`) move to `python-version: '3.12'`, with a comment naming the run.
`deploy-to-ftp` does not install Python packages and is unchanged.

**Verification:** workflow parses; the requirement set is satisfiable on 3.12
(`numpy>=2.5.5`, `pandas>=3.1.2`, `scipy>=1.18.1` all publish cp312 wheels).

**Regression risk:** none in the artifacts — every job handles JSON, and all three
move together so no cross-job pickle is involved.

---

## 2. `db-freshness-guardian.yml` — the red is real, the message was not

**Run:** 48168663358 (2026-12-08T21:44Z)

```
##[error]DB freshness RED -- genuine staleness in: status_standardization.
         status_standardization: minutes_stale=None (last=None)
```

That message points at the wrong thing. `check_status_standardization` has **no
timestamp** — it fails when `trading_picks` holds rows whose status is not one of
`TP_HIT, SL_HIT, LOST, EXPIRED, TIME_EXIT, ACTIVE, OPEN`. The verdict's message
template printed `minutes_stale=None (last=None)` for every data red, so a
status-quality finding read like a missing measurement, and the useful evidence
(`non_canonical`, `n_non_canonical`) never reached the log.

**Fix:** `_detail()` in `tools/db_freshness_verdict.py` now describes each data red
by the evidence that check actually carries:

```
status_standardization: 4 non-canonical status row(s) in trading_picks
  (WIN=3, closed=1) - run tools/standardize_statuses.py --apply and find the writer
  that reintroduced them
```

Staleness reds are unchanged (`minutes_stale=... (last=...)`), and connectivity
reds still pass the job.

**The underlying data finding stands and is the real work item:**
`audit_dashboard/data/db_freshness.json` on main last recorded
`status_standardization GREEN, non_canonical {}`, while the 21:44Z run found
non-canonical rows. `mysql-trading-sync.yml` runs
`tools/standardize_statuses.py --apply` hourly at `:54`, so something writes
non-canonical statuses back after standardisation. That writer needs to be found;
standardising again without it just re-reds the next hour. Handed to the owner in
issue #1551.

**Tests:** `tests/test_db_freshness_verdict_message.py` (3):
non-canonical red names the rows; staleness red keeps its figure; an environment
red still passes the job.

---

## 3. `eq-forward-tracker.yml` — not patched, by design

**Run:** 47997149507

```
[REGRESSION-FAIL] EQ-04: replay n=218 vs hub n=218; end=2026-11-25 vs 2026-11-25;
                  mean=1.3945 vs 1.3423; pf=1.58 vs 1.54. Refusing forward emit.
```

Sample size and window agree; mean and profit factor do not. Either the hub row is
stale or the replay changed. Silently relaxing the gate would emit forward
observations that contradict their own filed baseline, so this needs a decision
(re-file the hub numbers, or fix the replay) rather than a patch from CI duty.

---

## Verification

```
python -c "import yaml; yaml.safe_load(open('.github/workflows/genome-daily-pipeline.yml'))"   # OK
python -m pytest tests/test_db_freshness_verdict_message.py -q                                  # 3 passed
```
