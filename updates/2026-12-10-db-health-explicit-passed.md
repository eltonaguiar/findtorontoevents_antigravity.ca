# `db_health.json` has no contradiction - and that is the problem

## What I thought, and what is true

I carried a note that `db_health.json` was self-contradictory: "per-check `ok: true` vs `overall.checks_failed: 2`". The
live payload (`generated_at 2026-12-10T09:09:10Z`) does look like that:

```
overall: {"checks_run": 5, "checks_passed": 3, "checks_failed": 2, "any_red": true,
          "harness_healthy": false, "banner_should_show": true}
checks:  pnl_integrity ok=True  ghost_rows ok=True  open_bloat ok=True
         won_pnl_contradiction ok=True  status_standardization ok=True
```

Every check says `ok: true`, and two of them are failures.

It is not a contradiction. `tools/db_health_check.py`:

```python
checks_failed = sum(1 for c in checks.values()
                    if not c["ok"] or not c.get("data", {}).get("threshold_pass", True))
any_red = any(c.get("data", {}).get("tier") == "red" for c in checks.values() if c["ok"])
```

`ok` means **the check ran**. The verdict lives in `data.threshold_pass` and `data.tier`:

| check | `ok` | `data.threshold_pass` | `data.tier` | detail |
|---|---|---|---|---|
| `pnl_integrity` | true | true | green | |
| `ghost_rows` | true | **false** | **red** | 24,066 rows across 11 cohorts |
| `open_bloat` | true | **false** | **red** | open_count 26,570 |
| `won_pnl_contradiction` | true | true | green | |
| `status_standardization` | true | true | green | |

The corpus already says this plainly in `reports/audit-integrity-failure-attributed-2026-12-10T0250Z.md`: *"`ok` means the
check ran, and the verdict is `data.tier`. That is a naming trap worth stating plainly: anyone filtering on `ok` would
conclude five clean checks and no banner."* My note was the stale one; the corpus was right.

## But a trap that catches its reviewer is worth removing

A field named `ok` that is true on a red check is a defect in the artifact's shape even when its arithmetic is right. So
each check now carries the fields a consumer should actually read:

```python
check["passed"]  = bool(check.get("ok") and data.get("threshold_pass", True))
check["verdict"] = data.get("tier") or ("error" if not check.get("ok") else "unknown")
check["tier_label"] = tier
```

and `overall` is derived from exactly those, so there is one definition of "passed" instead of two:

```python
checks_failed = sum(1 for c in checks.values() if not c["passed"])
any_red       = any(c.get("verdict") == "red" for c in checks.values())
"checks_passed": sum(1 for c in checks.values() if c["passed"])
```

## Verified on the live shapes

The patched `_annotate_check` was extracted from the file and run against the current live `checks` block:

```
pnl_integrity            ok=True  passed=True   verdict=green
ghost_rows               ok=True  passed=False  verdict=red
open_bloat               ok=True  passed=False  verdict=red
won_pnl_contradiction    ok=True  passed=True   verdict=green
status_standardization   ok=True  passed=True   verdict=green

derived: checks_passed=3 checks_failed=2 any_red=True
live:    checks_passed=3 checks_failed=2 any_red=True    AGREE: True
```

An errored check (`ok: false`, no data) annotates as `passed=False, verdict=error` - and still counts toward
`checks_failed` and `harness_healthy`, as before.

`python -m py_compile` clean. The next `db_health_check` run will publish the new fields; until then the artifact is
unchanged and still correct, just harder to read.
