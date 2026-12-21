# buy-now-analysis: clear stale workspace bits before checkout

## What was broken

Run `50870746234` (2026-12-21T18:34:59Z) failed at the `Run Buy Now Analysis` step with exit 1:

```
.../4831b00f-....sh: line 1: signal_aggregator/data/buy_now_report.txt: No such file or directory
```

The step is `python signal_aggregator/buy_now_analysis.py > signal_aggregator/data/buy_now_report.txt`,
so the **redirect target's directory** was absent.

## Not a missing file in the repo

`signal_aggregator/data/` exists on `main` and contains `buy_now_report.txt` alongside
`consensus_output.json`, `dashboard_data.json`, `master_picks_tracker.json` and
`performance_metrics.json`. Nothing needed creating.

## Fourth instance of one mechanism today

| run | time | runner | result |
|---|---|---|---|
| 50802348801 | 12:38Z | gx10-arm64-linux-2 | success |
| 50870746234 | 18:34Z | **gx10-arm64-linux-3** | **failure** |

Different runners, same workflow, six hours apart. The tree on `-3` was left half-materialised by a
previous job, which is the same class already proved twice today:

- `db-sync-to-mirror` — `actions/checkout` aborted with "not uptodate; will not remove" (PR #2541)
- `clean-ledger-v2-rebuild` — doubled `PYTHONPATH` made a present script "not found" (PR #2543)

## What changed

The identical inline pre-checkout step: clear stale `skip-worktree` bits, restore the tracked tree,
then let `actions/checkout` run. No-op when the workspace is clean or `.git` is absent.

## Verification

- YAML parses; step order is `Clear stale skip-worktree bits → Checkout repository → Setup Python`
- The mechanism was proved in a scratch repo for PR #2541 (`error: Entry '…' not uptodate` reproduced,
  then prevented) and this adds no new logic
- CRLF preserved, zero bare LF bytes

## Risk

No-op on a clean workspace. Touches only the index flag and tracked files; never removes untracked
files, so it cannot delete a prior job's artifacts.
