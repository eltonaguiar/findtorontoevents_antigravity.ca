# GHA concurrency / cron-stagger fix + rescued GHA QA tooling

**Date:** 2026-12-02
**Branch:** `buffy/rescue-tmp-gha-20261202`
**Provenance:** Rescued from throwaway `/tmp` git worktrees before a disk reclaim deleted them. Nothing here was authored in this session; this document records what was preserved, what changed, and how it was checked.

---

## 1. What was broken

### Scheduled workflows cancelling their own predecessor

Four workflows carried `cancel-in-progress: true` under `concurrency`:

| Workflow | Was | Now |
|---|---|---|
| `.github/workflows/anti-overfit-gate.yml` | `cancel-in-progress: true` | `false` + comment |
| `.github/workflows/gha-workflow-audit.yml` | `cancel-in-progress: true` | `false` + comment |
| `.github/workflows/ops-log-audit.yml` | `cron: '*/30 * * * *'` | `cron: '5-59/30 * * * *'` |
| `.github/workflows/realtime-challenge.yml` | `cron: "*/15 * * * *"` | `cron: "12-59/15 * * * *"` |

Cancelling a superseded run is **correct** for a pure CI job — the new commit makes the old build irrelevant. It is **wrong** for a scheduled writer: when a job overruns its interval, the next tick kills the run mid-write, so the work is neither completed nor queued. The observable symptom is a workflow that looks green or cancelled forever and never accumulates a finished pass.

The two cron edits address the second half of the same problem: minute `0` is the slot GitHub documents as the busiest, where scheduled runs are most likely to be dropped. Offset ranges (`5-59/30`, `12-59/15`) keep the same cadence but land in a less contended minute. Note that `*/30` was 12 runs/hour only in the sense of two ticks per hour — the edit does not change the frequency, only the phase.

### No structural lint on 391 workflow files

