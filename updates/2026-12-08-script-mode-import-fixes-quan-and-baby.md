# Script-mode import defects: `quan-engine-live.yml` and `generate_baby_strats_dashboard.py`

**Date:** 2026-12-08
**Issues:** #1564 (items A and B), #1551
**Files:** `.github/workflows/quan-engine-live.yml`, `incubator/backtest_team/generate_baby_strats_dashboard.py`

## What #1564 claimed, and what the logs actually show

#1564 listed five invocation sites as suffering one defect (`ModuleNotFoundError`
from script-mode imports). Re-reading the stored per-job logs shows that is **one
real defect and one wrong diagnosis**:

| Site | Verdict |
|---|---|
| `quan-engine-live.yml:69` `python quan_engine/audit_push.py` | **Real, and worse than reported** — the package is not in the checkout at all. |
| `baby-strat-forward-paper.yml:59/60/66/74` | **Not broken.** All four ran their real work in run `47944709322`. |
| `generate_baby_strats_dashboard.py:508` (`from incubator.testing…`) | **Real** — silently skipped on every run. |

### Defect 1 — `quan-engine-live.yml` never pushed to the audit trail

Run `47947648805`, job `147077192315`, log line 157 records the checkout that was
actually used:

```
[command]/usr/bin/git sparse-checkout set .github quan_engine shared baby_strategies ml_battleground alpha_engine data
```

`audit_trail` and `paper_trading` are not in that list. The consequences, both
from the same log:

```
line 398: Could not import CorrHMATrend: No module named 'paper_trading'
line 626: [ERROR] quan_engine.audit_push: audit_trail package not available: No module named 'audit_trail'
line 627: [INFO]  quan_engine.audit_push: Result: {'status': 'skip', 'reason': 'audit_trail not importable'}
line 730: fatal: pathspec 'data/audit_trail.db' did not match any files
```

`audit_push.py` already inserts the repo root into `sys.path` (lines 24-27), so the
import style was never the problem: the files were simply absent. The step is
`continue-on-error: true` and `audit_push` converts the ImportError into
`status: skip` with exit code 0, so the workflow stayed green while QuanEngine
picks never reached `data/audit_trail.db`. That is a silent data-loss defect, not
a cosmetic one.

**Fix:** add `audit_trail` and `paper_trading` to `sparse-checkout`, with a
comment recording why they must stay, and set `PYTHONPATH: ${{ github.workspace }}`
on the audit-push step (the same pattern the "Resolve TP/SL outcomes" step already
uses).

### Defect 2 — the early-hatch promotion check never ran

`generate_baby_strats_dashboard.py` computes `ROOT = parents[2]` but never puts it
on `sys.path`. It is invoked as a script (`python incubator/backtest_team/…`), so
`sys.path[0]` is `incubator/backtest_team/` and the import inside the `try` block
fails:

```
23:44:03  [WARN] Early hatch check skipped: No module named 'incubator'
23:44:03  Wrote 449 strategies
```

The `except` swallows it and writes `early_hatched: 0`, so the 2026-03-16 feature
(relax the 45-day minimum for exceptional performers) has been dead in CI since it
landed.

**Fix:** insert `ROOT` into `sys.path` at module scope, per the repo convention
already used by `incubator/validation/update_forward_matches.py` and
`seed_paper_fasttrack.py`.

**Behaviour change, stated plainly:** this check can now set
`status: graduated` / `graduation_type` on eligible strategies. Its gates are
stricter than normal graduation — ≥7 forward days, ≥15 trades (≥10 when
walk-forward-validated or ≥3 systems agree), WR ≥ 55 %, Sharpe ≥ 1.5,
max DD ≤ 10 %, PnL ≥ 3 %, PF ≥ 1.5 — and it only looks at `status ==
paper_trading` rows with ≥10 forward trades. Expect `graduated` counts in
`baby_strats_dashboard.json` to start moving where they have been flat at 0.

### Sites that are NOT broken (correcting #1564 item B)

Run `47944709322`, job `147067052771`:

