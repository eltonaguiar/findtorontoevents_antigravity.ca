# Genome daily pipeline: Python runtime matches its dependencies

## What broke

The `strategy-permutation` job in
[DNA Genome Daily Pipeline](../.github/workflows/genome-daily-pipeline.yml)
failed in run
[48168663555](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/48168663555).
The installation log says `No matching distribution found for numpy>=2.5.5`;
the available releases require Python >=3.12, while the job used Python 3.11.18.
The downstream `quality-scoring` job had the same interpreter/manifest mismatch.

## Change

Both jobs that install [genome/requirements.txt](../genome/requirements.txt)
now use Python 3.12. Their pip cache hashes that actual manifest, rather than
the unrelated root requirements file. Dependency requirements were not lowered.

Data collection, cron, permissions, trading logic, publication steps and required
promotion gates are unchanged. No other workflow installs this manifest.

## Verification

Commands run in an isolated Python 3.12 environment:

```bash
python -m pip install --dry-run --ignore-installed --no-cache-dir \
  --python-version 3.11 --only-binary=:all: 'numpy>=2.5.5'
```

**Expected failure, exit 1:** reproduces the unavailable NumPy distribution for
Python 3.11.

```bash
python -m pip install --dry-run --ignore-installed --no-cache-dir \
  -r genome/requirements.txt
```

**Passed, exit 0:** resolves the complete manifest on Python 3.12, including
NumPy 2.5.5, pandas 3.1.2, SciPy 1.18.1, ccxt and ta. This resolver runs on the
local ARM64 host; the GitHub-hosted numerical wheel check below uses x86_64.

```bash
python -m pip install --dry-run --ignore-installed --no-cache-dir \
  --python-version 3.12 --implementation cp --abi cp312 --abi abi3 --abi none \
  --platform manylinux_2_28_x86_64 --platform manylinux2014_x86_64 \
  --only-binary=:all: 'numpy>=2.5.5' 'scipy>=1.18.1' 'pandas>=3.1.2'
actionlint -oneline .github/workflows/genome-daily-pipeline.yml
git diff --check
```

**All passed, exit 0.** The numerical wheels resolve for the GitHub-hosted
x86_64 runner. Actionlint also passes against the original workflow. A parsed
before/after comparison confirms the only changes are the two interpreter
versions and two cache paths. Independent source review quoted both original
setup-python blocks and found no significant issues.

These are resolver and static checks, **not an actual installed-environment
smoke test or a completed production pipeline run**. Full local installation
was avoided because the shared filesystem had only approximately 243 MiB free.
Fresh GitHub execution after merge is still required to verify permutation,
quality scoring, promotion and publication end to end.

## Fresh CI found a stale lint exemption

The first validation of this repair in
[workflow-lint run 48172078816](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/48172078816)
passed structural lint but failed the existing queue contract:
`exempted but unused: ['.github/workflows/ci-tests.yml']`.
CI Tests no longer sets `concurrency.queue`, but
[actionlint.yaml](../.github/actionlint.yaml) still exempted it.

Removed only that obsolete three-line exemption. No queue behavior, global
ignore, self-hosted label or test assertion was changed.
`python3 -m pytest tests/test_workflow_lint_gate.py -q` reproduced the exact
failure before the correction (1 failed, 11 passed); it passes all 12 tests
afterward. `actionlint -no-color -shellcheck= .github/workflows/*.yml` also
passes across the full workflow inventory. Independent review quoted the
original exemption and verified the correction.

This repairs the repository-wide gate that blocked fresh validation of the
Genome fix, rather than waiving its contract.

## Other checks, not changes

- ETF forward tracking recovered in run
  [48168581966](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/48168581966).
  Its historical failure is not grounds for another fix.
- DB Freshness Guardian run
  [48168663358](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/48168663358)
  reports `status_standardization: minutes_stale=None (last=None)`.
  The strict guard remains enforced; this change does not mask the missing data.
- Tracker provenance/YAML fixes already have peer-owned PRs. Their files were
  not changed in this repair.