There was no `actionlint` gate at all. The gate in this PR is the first one, and its first CI run failed on three pre-existing expression errors — see §6. (The `workflow-lint.yml` header comment inherited from the rescue claims actionlint found `queue: max` under `concurrency` and "no other structural error". The first part may be true of the author's local tree; the second is **false** as of the first CI run, which found three expression errors that are fixed in this branch.)

## 2. What changed

**The behavioural fix is four lines.** Everything else is supporting tooling and a gate:

- `.github/workflows/workflow-lint.yml` — new CI gate. Runs `actionlint -shellcheck=` (structural errors only; shellcheck's 1,131 style notes are deliberately out of scope, so the gate starts green rather than being disabled in a week), plus `gha_stagger_minute_zero.py --verify` as a hard failure and `gha_queue_scheduled_runs.py --verify` as advisory (`continue-on-error: true`).
- `.github/actionlint.yaml` — actionlint configuration.
- Fifteen `tools/gha_*.py` scripts and `tests/test_gha_error_sweep_classify.py` (see §4 for which are wired).
- Generated artefacts carried over with the tooling: `census.tsv` (412 lines), `reports/cadence.json` (10,162 lines), `reports/cadence.md`.

Total: 25 files, 18,889 insertions, 4 deletions.

## 3. Duplication review against `origin/main`

Requested review: do the two large rescued tools duplicate what main already has? They do, and in two different ways.

### A. `tools/gha_workflow_audit.py` (1,226 lines) duplicates `scripts/gha_workflow_audit.py` (839 lines)

This is the same tool, forked. Both parse every workflow YAML, derive the cron interval, fetch recent runs and jobs, scan run logs for failure evidence, classify staleness/failure, and render a markdown report. Neither is a subset of the other:

- `scripts/` version — `requests` + `GITHUB_TOKEN`. **This is the live one:** `.github/workflows/gha-workflow-audit.yml:50` runs `python scripts/gha_workflow_audit.py`. It is also the documented source of truth in `scripts/gha_cadence_registry.py:24` ("consolidated from `scripts/gha_workflow_audit.py`") and `scripts/gha_cron.py:4`.
- `tools/` version — shells out to `gh`, adds SQLite persistence (`connect_db`, `upsert_workflows`, `recompute_workflow_stats`, `sync_latest_runs`, `write_digest`) and a digest writer.

**Nothing invokes the `tools/` copy.** On the rescue branch `gha-workflow-audit.yml` still calls the `scripts/` path — the fork was never switched over. Shipping it as-is adds a second, unrun implementation of the same audit, which is how two answers to one question start disagreeing.

**Recommendation:** do not treat `tools/gha_workflow_audit.py` as a deliverable. Either drop it, or land the SQLite ledger deliberately as its own change that repoints `gha-workflow-audit.yml` and updates the two `scripts/` doc references. Do not have both.

### B. `tools/gha_qa.py` (2,241 lines) + `tools/gha_qa_symbols.py` (1,009 lines) — new file, duplicative purpose

This one is **not** copied code: 39 top-level definitions, of which exactly one (`fetch_run_jobs`) is shared with any main tool. The names are all different. The overlap is at the level of the question each subcommand answers:

| `gha_qa.py` subcommand | Existing tool on main doing that job |
|---|---|
| `triage` | `tools/gha_triage.py` — per-workflow failure rate, duration, minutes burned, last failing step, and it makes the same `gh`-CLI-not-env-token choice |
| `logs` | `tools/gha_log_sweep.py` (+ `gha_latest_run_log_audit.py`, `gha_coe_fatal_scan.py`) — "a success run proves the job did not fail, not that the job did the work" |
| `inventory` | `tools/gha_quality_framework.py` layer A (+ `gha_phase1_inventory.py`) — parse every workflow, record triggers, cron, permissions, timeouts, secrets, pins |
| `report` | `tools/gha_state_report.py` — runs, streaks, steps, log findings |
| — | `tools/gha_health_audit.py` (R1-R12) already owns "what is broken now" |

**One genuinely new axis:** `gha_qa.py` operates over a *multi-repo estate* (`DEFAULT_REPOS`). Every existing tool is single-repo. That capability is not currently available on main.

**And it is unwired:** no workflow on the branch calls `gha_qa.py`. `workflow-lint.yml` calls only `gha_stagger_minute_zero.py` and `gha_queue_scheduled_runs.py`. So `gha_qa.py` arrives as 3,250 lines of code that nothing runs and nothing tests — see `tests/test_gha_error_sweep_classify.py` for the only new test in this branch, and note it covers `gha_error_sweep`, not `gha_qa`.

**Recommendation:** land it only with (a) an owner and a workflow that runs it, and (b) an explicit decision that it supersedes `gha_triage.py` / `gha_log_sweep.py`, which is a consolidation, not an addition. Otherwise it becomes a third answer to a question already answered twice.

### C. What is actually wired and load-bearing

- `tools/gha_stagger_minute_zero.py` — hard gate in `workflow-lint.yml`.
- `tools/gha_queue_scheduled_runs.py` — advisory gate in `workflow-lint.yml`.
- The four workflow edits in §1.

The remaining `gha_*` scripts in this branch (`annotation_lint`, `api_cache`, `cadence_static`, `daily_log_review`, `error_sweep`, `expected_cadence_audit`, `fix_schedule_conditions`, `log_scan`, `schedule_guard`, `step_audit`) are referenced by neither CI nor each other's entry points, and should be read as a toolbox carried along with the rescue rather than as reviewed deliverables.

## 4. How this was verified

- **Syntax:** `py_compile` clean on all 16 rescued Python files (`gha_qa`, `gha_qa_symbols`, `gha_workflow_audit`, and the 13 smaller scripts plus the one test).
- **The fix is exactly what it claims:** `git diff origin/main...HEAD` over the four workflows shows four single-line changes and nothing else — no accidental reformatting, no other hunks in those files.
- **The earlier overwrite hazard stays fixed:** four `tools/gha_*` files that already exist on main (`gha_analysis_ledger`, `gha_log_sweep`, `gha_pull_ledger`, `gha_stale_and_skipped_audit`) are confirmed identical to `origin/main` in this branch. Those were older `/tmp` copies that would have reverted 76 / 173 / 86 / 40 lines respectively; they were restored from `origin/main` before the rescue commit was finalised.
- **Duplication:** measured by definition-set comparison against six main tools, and by grepping every workflow on the branch for invocations of each rescued script.

## 5. CI falsified two claims; both are now fixed

The first CI run on this PR failed two checks. Both failures were real and both are fixed on the branch.

### `actionlint` — three pre-existing step-id bugs (red gate, not a lint-style complaint)

```
automated-reporting.yml:416:151   property "generate-report" is not defined in object type {report-type: ...}
signal-quality-monitor.yml:205:13 property "monitor-quality" is not defined in object type {}
signal-quality-monitor.yml:208:126 property "monitor-quality" is not defined in object type {}
```

The causes are genuine and were live on main:

- **`signal-quality-monitor.yml`** — the step that writes `has_alerts`, `alert_count`, `win_rate`, `expiration_rate` to `$GITHUB_OUTPUT` had **no `id:` at all**, while three downstream steps referenced `steps.monitor-quality.outputs.*`. `monitor-quality` is the **job** id. Every one of those expressions therefore resolved to empty, so `if: steps.monitor-quality.outputs.has_alerts == 'true'` was **always false** — the "Alert on quality issues" step has never fired. Fixed by giving the writing step `id: monitor-quality`.
- **`automated-reporting.yml:423`** — `steps.generate-report.outputs.signals_count` referenced the **job** id as if it were a step; the generating step had no id. The Discord notification's signal count was always empty. Fixed by giving the step `id: generate-report`.

Both are one added line. They are in scope because the deliverable here is a gate that starts green: shipping it red would get it disabled, which is the failure mode the gate exists to prevent.

### `lint-masking` — this PR's own gate was a new silent masker

```
[masking-lint] 76 workflows with continue-on-error; 37 silent (36 baselined, 1 NEW)
  - workflow-lint.yml
```

The repo's `scripts/lint_workflow_masking.py --fail-on-new` flagged the advisory step in `workflow-lint.yml` for using `continue-on-error: true` with no `::warning` to surface the swallowed failure. Correct catch. Fixed by dropping `continue-on-error` and emitting the `::warning` explicitly (`... || { echo "::warning ..."; exit 0; }`), which keeps the step non-blocking while making the failure visible.

**Local verification of both fixes:**

```
$ actionlint -no-color -shellcheck= .github/workflows/*.yml
EXIT=0

$ python3 scripts/lint_workflow_masking.py --fail-on-new
[masking-lint] 76 workflows with continue-on-error; 36 silent (36 baselined, 0 NEW)
exit=0
```

### The minute-0 gate: hard failure was the wrong call

After the expression fixes, `actionlint` itself passed but the job still failed on the **next** step — this branch's own `gha_stagger_minute_zero.py --verify`, which was wired as a **hard** gate. It fails on 38 pre-existing crons:

```
$ python3 tools/gha_stagger_minute_zero.py --verify
  ... 38 offenders ...
EXIT=1
```

Of those 38, only **9** are high-frequency (`0 */N`, i.e. hourly or faster). The remaining 29 are daily/weekly pins like `0 14 * * 0`, where minute-0 contention — the thing that actually drops scheduled runs — is negligible.

The `workflow-lint.yml` header asserted "No workflow needs it, and the fix is one minute value." That is false for the daily/weekly majority, and staggering 38 live schedules is a scheduling change nobody asked for.

**Resolution (§8):** the gate stays a hard failure but is now scoped to where the risk is real — `--high-frequency`, i.e. crons that fire hourly or faster. The 14 such crons were staggered, the high-frequency verify is 0, and the 24 daily/weekly minute-0 pins are deliberately left alone. A new `0 * * * *` now fails the build; a `0 6 * * *` does not.

**Local verification (both gates):**

```
$ python3 tools/gha_stagger_minute_zero.py --verify   # 38 offenders, exit 1 -> now advisory, exits 0 in CI
$ python3 tools/gha_queue_scheduled_runs.py --verify  # many offenders -> advisory, exits 0 in CI
```

### `test (3.11)` / `test (3.12)` — the artifact inventory pin

```
assert 384 == 383
tests/test_reports_json_parseable.py::test_parseable_artifact_inventory_is_pinned FAILED
```

This one is caused by this PR: `reports/cadence.json` is a new committed `reports/*.json` artefact, so the inventory grew by exactly one and the pin at `PARSED_ARTIFACT_COUNT = 383` no longer matched. The test's own failure message says to re-measure and update the pin when artefacts are legitimately added, which is what was done — `383 -> 384`, with the reason recorded inline.

Checked before updating rather than after: `reports/cadence.json` parses as JSON (`json.load` succeeds; top-level keys `generated_at`, `census_path`, `audit_observed_at`, `audit_age_seconds`, `provenance`, `counts`), and the committed `reports/*.json` delta between `origin/main` and this branch is exactly `+1`. The note matters because the test exists to catch a *removal* that silently shrinks the guard; this was an addition.

```
$ python3 -m pytest tests/test_reports_json_parseable.py -q
7 passed in 0.69s
```

## 6. What is *not* verified

- **The fixes above are verified locally; CI re-run is the confirmation.** `actionlint` exits 0 and `lint-masking` reports 0 NEW on this worktree.
- **30 of the 38 minute-0 crons are untouched by design.** They still fire at minute 0. Whether they should be staggered is an open scheduling decision, not something this PR settles.
- **No rescued tool was executed end-to-end.** Everything above is static: syntax, diffs, definition sets, invocation greps.
- **`gha_qa.py` and `gha_qa_symbols.py` have no test coverage.**
- **The `queue: max` claim in the `workflow-lint.yml` header is unverified here.** I did not find those three workflows; the first CI run reported expression errors instead. Whoever authored that comment should confirm or drop it.
- **Whether `has_alerts` should also be consumed by the job** (`needs.monitor-quality.outputs`) is untouched — only the `steps.*` references were repaired.

## 7. Split: the three duplicate QA tools moved out of this PR

Following the review in §3, the three files that duplicate main were **removed from this branch** and put on `buffy/gha-tools-review-20261202` (based on `main`), so this PR now carries only wired, load-bearing changes.

| File | Lines | Where it went | Verdict |
|---|---|---|---|
| `tools/gha_workflow_audit.py` | 1,226 | holding branch | **DROP** — forks the live `scripts/gha_workflow_audit.py`, invoked by nothing |
| `tools/gha_qa.py` | 2,241 | holding branch | **CONSOLIDATE** — duplicates `gha_triage` / `gha_log_sweep` / `gha_quality_framework` / `gha_state_report` by purpose; only new axis is multi-repo |
| `tools/gha_qa_symbols.py` | 1,009 | holding branch | **CONSOLIDATE** with `gha_qa.py` |

Nothing on this branch imported or invoked any of the three (`grep` for `gha_qa`, `gha_qa_symbols` and `gha_workflow_audit` across all `.py` and `.github/workflows/` returned no consumer), so removing them changes no behaviour. The decision write-up travels with them in `updates/2026-12-02-gha-qa-tools-decision.md` on that branch.

This PR is now: the four workflow lines, `workflow-lint.yml`, `.github/actionlint.yaml`, the two expressions repaired in §5, the artifact pin in §5, and the twelve smaller `tools/gha_*.py` that the two wired gates and the cadence audit use.

## 8. The minute-0 gate is now hard, scoped to hourly-or-faster crons

Minute 0 is the slot GitHub documents as the busiest, where a scheduled run is most likely to be dropped. That risk only exists when the slot recurs **within the hour** — a `0 14 * * 0` weekly job has the rest of the hour to itself.

So the rule is scoped rather than abandoned:

- `tools/gha_stagger_minute_zero.py` gained `--high-frequency`, which restricts both the rewrite and `--verify` to crons whose hour field is `*` or `*/N`.
- The 14 such crons were staggered on this branch, to deterministic minutes derived from a hash of the workflow path (so the same workflow lands on the same minute every run, no churn):

| Workflow | Was | Now |
|---|---|---|
| `analyst-tracker.yml` | `0 * * * *` | `28 * * * *` |
| `master-automation-scheduler.yml` | `0 * * * *`, `0 */4 * * *` | `11 * * * *`, `11 */4 * * *` |
| `meme-scanner-v2.yml` | `0 * * * *`, `0 */3 * * *`, `*/10 * * * *` | `26 * * * *`, `26 */3 * * *`, `6-59/10 * * * *` |
| `meme-scanner.yml` | `0 */2 * * *`, `0 */3 * * *` | `3 */2 * * *`, `3 */3 * * *` |
| `kimi-feb172026-live.yml` | `0 */2 * * *`, `0 */4 * * *` | `32 */2 * * *`, `32 */4 * * *` |
| `crypto-winner-scan.yml` | `0 */6 * * *` | `1 */6 * * *` |
| `backtest-and-deploy.yml` | `0 */4 * * 0,6` | `54 */4 * * 0,6` |
| `torontoevent-backtest-and-deploy.yml` | `0 */4 * * 0,6` | `22 */4 * * 0,6` |
| `gainer-predictor.yml` | `30,0 * * * *` | `30,2 * * * *` |

- `workflow-lint.yml` now runs it as a **hard failure**: `--verify --high-frequency`. A new hourly cron pinned at minute 0 fails the build; a daily one does not.

**The 24 remaining minute-0 crons are deliberately untouched.** They are daily or weekly pins, and moving them would change when reports and backtests actually run, for no reduction in dropped-run risk. `--verify` without `--high-frequency` still lists them (24), which is the honest state of the repo, not a green lie.

Verification:

```
$ python3 tools/gha_stagger_minute_zero.py --verify --high-frequency
scheduled crons that can still fire at minute 0: 0
GATE EXIT=0

$ python3 tools/gha_stagger_minute_zero.py --verify        # unscoped, for the record
scheduled crons that can still fire at minute 0: 24
```

All nine rewritten workflow files and `workflow-lint.yml` parse as YAML, `actionlint` exits 0, and `lint_workflow_masking.py --fail-on-new` reports 0 NEW.
