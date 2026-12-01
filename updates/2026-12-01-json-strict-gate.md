# CI gate: reject bare NaN / Infinity in committed JSON

**Date:** 2026-12-01 · `tools/check_json_strict.py`,
`.github/workflows/json-strict-gate.yml`, `tests/test_check_json_strict.py`

## What was broken

`ci.yml` failed four times on 2026-12-01 with:

```
audit_dashboard/data/feature_signals_latest.json: not strict JSON (NaN)
```

A bare `NaN` is valid to Python's `json.loads` and **fatal to a browser**:
`JSON.parse` rejects the entire document, so the panel renders "no data" on an
HTTP-200 file with a healthy byte count.

A gate for this already existed — two of them:

| gate | scope |
|---|---|
| `ci.yml` → "Build — deployable static tree is consistent" | `audit_dashboard/data/*.json` |
| `audit-dashboard.yml` → "Enforce strict JSON on audit data sidecars" | `audit_dashboard/data/*.json` |

Both are scoped to that single directory. A repo-wide scan finds **186 tracked
JSON files** carrying bare tokens — `data/`, `copy_trader_intel/data/`,
`signal_aggregator/data/`, `backtest_results/`, `research/` — none of which pass
through either gate. So the gap was not "no gate", it was "no gate outside one
directory".

## What changed

- **`tools/check_json_strict.py`** — repo-wide, baseline-aware. `git grep`
  prefilters tracked `*.json` for a bare token; a match is confirmed with
  `json.loads(..., parse_constant=raise)` so a `"NaN"` **string** is not a false
  positive. Exits 1 naming every new offender.
- **`tools/json_strict_baseline.json`** — the 186 pre-existing offenders, by
  **exact path, never a glob**. A glob would silently absorb every future file
  in that directory, which is how baselines stop meaning anything. `feature_signals_latest.json`
  is deliberately **absent**, so any regression there fails immediately.
- **`.github/workflows/json-strict-gate.yml`** — runs on push to main, PR, and
  dispatch; runs the scan and its self-tests.
- **`tests/test_check_json_strict.py`** — 10 tests driving real `git grep` in
  throwaway repos.

## Two pattern bugs found while testing (both caused a silent PASS)

The first two versions of this tool reported a confident **PASS over 186 real
offenders**. Both bugs were in the prefilter, and neither is visible in a Python
`re` test:

1. `\s` is not POSIX ERE. `git grep -E ':\s*NaN'` matches nothing, so the scan
   returned zero files and the gate said PASS.
2. `[,}]]` closes the bracket expression at the first `]`. That pattern meant
   "comma-or-brace **followed by a literal `]`**", matching almost nothing.
3. A third bug was caught by a test rather than by inspection: the delimiter set
   omitted `,`, so `[1.0, Infinity]` was missed.

Final pattern: `(:|\[|,)[[:space:]]*(NaN|-?Infinity)`.

Because a broken scan and a clean tree look identical, `offenders()` now returns
`None` — and the tool exits **2** — when `git grep` itself fails. It never
reports a pass it could not establish.

## Verification

```
python3 -m pytest tests/test_check_json_strict.py -q      → 10 passed
python3 tools/check_json_strict.py                        → PASS, 186 baselined, 0 new, exit 0
```

Regression proof, run against the real repository:

```
# inject the exact 2026-12-01 bug: json.dumps default allow_nan=True
d['_probe'] = float('nan'); p.write_text(json.dumps(d, indent=2))

python3 tools/check_json_strict.py
→ 187 file(s) (1 new, 186 baselined)
→ FAIL: audit_dashboard/data/feature_signals_latest.json
→ exit 1

# restore
→ PASS, exit 0, git status clean for that file
```

A separate probe copying an offending payload to a fresh path also failed with
exit 1 and named the new file, confirming the baseline does not absorb new
paths. Workflow YAML parses (`yaml.safe_load` → `jobs: ['strict-json']`).

## Not done

The 186 baselined files are **not fixed**. Most are historical backtest/research
artifacts that no browser reads. They are recorded rather than repaired so the
gate could land green; the tool prints a note when a baseline entry stops
offending so the list can shrink. `research/GATEKEEPER_CV_VERIFICATION_2026-12-01.json`
is another agent's artifact and was baselined rather than edited.
