# clean-ledger-v2-rebuild: clear stale workspace bits before checkout

## What was broken

`clean-ledger-v2-rebuild.yml` failed at 2026-12-21T18:09Z with exit 2, reported from
`Rebuild at_pick_outcomes_v2`:

```
python: can't open file '/home/eaguiar2015/gx10-runner-3/_work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/tools/build_clean_ledger_v2.py'
```

The script exists on `main` (25,851 bytes), so this was not a missing file in the repo. The path
carries the repository directory **twice**, and the step's own environment shows why:

```
PYTHONPATH: /home/eaguiar2015/gx10-runner-3/_work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca
```

## Why it is the stale-workspace class, not routing

| run | time | runner | result |
|---|---|---|---|
| 50797684190 | 12:11Z | gx10-arm64-linux-3 | success |
| 50865840400 | 18:09Z | gx10-arm64-linux-3 | **failure** |

Same runner label and same runner name six hours apart, and the workflow already declares
`runs-on: ubuntu-latest` with the gx10 label applied by the variable. So the routing did not change
between them; the workspace state did. This is the third instance of one mechanism today
(after `db-sync-to-mirror` and the `recover-workspace` note's own examples).

The workflow also had **no** `recover-workspace` step, so nothing cleared the stale bits either
before or after checkout.

## What changed

The same inline pre-checkout step added for `db-sync-to-mirror` (PR #2541): it clears stale
`skip-worktree` bits and restores the tracked tree before `actions/checkout` runs, then is a no-op
when the workspace is clean or `.git` is absent.

## Verification

- YAML parses; step order is `Clear stale skip-worktree bits before checkout → Checkout repository →
  Set up Python → …`, so the clean-up precedes checkout.
- The mechanism itself was proven for PR #2541 by reproducing `error: Entry '…' not uptodate` in a
  scratch repo (skip-worktree + modified file + checkout to a commit lacking it), then showing the
  snippet prevents it and the file is removed.
- CRLF preserved, zero bare LF bytes.

## Risk

No-op on a clean workspace or a fresh runner. Touches only the index flag and tracked files; never
deletes untracked files.
