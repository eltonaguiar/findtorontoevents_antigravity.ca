# Issue #1564 items C and D — resolutions (2026-12-08)

Both items were listed on the claimable-issues board as "warning-only today, which is exactly why
it has survived". Neither had a written resolution. This closes both with evidence.

## Item C — `tools/cron_explore_strategies.py` runs a file that is not in the repo

**Confirmed, and the missing file is now named.** The cron script shells out to seven repo
paths. Six are present on `origin/main`; one is not:

| Command the cron runs | on main |
|---|---|
| `tools/registry_measure.py` | yes |
| `tools/unblock_rules.py` | yes |
| `tools/strategy_explorer.py` | yes |
| `tools/etf_momentum_sweep.py` | yes |
| `tools/futures_param_sweep.py` | yes |
| **`tools/etf_momentum_validate.py`** | **no — deleted** |
| `tools/strategy_hub.py` | yes |

**Root cause.** `tools/etf_momentum_validate.py` was deleted by commit `566cb65ea174b`
(2026-12-05, "Agent host session … turn 42 start") — a large bulk commit that also removed six
COMS delivery JSONs. The call site at `tools/cron_explore_strategies.py:146` was not updated, so
step 5 ("Validation gauntlet") has been a no-op ever since: `run()` catches the failure, logs
`FAILED`, and the cron carries on. That is why this survived — the harness swallows it.

**Resolution: restore the file, do not delete the call.** The script is not incidental — it is
the protocol's gate between "a sweep found a good t-stat" and "this row may be called better than
CANDIDATE": split-half, walk-forward, and a multiple-comparisons deflation of the best t. Removing
the call would have deleted the only step that stops a fluke being published.

Recovered verbatim from the deletion diff (207 lines), then verified by running it:

```
variant          top3_mom126_skip21_hold42
in-sample        n=765 mean=+1.7469% t=6.89 pf=1.94
split-half       t1=3.4 (n=382)  t2=6.54 (n=383)
walk-forward     n=0 mean=None% t=None (train 2y / test 1y)
vs SPY hold      excess=None% t=None (n=0)
deflated t       4.01  (after 63 variants)
VERDICT          REJECT
```

Note what it says: an in-sample t of 6.89 with a clean split-half **still gets REJECT**, because
the walk-forward produced no trades at all (`n=0`). That is the tool doing its job — and it is
exactly the judgement the cron has been skipping.

## Item D — `ci-tests` reads `/tmp/known_drift_tests.txt` when it is absent

**Mechanism established.** The file is written by the `Write known-drift quarantine list` step
(heredoc at `ci-tests.yml:154`) and read by two later steps in the same job. The writer has no
`if:` condition, so in a healthy run the file always exists; it can be absent only when the
writer failed or the job was resumed past it.

The defect is the failure *mode*, not the probability:

- `DESELECTS=$(grep … /tmp/known_drift_tests.txt …)` with the file absent prints
  `No such file or directory` to stderr, sets `DESELECTS` empty, and the suite runs **the
  quarantined known-drift tests**. The job then fails on drift that has nothing to do with the
  change under review — the exact confusion the quarantine list exists to prevent.
- The non-blocking visibility step is `if: always()`, so it can reach the same path after a
  failure and silently run with an empty array.

**Resolution: name the cause instead of guessing.** Both readers now check for the file first.
The gating step exits 1 with `::error::… the 'Write known-drift quarantine list' step did not
complete`; the visibility step emits a `::notice::` and skips rather than running an empty list.

## Verification

- `python3 -m py_compile tools/etf_momentum_validate.py` → OK.
- `python3 tools/etf_momentum_validate.py` → the run quoted above, exit 0, writes
  `research/theory_lab/etf_momentum_validation.json`.
- `ci-tests.yml` parses as YAML; `bash -n` clean on both modified step bodies; the guard is
  present in both.
- Not verified: a full CI run for this branch (opened as a PR after this doc was written).

## Caveats

- The restored validator's walk-forward segment produced `n=0`, so its REJECT rests partly on
  "no out-of-sample trades" rather than "out-of-sample loss". If the train/test window is wrong
  for current data, that is a separate finding worth its own item — it is not fixed here.
- This doc resolves items C and D only. A/B/E were already resolved on the issue thread
  (#1611 for A and B; `docs/AUDIT_TRAIL_PERSISTENCE_DECISION_2026-12-08.md` for E).
