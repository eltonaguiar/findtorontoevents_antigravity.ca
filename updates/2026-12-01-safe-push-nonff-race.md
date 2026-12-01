# safe_push.sh treated a push race as a permanent rejection

**Date:** 2026-12-01
**File:** `.github/scripts/safe_push.sh`
**Surfaced by:** VOLATILE ALT SCANNER Hyperliquid High-Vol Alts, run 2026-12-01T14:32Z

## Symptom

```
Rebasing (1/1)
Successfully rebased and updated refs/heads/main.
remote: error: GH013: Repository rule violations found for refs/heads/main.
remote: - Cannot force-push to this branch
 ! [remote rejected] HEAD -> main (push declined due to repository rule violations)
ERROR: Push permanently rejected by remote (pre-receive hook / branch protection)
```

The workflow never went green again, even though the scan itself succeeded.

## Cause

`main` now carries a repository rule that bans force-pushes. The push script pulls
with `--rebase` and then pushes; if any of ~25 other workflows lands a commit in the
seconds between those two steps, our ref is no longer a fast-forward, and GitHub
rejects it with GH013 "Cannot force-push to this branch".

That is exactly the race the 8-attempt retry loop exists for. But the permanent-rejection
check matched `GH[0-9]{3}` before the retry paths, so the script gave up on attempt 1
and exited 1.

## Fix

Classify non-fast-forward output as a retryable race *before* the GH### check:

```bash
if echo "$push_output" | grep -qiE "non-fast-forward|fetch first|Cannot force-push to this branch|! \[rejected\]|! \[remote rejected\]"; then
    ...backoff, continue
fi
```

and narrow the permanent pattern from `GH[0-9]{3}` to `GH00[0-9]|GH01[0-2]`, with a
comment recording that GH013 must not be matched there because its body is ambiguous.

## Verification

`bash -n` passes. The two classification patterns were exercised directly against real
message samples:

| sample | verdict |
|---|---|
| GH013 + "Cannot force-push to this branch" | RACE (retry) |
| `! [rejected] HEAD -> main (fetch first)` | RACE (retry) |
| `! [rejected] HEAD -> main (non-fast-forward)` | RACE (retry) |
| GH007 private email | PERMANENT (fail fast) |
| GH001 large files | PERMANENT (fail fast) |
| generic "failed to push some refs" | OTHER (normal backoff) |

Not yet observed in a live run: the race needs a concurrent push to reproduce. The next
scheduled volatile-alt-scanner run is the live check; if it goes green, the retry path
worked.
