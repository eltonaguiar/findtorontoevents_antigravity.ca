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

## The two-part mechanism (part 1 is latent, part 2 is reproduced)

1. **`safe_push.sh` can compute an empty path set.** The replay branch
   derives the set with

   ```sh
   _OUR_PATHS=$(git diff --name-only "${_OURS}^" "$_OURS")
   ```

   `HEAD^` does not exist when HEAD is still the shallow boundary of a
   `fetch-depth: 1` checkout: the diff errors, `_OUR_PATHS` is empty, and
   control falls to the deletion-only branch. That branch restores paths the
   remote has and this tree lacks, but **commits this job's stale copy of every
   file main modified since the checkout.**

   **Scope, measured 2026-12-22 — this is narrower than first written.** A
   caller that makes its own commit first (all 215 current callers do) creates a
   second local commit, so `HEAD^` **does exist at depth 1** and the old
   expression works. The empty path set is reachable only for a caller that
   stages **without** committing: **0 of 215** today. So this is a
   latent-defect fix, **not** the proven cause of merge `2e2d7bb9913`.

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

`.github/scripts/safe_push.sh`: the replay baseline is the first candidate that
both **exists** and is an **ancestor of HEAD** — `GITHUB_SHA` first (the commit
the workflow checked out, pre-job at any fetch depth), `HEAD^` second.

```sh
_BASE=""
for _cand in "${GITHUB_SHA:-}" "${_OURS}^"; do
    [ -z "$_cand" ] && continue
    git cat-file -e "${_cand}^{commit}" 2>/dev/null || continue
    git merge-base --is-ancestor "$_cand" "$_OURS" 2>/dev/null || continue
    _BASE="$_cand"; break
done
_OUR_PATHS=$(git diff --name-only "${_BASE:-$(_OURS)}" "$_OURS" 2>/dev/null || echo "")
```

The ancestry check matters as much as existence: a baseline that is not an
ancestor of HEAD makes `git diff` describe unrelated trees, which is worse than
an empty set.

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
