# PR #1391 — disabled-schedule exemption for stub workflows

**Date:** 2026-12-06
**Scope:** `.github/workflows/swing_screener_daily.yml`, `.github/workflows/value_resolver_quarterly.yml`, `tests/test_ueps_workflow_yaml.py`
**Fixes:** PR #1391 red on `test (3.11)` / `test (3.12)` (run `47537079420`)

## What was broken

The PR comments the `schedule:` trigger out of two workflows because the module they
invoke does not exist:

```yaml
  # schedule:  # COMMENTED OUT — runner module not yet implemented
```

Four tests in `tests/test_ueps_workflow_yaml.py` then failed with `KeyError: 'schedule'`:

- `test_runtime_workflow_has_valid_cron[swing_screener_daily.yml-True]`
- `test_runtime_workflow_has_valid_cron[value_resolver_quarterly.yml-True]`
- `test_swing_screener_daily_cron_is_weekdays_14utc`
- `test_value_resolver_quarterly_cron_is_first_of_quarter`

The obvious "fix" — restoring the commented-out schedules — would be wrong. Verified by
inspection: `alpha_engine/swing_screener_runner` and `alpha_engine/value_resolver_runner`
do **not** exist (`alpha_engine/swing_screener.py` and `alpha_engine/value_screener_runner.py`
are different modules). A live cron invoking a missing module is strictly worse than no
cron, and both workflows already guard with `importlib.util.find_spec(...)`, so the
schedule would have fired and done nothing.

## What changed

Each workflow declares its disabled schedule in a machine-readable comment:

```yaml
  # schedule-disabled: alpha_engine.swing_screener_runner
```

`tests/test_ueps_workflow_yaml.py` gained `disabled_schedule_reason(filename)`, which
returns the module name when that marker is present. The four tests skip only under that
marker.

The exemption cannot rot into a blanket skip: `disabled_schedule_reason()` checks whether
the named module's file exists on disk and **raises `AssertionError` if it does** — so the
day someone implements the runner, these tests fail and force the schedule back on and the
marker out.

Existence is checked with `Path.exists()` rather than `importlib.util.find_spec()` on
purpose: importing `alpha_engine` drags in deps (`pandas`) this suite otherwise does not
need, and the repo root is not always on `sys.path` for it.

## Verification

```
$ python3 -m pytest tests/test_ueps_workflow_yaml.py -q
33 passed, 4 skipped in 0.22s
```

The 4 skips are the adjusted tests, each naming its workflow and missing runner.

Non-vacuity check — injecting a fake runner makes the guard fire, then removing it restores
the skip:

```
$ touch alpha_engine/swing_screener_runner.py && python3 -m pytest tests/test_ueps_workflow_yaml.py -q
FAILED ... test_runtime_workflow_has_valid_cron[swing_screener_daily.yml-True]
FAILED ... test_swing_screener_daily_cron_is_weekdays_14utc
$ rm alpha_engine/swing_screener_runner.py && python3 -m pytest tests/test_ueps_workflow_yaml.py -q
33 passed, 4 skipped
```

Both workflows were also confirmed to still parse as YAML with `on: {workflow_dispatch}`
(so dispatch-only invocation still works).

## Not claimed

This unblocks the PR's test job. It does **not** implement either runner, so
`swing_screener_daily` and `value_resolver_quarterly` remain dispatch-only until those
modules land.
