# Three GHA defects behind the red wall — 2026-12-05

Survey trigger: "look into github actions and see if anything else we need to look into".
Last 100 runs had 9 failures across 4 workflows; three of them were single-cause and fixable.

## 1. `strategy-exploration.yml` — invalid workflow file (5 of 9 failures)

**What was broken.** The "Run exploration" step declared

```yaml
        env:
          # FRED is public, no key needed
          # Binance is public, no key needed
        run: |
```

An `env:` key whose only children are comments is not a mapping. The file is therefore
invalid as an Actions workflow, so GitHub refuses to register it and reports a phantom run
named after its path (`gh run list` shows `workflowName` = `.github/workflows/strategy-exploration.yml`,
not "Strategy Exploration (Scheduled)") that fails instantly on every push, on every branch.
`workflow-lint.yml` failed on the same thing and blocked PRs #1461–#1463:

```
.github/workflows/strategy-exploration.yml:31:13: expecting a single ${{...}} expression
or mapping value for "env" section, but found plain text node [syntax-check]
```

**What changed.** The empty `env:` block was deleted and the "no secrets needed" fact kept
as a comment on the step. If a variable is ever needed it must be added as `KEY: value`.

## 2. `gha-workflow-census.yml` — helper called with no arguments (1 failure)

**What was broken.** The step committed the census itself and then called
`safe_commit_push.sh` with no arguments. The helper does `commit_msg="$1"` under `set -u`,
so it died after the commit had already been made:

```
[main f4934803] chore(gha): workflow census 2026-12-05T12:28Z [skip ci]
.github/scripts/safe_commit_push.sh: line 86: $1: unbound variable
##[error]Process completed with exit code 1.
```

The commit landed, the push never ran, and the run went red — a false alarm that also
skipped the retry logic the helper exists to provide.

**What changed.** The census no longer commits first: it checks for a diff, then hands the
message and the file to the helper, which does add + commit + push with backoff. The
helper also now exits 2 with a usage message on a zero-argument call instead of an
`unbound variable` crash, so the next caller gets a readable error.

## 3. `tests/test_reports_json_parseable.py` — stale pin made CI Tests red (1 failure)

**What was broken.** `PARSED_ARTIFACT_COUNT` was 462; `origin/main` carries 464 top-level
committed `reports/*.json`. Two artifacts landed after the pin without a re-measure:

- `reports/fu_es_trend_extended_ledger.json`
- `reports/fu_nq_trend_extended_ledger.json`

Both are generated futures extended-trend forward ledgers, not scratch files, so the
inventory legitimately grew.

```
FAILED tests/test_reports_json_parseable.py::test_parseable_artifact_inventory_is_pinned
AssertionError: 464 committed `reports/*.json` artifacts (source: git ls-files), pinned 462
```

**What changed.** Pin moved 462 → 464 with the two filenames recorded next to it. The pin
is still an exact count, so a *removal* still fails loudly.

## How it was verified

- `actionlint -no-color -shellcheck= .github/workflows/*.yml` — clean, no findings
  (previously one `syntax-check` error on strategy-exploration.yml).
- `bash -n .github/scripts/safe_commit_push.sh` — parses; zero-arg call exits 2 with usage.
- `python3 -m pytest tests/test_reports_json_parseable.py -q` on this branch (464 top-level
  artifacts) — see PR checks.

## Not fixed here (flagged for a decision, not a patch)

- **13 workflows are `disabled_manually`**, including `db-secret-scan.yml` (a security
  scan), `ai-tournament-pipeline.yml`, the sports refresh group and
  `battleground-mass-backtest-part2.yml`. Disabled means no runs, no alerts, and nothing
  in CI notices.
- **Dependabot / vulnerability alerts are disabled** for the repo (`404`/`403` from the
  REST endpoints), so dependency CVEs are not reported anywhere.
- **9 PRs are open** (#1380, #1391, #1438, #1440, #1441, #1458, #1461, #1462, #1463); the
  three `port/*` PRs were failing only on the `strategy-exploration.yml` lint error above.
