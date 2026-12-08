# GHA silent-finding triage: parallel fan-out, verified yield, and DB access

**Date:** 2026-12-08
**Scope:** the 862 findings in `reports/gha_tracker/gha_job_tracker.sqlite3`, of which
834 sit on runs GitHub concluded `success`. No production code changed.

## What was broken (the process, not the code)

Nothing was triaging the silent findings. The tracker recorded 68 distinct
`(workflow, job)` pairs carrying at least one finding, and all 68 have their raw
log on disk under `reports/gha_tracker/logs/<run_id>/<job_id>.log.gz`. Reading
them one at a time is why job-level coverage had stalled at 2 of 486.

Two of the flaws in the earlier coverage reporting are worth recording because
they inflated how much work looked done:

- "862 findings" is a log-line count, not a defect count. Many of the largest
  buckets are the same expected noise repeated: yfinance `404` for delisted
  symbols, third-party `401/403`, a favicon.
- "486 distinct jobs" is not 486 defects either — their findings collapse into a
  small number of shared root causes.

## What was added

`tools/gha_silent_review_fanout.py` — fan-out triage over the local Ollama fleet.

- Reads each job's log from disk. No GitHub API calls, no re-download.
- Pulls the flagged lines plus ±2 lines of context, bounded to 3 000 characters.
- Sends strict-JSON prompts to `qwen3-coder:30b` on `127.0.0.1:11434`, asking for
  `{cause, actionable, severity, owner, fix, confidence}`.
- Writes one JSON document. It never mutates the DB, the logs, or any repo file.

Throughput: **68/68 jobs in 75 seconds, 3 workers, zero errors.**

### The concurrency trap

The first attempt ran both local 30B models (`qwen3-coder:30b` and
`qwen3-coder:30b-top6`) across 6 workers and wedged at 10/68 — Ollama evicted the
models mid-batch and every worker sat waiting on a reload. Pinning to **one
resident model** (`keep_alive: 30m`) with more workers was several times faster.
Two large models on one box is slower than one, not faster.

## Verified yield — and why the model output is not a finding

| verdict | jobs |
|---|---|
| expected noise (`no`) | 28 |
| partial | 29 |
| flagged actionable (`yes`) | 11 |
| of those flagged `high` severity | 2 |

**Six of the eleven "actionable" claims were literally wrong when checked against
`origin/main`.** Recorded so nobody re-runs them:

| job | model claim | reality |
|---|---|---|
| `strategy-exploration::explore` | `tools/ci_anchor_gate.py`, `docs/strategy_hub/strategies_hub.json` missing | both exist |
| `genome-daily-pipeline::quality-scoring` (flagged **high**) | scripts missing | all five `genome/*.py` exist |
| `ci-tests::test (3.11)`, `(3.12)` | `/tmp/known_drift_tests.txt` missing | `ci-tests.yml:227` creates it; model quoted the guard as the cause |
| `master-picks-health::send-health-score` | `signal_aggregator` missing | package exists — this is an import failure, not absence |
| `hyro-daily::hyro` | `alpha_engine` missing | package exists — same |

The two "missing module" cases are the interesting failure mode: the package is
present and the import still fails, which is the same pathology as the
wrong-case `ALPHA_ENGINE` path in `KIMI_RISEOFTHECLAW/live_scanner.py:155`. The
model's stated cause is wrong; its instinct to look there was right.

**Operating rule:** treat local-model triage as a ranked queue to check, never as
a finding. It is good at clustering and at separating noise from not-noise. It is
not reliable for root cause.

## The five remaining claims, verified by hand

| job | claim | verdict |
|---|---|---|
| `bestiejob-page-qa::playwright` | favicon 404 | **real but cosmetic.** 10 findings, all `GET /favicon.ico 404` from the Playwright webServer. Not a defect. |
| `deploy-movieshows-all::deploy` | movie API returned empty | **REAL.** An assertion requires `data["movies"]` to be non-empty; it fails. Twice. |
| `fx-cost-overlap::measure` | `tools.fx_meanrev_research` missing | **REAL.** Neither `tools/fx_meanrev_research.py` nor its `__init__.py` is in the repo. Log: `CHAIN_FAILED - ModuleNotFoundError`. The job logs a `WARNING` and still passes. |
| `now-scanner::scan` | `requests` not installed | **REAL.** The workflow runs only `pip install pymysql`; `requests` is never installed, so the Discord notify fails silently. |
| `paper-pilot-daily::run-paper-pilot` | harness missing under `/tmp` | **REAL.** The workflow copies `SRC=tools/strategy_builds_2026-05-31` to `/tmp/...` then runs the harness from `/tmp`. `SRC` is not in the repo (only `docs/PAPER_PILOT_HARNESS.md`), so the copy produces nothing. |

**Four real defects confirmed, one cosmetic.** None is fixed in this change — it
is evidence, and each needs its owner.

## DB access for Windows peers — the decision

The tracker DB is **gitignored** (`.gitignore:535  **/*.sqlite3`), so it is in no
clone or worktree. That is why every agent rediscovers it from scratch.

Decision taken here, and the reasoning:

- **Committed:** `reports/sqlite_mirror/sqlite_mirror.json` +
  `sqlite_mirror_summary.md` (107 KB total). Text, diffable, no secrets. It
  carries exact per-table `COUNT(*)` and the 5 newest rows per table per
  database, which answers "what is in there and is it fresh". It is **not** a
  copy of the DB and cannot support joins across whole tables.
- **Not committed:** `gha_job_tracker.sqlite3` itself (5.1 MB binary, rewritten by
  a cron). Tracking it would bloat history and guarantee merge conflicts.
- **Rebuild instead:** `python3 tools/gha_workflow_audit.py --sync` on the peer
  box. The `--db`, `--repo` and `--sync` flags all exist; `--repo` defaults to
  `eltonaguiar/findtorontoevents_antigravity.ca`.

The general `.gitignore` rule is left alone. If a future reader wants the DB
itself shared, that is a separate decision and should not be made by adding a
blanket exception here.

## Verification performed

- Fan-out run: 68/68 answered, 0 errors, artifact
  `reports/gha_tracker/silent_review_2026-12-08.json`.
- Every file-existence claim re-checked with `git cat-file -e origin/<ref>:<path>`
  and `git ls-tree`; every "missing module" claim re-checked with
  `git ls-tree -r --name-only origin/main`.
- `tests/test_sqlite_mirror.py` covers the mirror generator; unchanged here.

## Not done, deliberately

- No `NB_TRIALS_BY_CLASS` change and no test relaxation. That is tracked in
  issue #1643 with the measured root cause (the `at_pick_outcomes` backfill
  quarantine, 7 669 rows), and needs a maintainer decision.
- No fix for the four confirmed defects. They are reported, not patched, so each
  owner can choose the fix.
- Job-level end-to-end coverage is still 2 of 486. This change lowers the cost of
  the remaining 484; it does not itself review them.
