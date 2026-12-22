# riseoftheclaw: name the incomplete checkout instead of failing three times sideways

## What was broken

Run `50924421244` (2026-12-21T23:23Z, `gx10-arm64-linux`) failed in three steps with three
unrelated-looking errors:

| step | error | reality |
|---|---|---|
| Run Live Trading Pipeline | `python: can't open file '.../KIMI_RISEOFTHECLAW/live_scanner.py'` | file is **449,228 B** at HEAD |
| Deploy via FTP | `ModuleNotFoundError: No module named 'tools.ftp_deploy_guard'` | file is **6,824 B** at HEAD |
| Verify deployment | `deploy_stamp.json run_id='50907687803' != GITHUB_RUN_ID='50924421244'` | the FTP step aborted at import, so no new stamp was written and verify read the previous one |

One cause, three symptoms: `actions/checkout` reported success, and the tree was short files
that exist on `main`.

## What this run rules out

This workflow checks out with `fetch-depth: 1` only — **no** `sparse-checkout:` and **no**
`filter: blob:none`. So neither of the two mechanisms proposed in the corpus explains it:

- stale `core.sparseCheckout` / `skip-worktree` bits — not configured here, and the SSH peer
  measured both absent on the real runners;
- blobless partial clone — not configured here.

What is established, and all I will claim: **on a reused self-hosted gx10 workspace,
`actions/checkout` can exit 0 while the working tree is incomplete.**

## A false signal I chased first

The path in the log looks doubled:

```
/home/eaguiar2015/runner-b/_work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/KIMI...
```

That is normal Actions layout (`_work/<repo>/<repo>`). Confirmed by reading a **successful**
run of the same workflow, which has the identical path. Reasoning from the red run alone would
have produced a "doubled PYTHONPATH" diagnosis, and it would have been wrong.

## What changed

An `Assert required files are present` step immediately after checkout, before anything uses
the tree. It names each missing file and exits 1, then prints the diagnostics that distinguish
the candidate causes:

```
index entries: 3; skip-worktree bits: 0; core.sparseCheckout=unset
```

That line is the useful part: it makes the next occurrence diagnosable without SSH access.

## Why detection rather than repair

I tried repair twice (`#2545`, `#2546`) and both clear state that the peer measured as already
absent. Detection is the honest fix available from inside the repo: it converts a silent
missing-file failure into an immediate, named one. Actually fixing it needs the runner —
ephemeral runners, or a `_work` wipe between jobs, plus `git fsck --connectivity-only`.

## Verification

Guard run against a real git repo, both states:

| case | output | exit |
|---|---|---|
| complete tree | `all required files present` | 0 |
| one required file deleted | `::error title=incomplete checkout::KIMI_RISEOFTHECLAW/live_scanner.py is missing...` + the diagnostics line | 1 |

- YAML parses; step order is `Checkout repository` → `Fix broken submodule entry` →
  `Assert required files are present` → `Set up Python` → ...
- CRLF preserved, zero bare LF bytes.
