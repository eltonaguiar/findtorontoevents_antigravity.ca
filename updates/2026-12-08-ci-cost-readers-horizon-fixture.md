# CI Tests: forward-progress cost fixture had no frozen horizon block

**Date:** 2026-12-08
**Workflow:** `CI Tests` (`.github/workflows/ci-tests.yml`), job `test (3.11)` and `test (3.12)`
**Failing test:** `tests/test_cost_readers_fail_loud.py::test_forward_progress_page_never_says_zero_bps_for_a_null_cost`

## What was broken

`tools/hub_forward_progress.py::build()` refuses to publish when any registry test
has no frozen horizon block (added in `d561600b69bb`, "file a FIXED horizon per test
so the evidence kill can fire"). It calls `tools.forward_horizon.check`, which emits:

```
KYT-01: no horizon block - the evidence kill has no fixed date to fire at (run --stamp)
KYT-02: no horizon block - the evidence kill has no fixed date to fire at (run --stamp)
```

The test builds its own temporary registry (`kyt_preregistrations.json`) with two
tests and `gate`, but no `horizon` block, so the new gate rejects it. The test is about
cost labelling (`COST_UNDECLARED` must never render as `cost 0.0 bps`), and that
assertion never ran because `build()` raised first.

This made `CI Tests` red on every push and PR to `main`, which is the dominant red in
the fleet (95 of 200 most-recent failed runs at 2026-12-08T21:12Z).

## What changed

`tests/test_cost_readers_fail_loud.py` now freezes the fixture's horizon blocks with
the tool that owns the derivation, instead of hand-writing one:

```python
from tools import forward_horizon as fh
base = {"tests": [{..., "forward_start": "2026-12-01", "gate": gate}, ...],
        "multiple_testing": {"family_trials": {"FUTURES": 2}, "retired_trials_counted": {}}}
defs.write_text(json.dumps(fh.stamp(base, declared_at="2026-12-01T00:00:00Z")) + "\n")
```

`stamp()` is the same call `python3 tools/forward_horizon.py --stamp` performs, so the
blocks reproduce by construction and cannot drift from the derivation again.

The cost assertions are unchanged: the test still proves a null cost publishes
`COST_UNDECLARED` / `cost Unavailable` and never `cost 0.0 bps`, with the 20 bps
positive control on the same page.

## Verification

```
python -m pytest tests/test_cost_readers_fail_loud.py \
                 tests/test_dsr_trial_baselines.py \
                 tests/test_trade_unit_conformance.py -q
48 passed
```

Reproduced red first on a clean checkout of `origin/main` (`f76303268aa1`) and on
`18d9bb0198b8`, then green with this patch. The sibling failures in the same CI run
(`test_baseline_never_exceeds_the_search_space_actually_tested`,
`test_forward_progress_carries_both_counts`) were fixed upstream by `4d2be31e45ff`
and are covered by the same run.

## Related

- `d561600b69bb` — made the horizon block mandatory (cause)
- `672e45cbc9c5` — `build()` refuses a gate the registry does not declare
- `4d2be31e45ff` — peer fix for the two DSR / TD-1 fixtures in the same run
