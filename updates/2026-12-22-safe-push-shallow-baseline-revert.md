# safe_push.sh replay baseline must not depend on `HEAD^`

## What was broken

Merge `2e2d7bb9913` (2026-12-22T01:31:01Z, committer `github-actions[bot]`, **two
parents**) silently set back seven merged fixes. Its result equalled **parent1** for
all six workflow files it touched, and parent1 held the pre-fix content:

| file | parent1 (won) | parent2 (remote tip) |
|---|---|---|
| `spike-scanner.yml` | `transport failure` ×0 | ×2 |
| `gha_summary_lib.py` | `retries: int = 3` | `retries: int = 6` |
| `claude-gainer-ml-live.yml` | `python-version: '3.11'` | `'3.12'` |
| `ops-db-egress-probe-hosted.yml` | no `setup-python` | present |
| `torontoevent-spike-scanner.yml` | no `CHALLENGE_BUDGET` | ×6 |
| `gha-log-archive.yml` | no `MAX_TOTAL_SECONDS` | present |
| `torontoevent-deploy-riseoftheclaw.yml` | `\|\| true` in the guard | removed |

## The two-part mechanism

1. **`safe_push.sh` could not compute its own path set.** The replay branch
   derived the set with

   ```sh
   _OUR_PATHS=$(git diff --name-only "${_OURS}^" "$_OURS")
   ```

   On a `fetch-depth: 1` checkout `HEAD^` does not exist, the diff fails,
   `_OUR_PATHS` is empty, and control falls to the deletion-only branch. That
   branch restores paths the remote has and this tree lacks, but **commits this
   job's stale copy of every file main modified since the checkout.** 32 of the
   215 `safe_push.sh` callers use `fetch-depth: 1`.

2. **`safe_commit_push.sh:290` then lets that stale copy win.**

   ```sh
   git pull --no-rebase --no-recurse-submodules -X ours origin "$TARGET_BRANCH"
   ```

   `-X ours` resolves conflicting hunks in favour of the current HEAD side. When
   HEAD already carries the stale copy, the stale copy is "ours" and the pull
   keeps it — inside a normal-looking 2-parent merge.

Steps 1 and 2 are each individually reasonable; together they revert merged work
while the committing job's own data files look like a routine refresh.

## What changed

`.github/scripts/safe_push.sh`: the replay baseline is now `GITHUB_SHA` — the
commit the workflow checked out, always set and always pre-job, present at any
fetch depth — falling back to `HEAD^` only when it is unavailable or unreadable.

```sh
_BASE="${GITHUB_SHA:-}"
if [ -z "$_BASE" ] || ! git cat-file -e "${_BASE}^{commit}" 2>/dev/null; then
    _BASE="${_OURS}^"
fi
_OUR_PATHS=$(git diff --name-only "$_BASE" "$_OURS" 2>/dev/null || echo "")
```

Verified against a real run: `gh api repos/.../actions/runs/50953996082` reports
`head_sha=13a72e402`, which is exactly the commit that existed at schedule time.

## Verification

`tests/test_safe_commit_push_merge_revert.py`, 3 tests:

- `test_x_ours_pull_reverts_remote_fix_when_local_side_is_stale` — reproduces the
  defect: a stale local commit plus `-X ours` produces a 2-parent merge whose
  result lacks `retries: int = 6`.
- `test_x_ours_pull_keeps_remote_fix_when_local_side_is_clean` — control: without
  a stale local commit the fix survives, so the revert needs part 1.
- `test_safe_push_derives_replay_baseline_from_github_sha` — source guard.

Negative control: reverting the `safe_push.sh` hunk makes the source guard fail;
restoring it passes. `bash -n .github/scripts/safe_push.sh` is clean.

## Still open (not fixed here)

41 of the 59 `safe_commit_push.sh` callers still take the `-X ours` merge path.
The same script already has a mode that cannot revert anything —
`SAFE_COMMIT_INDEX_ONLY=1` builds the commit on **origin's** tree with only
`files_to_add` replaced: no merge commit, no stale base, nothing to win.
Its own comment states the semantics: "caller-owned paths win, every other path
keeps origin's content." Adopting it for the 41 producers that only add or
modify removes the mechanism instead of repairing its output. That is a
per-workflow change and is left to the owner.
