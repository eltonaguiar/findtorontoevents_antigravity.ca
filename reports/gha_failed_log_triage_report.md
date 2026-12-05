# GHA failed-log triage — 101 workflows, log bodies actually read

**Generated:** 2026-12-04
**Repo:** `eltonaguiar/findtorontoevents_antigravity.ca`
**Tool:** `tools/gha_failed_log_triage.py`
**Data:** `reports/gha_failed_log_triage.json`
**Input:** the 101 ledger rows whose `failed_steps` list was non-empty

## What this closes

The coverage ledger (`reports/gha_workflow_coverage_ledger.md`) attributes a
failure to a **job/step name**. A step name is a claim. This pass pulls the
actual log body for the most recent failed run of all 101 workflows and reads
what the failure really was. ~17 MB of log text.

Coverage: **101/101 workflows, 100%**, 0 unsampled.

## Headline: 61 of 101 "failing" workflows are failing <5% of runs

The single most important number, and the one that re-frames the whole exercise:

| Failure rate over sampled runs | Workflows |
|---|---|
| ≥10% of runs | 33 |
| 5–10% | 7 |
| <5% (transient / one-off) | 61 |

Many of the 96 workflows the ledger bucket-labels `some_failures` are `1
failure in 300 runs`. Calling those "failing workflows" is technically true and
practically misleading. Only 33 are worth anyone's time.

## Root causes (101 triaged)

| Cause | n |
|---|---|
| `step_failed_no_diagnostic` | 32 |
| `missing_file` | 12 |
| `python_module_missing` | 11 |
| `git_push_rejected` | 11 |
| `db_access_denied` | 4 |
| `sandbox_eperm` | 3 |
| `git_merge_conflict` | 3 |
| `dependency_install_failed` | 3 |
| `setup_python_failed` | 3 |
| `db_connect_failed` | 2 |
| `browser_install_failed` | 2 |
| `dns_resolve_failed` | 2 |
| `ftp_auth_failed` | 2 |
| `log_fetch_failed` | 2 |
| `assertion_failed`, `json_decode_error`, `modsecurity_block`, `rate_limited`, `test_failed`, `upstream_unavailable`, `missing_shell_binary`, `unknown_runner_label`, `staleness_gate_fired` | 1 each |

By nature: **code 74 · infra 16 · auth 6 · external 2 · data-gate 1 · unknown 2**.

`staleness_gate_fired` is the one bucket that is **working as designed** — a
freshness gate going red because the data is old. It must not be "fixed" by
loosening the gate.

## The 33 that matter (≥10% failure rate)

### Biggest by absolute run count

| Rate | Failures | Cause | Workflow | Read |
|---|---|---|---|---|
| 88.5% | 177/200 | browser_install_failed | `sports-smoke-and-e2e.yml` | Playwright chromium install fails on the runner. Dominates the whole repo's red count. |
| 53.0% | 53/100 | log_fetch_failed | `robust-edge-miner.yml` | Fixed in PR #1391 (truncate-then-swallow). Root cause was miner emitting no JSON; now fails loudly with the real reason. |
| 43.8% | 7/16 | db_connect_failed | `backtest-trades-import.yml` | MySQL unreachable from runner. |
| 38.0% | 38/100 | step_failed_no_diagnostic | `sign-coherence-gate.yml` | Fails at `Gate decision`. **Needs a human**: a gate step with no log diagnostic cannot be auto-triaged. |
| 19.3% | 58/300 | git_push_rejected | `qa-market-validation.yml` | Commit contention — matches the earlier COMS root cause #1. |
| 19.0% | 19/100 | step_failed_no_diagnostic | `mirror-site.yml` | No diagnostic emitted. |
| 18.0% | 54/300 | dependency_install_failed | `signal_tracking.yml` | `Install deps` fails — likely transient registry/network. |
| 17.7% | 53/300 | dependency_install_failed | `market_beating.yml` | Same shape as above. |
| 15.0% | 15/100 | db_access_denied | `db-sync-to-mirror.yml` | Known: needs a cPanel MySQL grant (handoff doc exists). |
| 14.0% | 42/300 | assertion_failed | `ci-tests.yml` | Real test failures. |
| 12.3% | 37/300 | browser_install_failed | `ci.yml` | Same Playwright install class as sports-smoke. |

