# GHA analysis ledger, sweep guard, and a per-workflow state review — 2026-12-02

## Why

A full GitHub Actions pass is ~1,200 API calls (413 workflows × workflow list + latest
run + jobs + log) against a 5,000/hour budget. On 2026-12-02 that budget reached **0/5000
twice**, and a second agent began the same audit from zero because nothing recorded that
the data had already been pulled or where the result was written.

Separately, the user asked for the real state of every workflow — success, fail, skipped,
repeated success, warnings, errors, messages such as `symbol not found` — i.e. reviewed
end to end including all output. Three defects made the honest answer impossible to produce
from the existing tooling.

## What was broken

1. **`gh run view --log` returns 0 bytes on this host.** 155 of the swept runs were classified
   `LOG_UNAVAILABLE`, which looks like "nothing to report" but means "never read".
2. **A quota 403 was reported as `File is not a zip file`.** The API replies with JSON when
   rate-limited; the ZIP reader reported corruption, hiding the real cause. Worse, the failure
   was written to the pull ledger as `status=blocked`, which would make every later run skip a
   log that is perfectly readable after reset.
3. **A 403 was classified `NO_RUN`.** 31 healthy workflows — including `Tribunal Runtime Gate`
   with 12 consecutive successes — appeared on the "never runs" list.
4. **`--wait-for-reset` waited after the first API call**, so it died on the exact 403 it exists
   to wait out.

## What changed

| file | change |
|---|---|
| `tools/gha_analysis_ledger.py` | added `guard` (exit 4 = fresh pull exists), `has`/`query` aliases, `--run-id/--status/--conclusion`, reads the second ledger (`reports/gha_pull_ledger.jsonl`) and both field vocabularies |
| `tools/gha_stale_and_skipped_audit.py` | records calls spent + artifact after each repo sweep; refuses to re-sweep on a fresh ledger entry (`--force` overrides) |
| `tools/gha_log_sweep.py` | API log-ZIP fallback; `RATE_LIMITED` is retryable and never cached as blocked; `NOT_SCANNED` instead of `NO_RUN` on 403; `error_sample` keeps the first 3 verbatim error lines; `--wait-for-reset` now runs before the first call |
| `reports/GHA_WORKFLOW_STATE_2026-12-02.{md,json}` | 413-row per-workflow verdict table |

Two ledgers existed because `gha_log_sweep.py` writes `gha_pull_ledger.jsonl` with a different
vocabulary (`key/summary/cost`) while analysis entries use `scope/note/calls`. Rather than
fork a third, `load_all()` merges both and normalises the fields, so one query sees everything.

## How it was verified

- `python3 -m pytest tools/tests/test_gha_analysis_ledger.py` → **15 passed** (append-only,
  stale rejection, corrupt-line tolerance, artifact hashing, interop vocabulary, empty-repo
  matching, guard exit codes 0/4, `has --run-id`).
- Guard refusal observed live: `guard --kind runs --repo … --max-age-min 60` → exit 4 on a
  59-minute-old entry, and the audit tool refused to start until `--force`.
- Auto-recording observed at scale: the ledger holds **398 entries / 846 calls**, including
  **367 `run_logs` rows written by the sweep itself**.
- Log fallback: 150 of 155 previously-blind runs then read real text (183 `LOG_READ`).
- `scan_log` sample extraction unit-checked against a synthetic log (`ValueError`,
  `ModuleNotFoundError` captured).

## Current state of the review

413 workflows; 189 with real log text, 45 `PARTLY_SKIPPED`, 33 green runs containing
error-class lines, 23 on a ≥3 success streak, 2 genuinely failing (`Clear Channel Command`,
`gha-quality-framework`), 3 with no run at all. **No `symbol not found`** in the 233 logs read.
125 workflows remain unswept and 15 logs were not served by GitHub — both stated as gaps in
the report, not as passes.

## Reproduce

```bash
python3 tools/gha_log_sweep.py --jobs 3 --out /tmp/gha_log_sweep/rows.jsonl   # resumes
python3 tools/gha_analysis_ledger.py status --md
python3 tools/gha_analysis_ledger.py guard --kind runs --repo eltonaguiar/findtorontoevents_antigravity.ca
```

## Open follow-ups handed to hermes (Windows)

Merge #1323 first, then #1324/#1308/#1313/#1309/#1310/#1240; #1295/#1290/#1259 conflict and need
a rebase; issue #1146 is superseded by the state report, #1254 is a real rotation task;
`signal-recorder.yml` dead gates and `pipeline_health_monitor.py:195` remain unshipped.
