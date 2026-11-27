# Every dashboard build since 2026-11-24 crashed at payload assembly (`coverage.excluded_summary`)

**Date:** 2026-11-27 · **File:** `audit_trail/dashboard_generator.py` · **Status:** fixed, generator completes past the crash point.

## What was broken

`generate()` builds the payload dict, and inside it:

```python
"coverage": {
    "excluded_summary": coverage_excluded_summary(auto_expired),
},
```

`auto_expired` is a local of `collect_all_picks()` (`dashboard_generator.py:9806`), not of `generate()`. At payload
assembly `generate()` has `all_closed_including_expired` (the 4-tuple return) but no `auto_expired`, so the line
raises:

```
File "audit_trail/dashboard_generator.py", line 17272, in generate
    "excluded_summary": coverage_excluded_summary(auto_expired),
NameError: name 'auto_expired' is not defined
```

The line arrived in `acf86a0754fd` ("feat(coverage): emit coverage.excluded_summary in the dashboard payload"),
whose own plan document says it is "passing the already-in-scope `auto_expired` list" — it was not in scope. The
accompanying test only greps the source for the literal string, so it passed while the build could never finish.

**Impact:** `python -m audit_trail.dashboard_generator` cannot produce a payload from 2026-11-24 onward. The live
site keeps serving whatever the last successful run produced, which is why the payload looked healthy at 17:36Z
while the code on `main` was failing.

## What changed

1. In `generate()`, next to the FLAT display cohort, derive the real cohort:

   ```python
   _auto_expired_cohort = [p for p in all_closed_including_expired if _is_auto_expired_pick(p)]
   ```

   `_flat_expired_rows` (defined immediately above) is a *display budget* capped at 15 % of `MAX_CLOSED_PICKS`;
   the coverage summary needs the **uncapped** cohort, which is what this is.
2. Pass `_auto_expired_cohort` to `coverage_excluded_summary()`.
3. `tests/test_dashboard_coverage_wiring.py`: the assertion that locked in the broken call is replaced by one that
   requires the in-scope cohort and explicitly forbids `coverage_excluded_summary(auto_expired)` from returning.
   The "built before the payload" ordering test now checks the new symbol.

## Verification

```bash
python3 -m py_compile audit_trail/dashboard_generator.py          # COMPILE OK
~/freellm/.venv/bin/python -m pytest tests/test_dashboard_coverage_wiring.py \
    tests/test_excluded_cohorts_coverage.py tests/test_dashboard_flat_rows.py -q
# 14 passed
```

Then a real end-to-end `generate()` run (the check that found the bug in the first place): the run now passes the
crash point and proceeds into resolver work. The payload's `coverage.excluded_summary` and
`summary.flat_published_rows` are read from that run.

## Lesson

`py_compile` and a source-text test cannot see a NameError in a 19,000-line function. Only executing `generate()`
can. The build takes minutes and needs network + DB, which is exactly why nobody ran it before merging — and why a
one-line wiring change sat on `main` breaking the pipeline for three days.
