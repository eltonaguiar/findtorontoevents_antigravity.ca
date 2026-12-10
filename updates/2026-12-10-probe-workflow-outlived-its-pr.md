# 2026-12-10 - the temporary probe workflow outlived its PR

## What happened

The `LIVE_MONITOR_KEY` outage fix (PR #2097) needed proof that the existing, unreferenced secret authenticates. That proof came
from a dispatch-only workflow, `.github/workflows/probe-live-monitor-key.yml`, which had to live on `main` because
`workflow_dispatch` cannot run a workflow that is not on the default branch.

PR #2097's body states the probe workflow is removed in that PR. **It was not.** Git history for the path shows a single commit
(`f1c63163`, 18:05Z) that *added* it and none that removed it, and the file is still on `main` at 1,720 bytes.

## Why it matters

The workflow requests three secrets:

```yaml
env:
  LIVE_MONITOR_KEY: ${{ secrets.LIVE_MONITOR_KEY }}
  SM_ADMIN_KEY: ${{ secrets.SM_ADMIN_KEY }}
  MEME_SCAN_KEY: ${{ secrets.MEME_SCAN_KEY }}
```

Two of those do not exist, which the hygiene gate H1 reports on the current tree:

```
NEW {"workflow": "probe-live-monitor-key.yml", "secret": "MEME_SCAN_KEY",
     "line": "MEME_SCAN_KEY: ${{ secrets.MEME_SCAN_KEY }}"}
```

It is a **true** finding, not a false positive: the file should not be there. Allowlisting it would hide a real gap, so the file
is deleted instead.

## What the probe proved, before deletion

Run `48612161716`:

```
live_monitor_key_empty=no  len=14     -> live_prices.php 200
sm_admin_key_empty=yes     len=0      -> live_prices.php 403
meme_scan_key_empty=yes    len=0      -> meme_scanner.php 400
```

That is the evidence #2097 rests on, so the probe did its job - it simply was not cleaned up afterwards.

## Lesson

"Removed in this PR" is a claim about a commit, not about a branch. Verify a deletion the same way a claim of addition is
verified: check the file's commit history on `main` after the merge, not the PR body.
