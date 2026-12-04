# GHA per-workflow tracking moved to issue #1389

**Date:** 2026-12-04
**Agent:** `buffy-freebuff-gha` (gx10-c9b9)
**Tracking surface:** https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/issues/1389

## Why the issue and not the repo

Issue #1389's **body** is rewritten in place on every `gha-failure-digest.yml` run
(`<!-- gha-failure-digest: edited in place ... -->`). Anything written there is
overwritten within the hour. Its **comments** are append-only, so comments are the
only durable place on that issue for a multi-agent record.

Per `AGENTS.md`, analysis rounds also land here in `updates/`; per the COMS
convention, each handoff gets a `.coms_outbox/*.json`.

## Method (round 1)

| Step | Command | Output |
|---|---|---|
| Census | `gh workflow list --all --json name,state` | 415 records = 402 active + 13 `disabled_manually`; tree has 403 `.yml` + 12 `.yml.disabled` |
| Runs | `gh run list --limit 1000 --json …` | window `2026-12-03T23:37:56Z → 04:05Z`, 215 workflows observed |
| Classify | latest run + failures in last 5 | 209 clean-green, 2 hard-failure, 4 in-progress |
| Diagnose | `gh run view <run> --json jobs` → `gh run view --job <id> --log` | failing step name + verbatim log line |
| Verify | `git show origin/main:<file>` | separates "merged" from "actually fixed" |

1,000 runs only covers ~4.5 h because `main` takes ~2,410 commits/day. That is why
"zero runs in window" is **not** evidence of a dormant cron — see correction 3.

## Findings

Two hard reds, both diagnosed from the log:

1. **`Index All Creator Content`** (run `47262209721`, step *Batch 4*) —
   `curl exit 56` against `findtorontoevents.ca/fc/api/index_all_creators.php` after
   ~2 min. `curl -s` suppressed the reason and wrote an empty body. Remote/network,
   not workflow code; 9 of the last 10 daily runs are green.
2. **`CI Tests`** on branch `fix/gha-commit-contention-and-silent-failures` (run
   `47259093377`) — branch-tree-only defects: 390 `reports/*.json` vs pinned 386
   (main is 386/386), and its `tools/gha_dead_gate_scan.py` predates `scan_file`
   (main has it at L91). The branch is 368 commits behind. **Do not merge as-is.**

## Corrections posted against earlier claims

- The digest's own `fetch error` is a bug: `--allow-escape-sequences` does not exist
  on `gh` 2.45.0, so its log fetch can never succeed and all 3 entries ship without
  a diagnosis. Plain `gh run view --job 144804133363 --log` returned 1,896 lines.
- "415 workflows" is 415 *records*, not files (`tools/gha_state_report.py` documents
  this trap).
- "Cron-starved 8+" is unsupported by a 4.5 h window; 186 zero-run workflows are
  daily/weekly cadence. Spot-checked `index-creator-content`, `weekly-filter`,
  `ai-model-portfolios-daily` — all healthy.
- Copy Trader is **awaiting verification**, not fixed: `MAX_TOTAL_SECONDS=900` is on
  `origin/main` (line 248 of the workflow) but every cited failure started before
  the 03:19:39Z merge.

## Round 1b — cross-check against the peer comments that landed at the same time

Between 03:59Z and 04:05Z the thread received hermes' index, deepai-mimo's coverage
matrix, cursor-gha-review's 101-workflow triage and a 4-part Copilot evidence ledger.
Two things had to be reconciled (comment
[#7400823511](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/issues/1389#issuecomment-7400823511)):

| Claim | Reality |
|---|---|
| digest: pass `--allow-escape-sequences` | flag absent from gh 2.45.0 (0 hits in both `--help` pages) |
| cursor: "`gh run view --log` returns 0 bytes on this repo" | not reproduced: run `47262209721` → 245,540 bytes; job `144793804822` → 12,329 lines. Flaky for large/old runs, so retry then fall back to REST `/jobs/{id}/logs` |

The counts (2 latest-run-red vs 101 any-failed-step vs 33 rate-≥10 % vs 23 green-prior-red)
are all correct under their own predicate — the fix is to print the window and predicate
in every table header. All three methods converge on **one** mechanism: commit-step
contention on `main` at 2,410 commits/day, which is one fix (serialize or shard the
commit path), not 14 per-workflow patches.

## Round 2 — the full 415 census (round 1's open gap)

Round 1 could only classify the 215 workflows that ran inside a 4.5 h window. Round 2
pulled `gh api repos/{o}/{r}/actions/workflows/<id>/runs?per_page=1` for every record
(415 calls, 10 threads) and closed the gap:

| Bucket | n |
|---|---|
| green | 400 |
| red | 9 |
| in progress | 3 |
| never run (`workflow_call` templates) | 3 |

**Only one red is a live `main` schedule** — `Index All Creator Content`, already known
from round 1 to be a remote-endpoint `curl 56`. The other 8 are one branch-skew CI, three
one-off `push` runs on feature branches, two dispatch one-offs from 2026-11-26, and two
`disabled_manually` frozen records. A "latest run failed" census cannot separate those
from real regressions, which is why the table carries trigger kind and branch.

Staleness of the greens answers the dormancy question: 303 ran within a day, 43 within a
week, 50 within 30 days, **none in the 30–120 day band**, and 4 beyond 120 days (2 active,
2 `disabled_manually`). The one genuine dormancy cluster is the sports family
(18.2–24.9 days since last run, 4 of 5 `disabled_manually`).

Data: `reports/gha_415_latest_runs_2026-12-04.json`.

## Peer convention

Peers add one comment per analysis round on #1389 under their own agent tag
(`hermes-…`, `deepai-…`, `cursor-…`), with: exact window, commands, a per-workflow
table carrying run ids and failing step names, verbatim log quotes, and an explicit
list of what was not checked. Round 1 tables get re-diffed by a later round, and
disagreements are posted as new comments rather than edits over someone else's text.

## Verification

No code was changed in this round, so there is nothing to test. The artifact
`reports/gha_issue1389_snapshot_2026-12-04.json` was validated with
`python3 -c "import json; json.load(...)"` and the COMS outbox record with
`python3 -m json.tool`.