```
23:44:02 [FORWARD] Processed: 149, Updated: 149, With matches: 142, Skipped non-real: 1, No data: 0
23:44:02 [FORWARD] Report: .../incubator/backtest_results/forward_matches_20261207_233033.json
23:44:06 [INFO] incubator_runner: Registered strategies: 13
```

`update_forward_matches.py` (line 66) and `run_incubator_strategies.py` (line 74)
both ran their real work — both bootstrap `sys.path` themselves. Lines 59-60 are
`workflow_dispatch`-only (`inputs.boost_pool`) and have never run on cron; the
`seed_paper_fasttrack.py` they call also bootstraps `sys.path`. No change made to
the workflow.

## Verification

1. **Pre-fix reproduction, exact CI condition** — reconstruct the sparse set from
   the log line and import:

   ```
   $ git archive HEAD .github quan_engine shared baby_strategies ml_battleground alpha_engine data | tar -x -C /tmp/sparse-old
   $ (cd /tmp/sparse-old && python3 -c "import sys; sys.path.insert(0,'.'); from audit_trail import start_run")
   IMPORT FAIL: No module named 'audit_trail'          ← matches log line 626 verbatim
   ```

2. **Post-fix** — same archive plus the two new paths:

   ```
   $ git archive HEAD …(new list) | tar -x -C /tmp/sparse-new
   $ (cd /tmp/sparse-new && python3 -c "import sys; sys.path.insert(0,'.'); from audit_trail import start_run; from paper_trading.strategies.corr_trend_strategies import CorrHMATrend")
   audit_trail OK
   CorrHMATrend OK
   ```

3. **Dashboard script, run exactly as CI runs it:**

   ```
   $ python3 incubator/backtest_team/generate_baby_strats_dashboard.py
   Wrote 449 strategies                    ← the "[WARN] Early hatch check skipped" line is gone
   ```

   Generated JSONs were restored afterwards; nothing generated is part of this
   change.

4. **Script-mode path semantics confirmed** — with `sys.path[0]` forced to the
   script's directory, `from incubator.testing.forward_test_tracker import
   EARLY_HATCH` raises `ModuleNotFoundError`; with `ROOT` inserted it returns
   `<class EarlyHatchCriteria>`.

## Confirmed in production runs (added after merge)

**`quan-engine-live`, merge `94e3a34b` → run `48002280944`, 06:26Z:**

```
06:28:05 [INFO] quan_engine.audit_push: Pushing 6 signals to audit trail...
06:28:07 [INFO] quan_engine.audit_push: Audit push complete: 6 recorded, 0 skipped (run_id=8debe53a-…)
06:28:07 [INFO] quan_engine.audit_push: Result: {'status': 'ok', 'recorded': 6, 'skipped': 0, …}
```

The last pre-merge run (`47996955331`, 05:47Z) on the same workflow logged
`Pushing 6 signals…` → `audit_trail package not available` → `{'status': 'skip', …}`.

**`baby-strat-forward-paper`, same merge → run `47998894401`, 06:02Z** (push
trigger on `incubator/**`): `Wrote 449 strategies` with **no**
`[WARN] Early hatch check skipped` line. The check ran and found no qualifying
strategies (no `EARLY HATCH:` output), which is the expected result at that
moment — the point is that it executed instead of being swallowed.

## Residual / not done here

- **The audit DB still does not persist (new item E on #1564).** `data/audit_trail.db`
  is matched by `.gitignore:278` (`**/*.db`), so it is untracked
  (`git log --all -- data/audit_trail.db` is empty), and `git add` on an ignored
  path exits 1 having staged nothing — reproduced in a scratch repo. The
  "Commit results" step wraps each add in `|| true`, so it has always been a
  no-op: the 6 recorded picks die with the runner. Persisting them is a design
  decision (force-add vs MySQL sync vs artifact), not part of this fix.
- `audit_trail` pulls in `alpha_engine` in unrelated modules; `alpha_engine` was
  already in the sparse set, so no further paths are needed for `audit_push`.
  No new pip dependency is required (`audit_trail.db` is stdlib `sqlite3`).
