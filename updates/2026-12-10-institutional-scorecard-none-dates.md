# Institutional scorecard crashed on `None` dates on every live run

**Date:** 2026-12-10

## What was broken

`alpha-engine-live` (run 08:35Z, conclusion **success**) logs:

```
File "alpha_engine/institutional_scorecard.py", line 361, in score_risk_management
    sorted_picks = sorted(closed_picks, key=lambda p: p.get("exit_date", ""))
TypeError: '<' not supported between instances of 'NoneType' and 'str'
```

Three bugs of one class, all of the form "a default that does not cover `None`":

| Line | Code | Fails when |
|------|------|-----------|
| 361 | `p.get("exit_date", "")` | `exit_date` exists with value `None` |
| 555 | `p.get("entry_date", "")` | `entry_date` exists with value `None` |
| 406 | `p.get("regime_at_entry", "").lower()` | `regime_at_entry` is `None` |

`.get(k, "")` only supplies the default when the **key is missing**. A closed pick that
carries `exit_date: None` sorts against `str` and raises; a `None` regime raises
`AttributeError` on `.lower()`.

`cycle_metrics_runner.py` catches exceptions **per module** and reports
`modules_ok/modules_run`, so the scorecard was computed each run **without** its
risk-management (45 pts) and validation (45 pts) components and the workflow stayed
green. That is why `alpha-engine-live` sat in the corpus as SILENT_FAILURE while the run
list showed success.

## Fix

```python
sorted_picks    = sorted(closed_picks, key=lambda p: str(p.get("exit_date") or ""))
sorted_by_date  = sorted(closed_picks, key=lambda p: str(p.get("entry_date") or ""))
if str(p.get("regime_at_entry") or "").lower() in (...)
```

`str(x or "")` covers missing, `None`, and non-string values, and keeps ordering
semantics: an absent date sorts first, real dates stay ascending.

## Verification

`tests/test_institutional_scorecard_none_dates.py` — 7 tests.

- Against **unpatched** `origin/main`: **4 failed**, with the same
  `TypeError: '<' not supported between instances of 'NoneType' and 'str'` seen in production.
- Against the patched module: **7 passed**.

The RED run is the proof the test catches the defect rather than merely passing.

## Not changed

`cycle_metrics_runner` still catches per module and exits 0. Making a failed module fail
the workflow is a separate decision (it would have turned every live run red for weeks of
data that already contains `None` dates); the scoring bug itself is fixed here.
