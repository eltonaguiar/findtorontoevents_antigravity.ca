# CI: the feature-signals writer was emitting invalid JSON

**Date:** 2026-12-01
**Symptom:** `CI` failed 4 times in one night, all with the same step error:

```
BUILD FAILED:
  audit_dashboard/data/feature_signals_latest.json: not strict JSON (NaN)
##[error]Process completed with exit code 1.
```

## What was broken

`tools/feature_signals/orchestrator.py` wrote its output at four sites with:

```python
path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
```

`json.dumps` defaults to **`allow_nan=True`**, so any `float('nan')`, `inf` or `-inf` in the payload is
serialised as the bare token `NaN` / `Infinity` / `-Infinity`. Those are **not valid JSON** — they are a
Python extension. `json.loads` reads them back without complaint, so the bug is invisible to every Python
consumer and only surfaces in a strict parser. The deployable-static-tree check is strict, so it failed.

`origin/main` carried **3 bare `NaN` tokens** in `audit_dashboard/data/feature_signals_latest.json`, last
written by `ff5be3625672 chore(audit): refresh feature_signals [skip ci]`. Because that file is regenerated
by a workflow with `[skip ci]`, the breakage lands on main *after* the CI that would have caught it — so it
poisons the next unrelated CI run instead.

## What changed

1. **`tools/feature_signals/orchestrator.py`** — added `_json_safe()` (recursive NaN/inf → `None`, NaN
   detected via `obj != obj` to stay import-free) and `_write_json()` which always calls
   `json.dumps(..., allow_nan=False)`. All four write sites now route through it. `allow_nan=False` means
   that if a non-finite value ever slips past the sanitiser, the write **raises** instead of silently
   producing a broken file.

2. **`tests/test_feature_signals_json_strict.py`** — 8 tests. They pin the contract by parsing the written
   bytes with `parse_constant` set to a function that raises, i.e. a parser that refuses NaN. One test
   asserts that plain `json.dumps` *would* have failed, so the reason this exists stays visible.

3. **`tools/sanitize_json_nan.py`** — one-shot remediation for files already broken on disk. Conservative:
   only touches files containing a non-strict token, `--dry-run` reports without writing, `--scan` walks a
   directory.

## Verification

```
tests/test_feature_signals_json_strict.py .... 8 passed
```

Sanitiser proven against the actual broken file from `origin/main`:

| | NaN tokens | strict parse |
|---|---|---|
| before | 3 | fails |
| after `tools/sanitize_json_nan.py` | 0 | **passes** |

`py_compile` clean on the orchestrator.

## What still needs doing

The generator fix stops **recurrence**, but the broken file is still on `main`. To clear the failing CI
immediately, from a checkout of main:

```bash
python3 tools/sanitize_json_nan.py audit_dashboard/data/feature_signals_latest.json
git commit -am "fix(audit): sanitise NaN in feature_signals_latest.json"
```

Not done from here because it requires a push to main, which needs explicit approval.

## Related

The `[skip ci]` on the auto-refresh commit is the structural reason a data file can break CI without the
producing commit ever being checked. Worth considering whether refresh commits should run the strict-JSON
check at minimum rather than skipping CI entirely.
