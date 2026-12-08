# ci-tests.yml red on both legs — rolling-window cell counts and two stale writer-gate fixtures

Run **48146690991** (2026-12-08T19:49Z) failed. Both matrix legs failed the same step:

```
13. Run all tests (gating — known-drift quarantined)
```

Each leg: `2 failed, 10088 passed, 67 skipped, 87 deselected, 2 xfailed, 1 xpassed` —
identical failures in `test (3.11)` and `test (3.12)`:

```
FAILED tests/test_dsr_trial_baselines.py::test_baseline_never_exceeds_the_search_space_actually_tested
  - AssertionError: [{'cells': 1, 'cells_ge_20': 0, 'class': 'BOND', 'mapped': 2, ...},
                     {'cells': 9, 'cells_ge_20': 0, 'class': 'ETF', 'mapped': 12, ...}]
FAILED tests/test_trade_unit_conformance.py::test_forward_progress_carries_both_counts
  - SystemExit: refusing to publish docs/strategy_hub/forward_progress.json: the measured
    gate or its marks disagree with the registry (fix the measurement, not this page):
      PR-2026-12-03-01: measured gate publishes no trials - the denominator is UNKNOWN, the bar cannot be verified
      PR-2026-12-03-01: measured gate.t_min=None but the enforced bar is 2.5800 (max of filed 2.2400 and bonferroni_t(5)=2.5800) - re-run tools/hub_prereg_forward.py
```

A third failure of the same class was already on `main` when this branch was cut
(it landed in `d561600b6` at 20:35Z, **after** run 48146690991 ended, so CI has not
reported it yet):

```
FAILED tests/test_cost_readers_fail_loud.py::test_forward_progress_page_never_says_zero_bps_for_a_null_cost
  - SystemExit: ... KYT-01: no horizon block - the evidence kill has no fixed date to fire at (run --stamp)
                    KYT-02: no horizon block - the evidence kill has no fixed date to fire at (run --stamp)
```

## Root cause 1 — `NB_TRIALS_BY_CLASS` is compared against a rolling window

`audit_dashboard/data/pf_registry.json` is refreshed by `audit-dashboard.yml` every
3 hours. Its canonical view `by_asset_class_strategy_policy_clean_net` only covers
recent closed picks, so a slow class loses strategy cells as its older trades age out.
The committed refreshes on 2026-12-08 show it happening:

| refresh (UTC) | BOND cells | ETF cells | total rows |
|---|---|---|---|
| 11:45 | 4 | 15 | 725 |
| 12:39 | 4 | 15 | 726 |
| 15:06 | 4 | 17 | 729 |
| 19:03 | **1** | **9** | 755 |

`NB_TRIALS_BY_CLASS` (BOND 2, ETF 12) was measured on 2026-11-21 against a wider
window. The test asserted `mapped <= cells-in-today's-window`, which therefore goes
red whenever a class's slower trades roll out — it did on the 19:03 refresh. The
search space is a *historical* fact: aging trades out of a window does not un-search
those cells. The check was measuring the wrong quantity.

## Root cause 2 — two fixtures predate the writer's new refusal gates

`tools/hub_forward_progress.py` gained two refusals today and the test fixtures were
never updated to speak the same schema:

* `672e45cbc` (14:16) — `audit_measured_gates()`: the measured file must carry the
  runner-stamped `gate.trials` and `gate.t_min`. The `test_forward_progress_carries_both_counts`
  fixture copied the *registry* row (filed gate: `min_t` only, no `trials`), so `build()`
  correctly refused it. The production `docs/strategy_hub/prereg_forward.json` is fine
  (`trials=5, t_min=2.58`).
* `d561600b6` (15:35) — `build()` now calls `horizon_check()`, so every fixture test
  needs a frozen `horizon` block. `test_cost_readers_fail_loud.py`'s minimal registry
  had none.

Both are the same defect class: the writer got stricter and the fixtures kept the old
shape. Neither is a defect in the writer — the fixtures must file what the runner files.

## Fix

1. `tools/dsr_trial_baseline_report.py`
   * new `reports/dsr_trial_cells_snapshot.json` — the largest cell count ever observed
     per class in a committed registry refresh, written **monotonically**
     (`--write-cells-snapshot` can only raise a count).
   * `audit(measured, snapshot)` now compares a baseline against
     `max(today's window, snapshot)`, i.e. "cells ever tested". Today's window is only a
     lower bound; `cells_live` is still reported per row so drift stays visible.
   * over-counting is still caught — a baseline above anything ever observed is still
     `OVER` (new test pins this).
2. `tests/test_dsr_trial_baselines.py` — audits with the snapshot; adds a test that the
   snapshot never shrinks when the window does.
3. `tests/test_trade_unit_conformance.py` — stamps the runner's gate
   (`trials = family_trials[family]`, `t_min = max(filed, bonferroni_t(trials))`) onto
   the fixture row, exactly as `tools/hub_prereg_forward.py` does.
4. `tests/test_cost_readers_fail_loud.py` — files a derived `horizon` block per fixture
   test via `forward_horizon.stamp()`.

No change to `NB_TRIALS_BY_CLASS` values, no change to any live verdict, no push to main.

## Verification

* `python -m pytest tests/test_dsr_trial_baselines.py tests/test_trade_unit_conformance.py tests/test_cost_readers_fail_loud.py tests/test_forward_progress_source_gate.py tests/test_dsr_baseline_skip.py -q` →
  **61 passed**; the same three tests were the 3 failures before the change (2 in CI run 48146690991 + 1 newly on main from d561600b6).
* `python tools/dsr_trial_baseline_report.py --strict` → exit 0, every class `ok`.
* Dispatched `ci-tests.yml` on this branch; run id recorded on the kanban card.
