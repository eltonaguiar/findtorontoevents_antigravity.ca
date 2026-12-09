# Two `main` reds: duplicated `env:` in now-scanner.yml, and stale action pins

Date: 2026-12-09
Commit under repair: `4097f5d3807a8` — "fix(gha): put the repo root on sys.path for `python path/to/script.py` steps (v2) (#1728)"

## What was broken

`.github/workflows/now-scanner.yml` carried **two top-level `env:` blocks**:

- line 8 — `AUDIT_DB_PASS: ${{ secrets.DB_PASS_STOCKS || secrets.MYSQL_PASSWORD }}`
- line 18 — the `PYTHONPATH: ${{ github.workspace }}` block added by #1728

YAML silently keeps the last duplicate mapping key, so the workflow *file* loaded, but the
workflow-runner's strict parser rejected it and actionlint failed the whole repo lint:

```
actionlint: 1.7.7
workflow files matched: 421 (minimum 300)
.github/workflows/now-scanner.yml:18:1: key "env" is duplicated in workflow. previously defined at line:8,col:1 [syntax-check]
```

This produced two red checks on `main` at `4097f5d`:

| Check | Run id | Symptom |
|-------|--------|---------|
| `Workflow lint (actionlint)` | 48225017378 | `key "env" is duplicated` (exit 1) |
| `.github/workflows/now-scanner.yml` | 48225014962 | workflow itself invalid ("log not found") |

The actionlint job had been red on three consecutive `main` commits (`09f34ae`, `ccba9cc`,
`4097f5d`), so this was not a one-off flake.

## What was changed

Merged the two blocks into a single top-level `env:` that keeps **both** keys:

```yaml
env:
  AUDIT_DB_PASS: ${{ secrets.DB_PASS_STOCKS || secrets.MYSQL_PASSWORD }}
  # Repo root on sys.path: steps run `python path/to/script.py`, so sys.path[0] is
  # the script's own directory and repo-root packages (tools/, alpha_engine/, ...)
  # were invisible -- the step printed 'No module named ...' and silently skipped.
  PYTHONPATH: ${{ github.workspace }}
```

No behaviour change: the workflow-level `AUDIT_DB_PASS` fallback is preserved, the scanner
step's own `env:` still overrides it with `secrets.MYSQL_PASSWORD`, and `PYTHONPATH` is
unchanged.

## How it was verified

```
$ python3 -c "import yaml; d=yaml.safe_load(open('.github/workflows/now-scanner.yml')); print(sorted(d['env']))"
['AUDIT_DB_PASS', 'PYTHONPATH']

# duplicate top-level key sweep over every workflow file
$ python3 <scan of on/jobs/env/permissions/concurrency/name>
duplicates: 0

# exactly what the CI job runs
$ actionlint -no-color -shellcheck= .github/workflows/*.yml
files: 421
actionlint exit=0

# the PYTHONPATH guard + its test module are unaffected
$ python3 tools/check_workflow_pythonpath.py
repo-package-as-script guard: 640 invocation(s) checked, 0 violation(s)
$ python3 -m pytest tests/test_workflow_pythonpath.py -q
13 passed
```

## Second, previously masked red: pin floor ratchet

With the YAML syntax error gone, `actionlint`'s next step ran for the first time in three
commits and failed:

```
E  AssertionError: Workflow action pins below the fleet floor:
E      .github/workflows/prereg-denominator-guard.yml:40 pins actions/checkout@v6 (floor v7)
E      .github/workflows/prereg-denominator-guard.yml:42 pins actions/setup-python@v6 (floor v7)
```

`tests/test_action_pin_baseline.py` ratchets every `uses:` to `MIN_MAJOR`
(`actions/checkout: 7`, `actions/setup-python: 7`); that one workflow was never bumped. Both
pins are now `@v7`, matching the 434 other `actions/checkout` uses in the fleet.

```
$ python3 -m pytest tests/test_action_pin_baseline.py -q
9 passed
```

## Note on the earlier pythonpath red

The previous main red (`CI Tests` run 48217150313,
`test_real_repository_guard_fails_when_pythonpath_is_stripped`,
`assert 0 == 1`) is **already fixed on `main`**: that run predates `4097f5d`, and the whole
`tests/test_workflow_pythonpath.py` module passes (13/13) on current `origin/main`.
No further work is needed for it.