### Worth flagging for decision

- **`workflow-lint.yml` 31.6% (6/19)** — `unknown_runner_label` (`gx10`). This is
  the gate I restored; the `.github/actionlint.yaml` fix landed in PR #1387, so
  failures before that commit are historical. Verify it stays green after merge.
- **`deploy-fte-integrations.yml` 50% (2/4)** — `ftp_auth_failed` (530). Matches
  the buffy-laptop COMS note "FTP 530 blocks the new integrations deploy".
  Credential issue, not code.
- **`db-secret-scan.yml`, `mermaid-test-deploy.yml`, `clear-channel-command.yml`,
  `ops-laptop-*`** — 100% but n=1–2 and all last ran 2026-11-26 or earlier.
  Dead/one-shot on their own terms; not recurring breakage.

## The 32 `step_failed_no_diagnostic` rows

These are runs whose log archive contains **no diagnostic line at all** — only
post-job cleanup (`Cleaning up orphan processes`, `Removing credentials config`).
GitHub still knows which step failed, so the step name is the surviving
evidence:

| Failing step (top) | n |
|---|---|
| `Commit results` / `Commit updated…` / `Commit snapshot` / `Commit the ledger record` / `Commit updates` | 7 |
| `Refresh and verify both database hosts` | 2 |
| `Deploy to live site via FTP` / `Deploy to production via FTP` / `FTP deploy to production` | 3 |
| `Scan for duplicated large blobs…`, `Clear Channel`, `Gate decision`, `Run portfolio manager`, `Run Outcome Resolver`, `Download from findtorontoevents.ca (50MB FTP)`, … | 1 each |

The commit-step cluster **independently reproduces the earlier COMS root cause
#1** (commit contention), found by a different method. Two independent
approaches agreeing is the strongest signal in this audit.

## Precision — read this before quoting the numbers

These labels are heuristic. Four defects were found and fixed **in my own
classifier** during this pass, each of which had produced a wrong answer:

1. **Bare `429` matched a commit SHA.** `Commit: b8a594ea514ff44cadb5342986c68`
   → mislabelled as `rate_limited`. Fixed by requiring `HTTP 429` /
   `Too Many Requests`.
2. **`gh run view --log` returns 0 bytes against this repo.** Verified against
   run 47241386186, which has a readable log. Switched to the REST
   `/actions/runs/{id}/logs` ZIP endpoint.
3. **Concatenating job logs then reading the tail is wrong.** The archive is
   ordered by filename, not time, so the "last 4 lines" could come from a job
   that merely queued while a *different* job carried the real error. This
   produced a wave of false `runner_never_started` labels. Fixed by classifying
   **per job** and letting a concrete error in any job beat a queued tail in
   another.
4. **`PASSED` pytest lines matched failure patterns.** A test named
   `test_auth_failure_aborts_without_retry[1-Permission denied] PASSED` was read
   as `permission_denied`. Fixed by excluding `PASSED` and handled-degradation
   messages (`not available (using defaults)`).

Consequence: **treat `step_failed_no_diagnostic` (32) as unresolved, not as a
cause.** It means "the log did not say", and should be read via the step name.
The other 69 are specific enough to act on.

## Reproduce

```bash
python3 tools/gha_workflow_coverage_audit.py --fetch   # builds /tmp/gha_coverage/rows.jsonl
python3 tools/gha_failed_log_triage.py                 # ~2 API calls x 101 workflows
python3 -c "import json;d=json.load(open('reports/gha_failed_log_triage.json'));print(d['by_label'])"
```

Resumable: rows already present in the output JSON are kept unless `--refresh`.