# Scheduled workflows: preserve installation, sync and serialization failures

## What was broken

- `alpha-engine-live.yml` chained the required install and optional CatBoost
  install with `&& ... || echo`. A required-install failure reached the
  optional message and returned success.
- Its full MySQL sync exhausted both retries, printed an error, then returned
  the successful `tail` status. The outcome-gated failure warning could be
  skipped despite a failed sync.
- `hyro_quan_bridge.py` used a NumPy serializer for saved JSON but not verbose
  output. A NumPy scalar raised `TypeError` after saving, and also failed
  verbose-only execution. Its serializer existed only inside the save branch.

These are reproducible source defects, not a claim that every successful
historical run encountered them. They were first isolated during the
scheduled-workflow raw-log and source review, then reproduced against main
snapshot `0ee162737eec64174abdbc2e04a858e118ad7a75`.

## What changed

- Separate the required installation from optional CatBoost installation.
  Keep CatBoost optional and let a required-install failure stop the step.
- Explicitly exit 1 after exhausted full-sync retries. Preserve successful
  exits, authentication-failure short-circuiting, and the existing
  `continue-on-error`/downstream-warning contract.
- Move the existing serializer before both output branches and pass it to
  verbose `json.dumps`. Preserve atomic saving, the 6,000-character preview
  limit, existing conversions, and the symbol-regression guard.

## Verification

`python3 -m pytest -q tests/test_scheduled_workflow_failure_paths.py`:

- Before the changes: **4 failed, 4 passed**, reproducing all three defects.
- After the changes: **8 passed**.
- Cases include required/optional installation failure, successful sync,
  exhausted retries, authentication rejection without retry, verbose NumPy
  serialization with and without saving, equality of printed/saved data, and
  preservation of an existing larger-symbol output.

`actionlint -config-file .github/actionlint.yaml -shellcheck= -pyflakes= .github/workflows/alpha-engine-live.yml`:
**passed**, using the existing repository configuration.

`python3 -c "import ast; from pathlib import Path; ast.parse(Path('tools/hyro_quan_bridge.py').read_text())"`:
**passed**.

Independent read-only review found no significant issue and quoted original
lines from both production files before PR creation.

Tests execute the actual workflow shell bodies with subprocess commands
stubbed, and the bridge's actual output-tail AST without importing or running
its scanning/data-fetching prefix. No packages were installed, no database was
contacted, and no market scanner or dashboard generator was run locally.
Full-repository CI and fixed-revision production execution are separate gates;
these local tests do not establish deployment.
