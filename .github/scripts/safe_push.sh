#!/bin/bash
# safe_push.sh — Push-only exponential backoff (for workflows that already add+commit)
# Usage: bash .github/scripts/safe_push.sh [remote_url]
#
# If remote_url is provided, pushes to that URL instead of origin/<branch>.
# Handles: pull --rebase before push, exponential backoff on failure
# Designed for GitHub Actions where many workflows push to main concurrently.
# For full add+commit+push, use safe_commit_push.sh instead.

set -uo pipefail

# Cancellation fix 2026-05-06: Many workflows were cancelled because
# safe_push.sh's git operations hung past the runner timeout, causing GHA to
# kill the job AFTER all work was done (commit succeeded, just push hung).
# Key fixes:
#   1. GIT_NET_TIMEOUT reduced to 90s — fail faster, let retries work
#   2. Deepen fetch capped at 90s — exit early if it stalls (don't burn clock)
#   3. Fail-fast if deepen times out — shallow repos can't rebase anyway
#   4. Reduce MAX_RETRIES to 8 — the old 15 was burning too many runner minutes

# Resolve a working python for the hub vintage guard. On some hosts `python3` is an
# app-execution alias the shell cannot spawn; probe before trusting it.
_hub_guard_python() {
    local cand
    for cand in "${PYTHON_BIN:-}" python3 python; do
        [ -n "$cand" ] || continue
        if "$cand" -c "import sys" >/dev/null 2>&1; then printf '%s' "$cand"; return 0; fi
    done
    return 1
}

MAX_RETRIES=8
# Wall-clock budget. 8 retries x 90s network timeout = up to ~12 minutes, but most
# callers cap the step at 5. A step killed by timeout-minutes discards the whole job,
# so bound ourselves below the common caps and fail with a clear message instead.
BUDGET_SEC="${SAFE_PUSH_BUDGET_SEC:-270}"
DEADLINE=$(( $(date +%s) + BUDGET_SEC ))
INITIAL_BACKOFF=3  # seconds
MAX_BACKOFF_SLEEP=60  # cap per sleep so one run does not wait many minutes idle
GIT_NET_TIMEOUT=90   # seconds — kill hanging git pull/push so we retry instead of
                     # burning the job's timeout-minutes waiting on one stuck call.
DEEPEN_TIMEOUT=90    # seconds — git fetch --deepen=N must not burn the whole run

REMOTE_URL="${1:-}"

# Which branch to integrate with and push to. This used to be hardcoded "main",
# so a run on any other branch rebased against main and then tried HEAD:main:
#   ! [remote rejected] HEAD -> main (workflows scope may be required)
# because the branch carried workflow-file edits main did not have. Push to the
# branch we are actually on; on main this is a no-op change.
TARGET_BRANCH="${SAFE_PUSH_BRANCH:-${GITHUB_REF_NAME:-main}}"

# --- Stale-checkout deletion guard ---
# 2026-11-26: a bot job with a stale index committed a broad `git add` and staged every
# file created after its checkout as a DELETION. Commit 808f812f removed 807 paths in one
# second - workflows, alpha_engine, tools, tests, research - and nothing noticed because the
# push itself succeeded.
# The signature is a large number of deletions that the job never authored. Refuse it and
# require an explicit override, so a genuine bulk cleanup can still be pushed deliberately.
MASS_DELETE_LIMIT="${SAFE_PUSH_MAX_DELETIONS:-15}"
_DELETED=$(git diff --cached --name-only --diff-filter=D 2>/dev/null | wc -l | tr -d ' ')
if [ "${_DELETED:-0}" -gt "$MASS_DELETE_LIMIT" ] && [ "${SAFE_PUSH_ALLOW_MASS_DELETE:-0}" != "1" ]; then
    echo "::error::refusing to push $_DELETED staged deletions (limit $MASS_DELETE_LIMIT)." >&2
    echo "This is the stale-index signature that deleted 807 files on 2026-11-26." >&2
    echo "If the deletions are intentional, re-run with SAFE_PUSH_ALLOW_MASS_DELETE=1." >&2
    git diff --cached --name-only --diff-filter=D | head -20 >&2
    exit 3
fi
if [ "${_DELETED:-0}" -gt 0 ]; then
    echo "  deletion guard: $_DELETED staged deletion(s), under the $MASS_DELETE_LIMIT limit"
    # Name them. Under the limit the push proceeds, so the log is the only place a
    # silent revert of someone else's file can be noticed after the fact.
    git diff --cached --name-only --diff-filter=D 2>/dev/null | sed 's/^/    D /' | head -20
fi

# --- Early exit: nothing to push ---
LOCAL_HEAD=$(git rev-parse HEAD 2>/dev/null || echo "")
REMOTE_HEAD=$(git rev-parse origin/main 2>/dev/null || echo "")
if [ -n "$LOCAL_HEAD" ] && [ "$LOCAL_HEAD" = "$REMOTE_HEAD" ]; then
    echo "Nothing to push — local HEAD matches origin/$TARGET_BRANCH"
    exit 0
fi

# --- Auth token injection ---
# Auto-inject PAT into origin URL if available (fixes 403 for workflows without explicit token)
_TOKEN="${TOKEN_FOR_PUSH:-${GH_PAT:-}}"
if [ -z "$REMOTE_URL" ] && [ -n "$_TOKEN" ] && [ -n "${GITHUB_REPOSITORY:-}" ]; then
    git remote set-url origin "https://x-access-token:${_TOKEN}@github.com/${GITHUB_REPOSITORY}.git" 2>/dev/null || true
    echo "  (remote URL updated with push token)"
fi

# --- Token auth validation (fail-fast if token is invalid/expired) ---
# Without this, an invalid token causes git push to hang indefinitely waiting for
# auth instead of failing fast. Validates in ~15s max (curl --max-time).
# Skipped when REMOTE_URL is provided (custom URL may use different credentials).
_AUTH_TMP=$(mktemp 2>/dev/null || echo "/tmp/auth_check_$$.json")
chmod 600 "$_AUTH_TMP" 2>/dev/null || true
if [ -z "$REMOTE_URL" ] && [ -n "$_TOKEN" ] && [ -n "${GITHUB_REPOSITORY:-}" ]; then
    # --- Free quota probe first (2026-12-09) ---
    # GET /rate_limit is documented as NOT counting against the core limit, while
    # GET /repos/{repo} costs 1. Asking /repos first meant this preflight SPENT quota to
    # decide whether quota existed: when the shared PAT was drained it answered 403
    # "API rate limit exceeded", the classifier below called it RATELIMIT, and every
    # pushing workflow emitted "::warning::Token preflight bypassed" - 46 events across
    # 24 workflows in the 2026-12-09 log survey, the single most common annotation in
    # this repo. Probing /rate_limit first costs nothing and states the real number.
    _quota_remaining=""
    _RL_TMP=$(mktemp 2>/dev/null || echo "/tmp/rl_check_$$.json")
    chmod 600 "$_RL_TMP" 2>/dev/null || true
    _rl_code=$(curl -s --max-time 10 -o "$_RL_TMP" -w "%{http_code}" \
        -H "Authorization: Bearer $_TOKEN" \
        -H "Accept: application/vnd.github+json" \
        "https://api.github.com/rate_limit" 2>/dev/null || echo "000")
    if [ "$_rl_code" = "200" ]; then
        _quota_remaining=$(python3 -c "
import json, sys
try:
    with open(sys.argv[1], encoding='utf-8', errors='replace') as fh:
        d = json.load(fh)
    core = (d.get('resources') or {}).get('core') or {}
    r = core.get('remaining')
    print('' if r is None else int(r))
except Exception:
    print('')
" "$_RL_TMP" 2>/dev/null || echo "")
    fi
    rm -f "$_RL_TMP" 2>/dev/null || true

    if [ "$_quota_remaining" = "0" ]; then
        # The token is not in question here - the repo check would have answered 403 for
        # quota, not for auth. Skip it, say so at notice level, and let git push run:
        # the git protocol does not draw on REST quota, so the push still works.
        echo "::notice::Token preflight skipped: core REST quota exhausted (0 remaining). Proceeding with git push; git does not draw on REST quota."
        _auth_check="SKIP"
    else
    _auth_check=$(curl -s --max-time 15 -o "$_AUTH_TMP" -w "%{http_code}" \
        -H "Authorization: Bearer $_TOKEN" \
        -H "Accept: application/vnd.github+json" \
        "https://api.github.com/repos/${GITHUB_REPOSITORY}" 2>/dev/null || echo "000")
    fi
    if [ "$_auth_check" = "SKIP" ]; then
        : # quota-exhausted skip: nothing to validate, push proceeds below
    elif [ "$_auth_check" != "200" ]; then
        _auth_status=$(_AUTH_CODE="$_auth_check" python3 -c "
import json, sys, os
code = os.environ.get('_AUTH_CODE', '?')
msg = ''
try:
    with open(sys.argv[1], 'r', encoding='utf-8', errors='replace') as fh:
        d = json.load(fh)
    msg = str(d.get('message') or d.get('error') or '')
except Exception:
    pass
low = msg.lower()
if code in ('429', '000') or 'rate limit' in low or 'secondary rate' in low:
    print(f'RATELIMIT:HTTP {code}: {msg}')
else:
    print(f'FAIL:Token validation failed (HTTP {code}): {msg or \"unknown error\"}')
" "$_AUTH_TMP" 2>/dev/null || echo "FAIL:Token validation failed (HTTP $_auth_check)")
        if [[ "$_auth_status" == RATELIMIT:* ]]; then
            echo "::warning::Token preflight bypassed (${_auth_status#RATELIMIT:}) — proceeding with git push."
        else
            echo "ERROR: ${_auth_status#FAIL:}"
            echo "  → Check that GH_PAT secret is set and the token has 'repo' scope (full push access)."
        echo "  → A 403 on an otherwise valid token usually means the workflow needs 'permissions: contents: write'."
            echo "  → If using github.token directly, verify the workflow has 'permissions: contents: write'."
            echo "  → A 401/403 means the token is invalid or expired. A 404 means the repo path is wrong."
            rm -f "$_AUTH_TMP" 2>/dev/null || true
            exit 1
        fi
    else
        echo "  (token auth validated OK)"
    fi
fi
rm -f "$_AUTH_TMP" 2>/dev/null || true

# Avoid submodule recursion (broken .gitmodules entries break pull in post-checkout too)
git config pull.recurseSubmodules false 2>/dev/null || true
git config fetch.recurseSubmodules false 2>/dev/null || true

# Helper: sanitize output to prevent token leakage in logs
_sanitize() {
    if [ -n "$_TOKEN" ]; then
        sed "s/${_TOKEN}/***TOKEN***/g"
    else
        cat
    fi
}

# --- Capped execution that cannot be held open by an orphan child ----------
# `timeout 90 git pull ... 2>&1 | sed` does NOT bound the step: when timeout
# kills git, its spawned `git-remote-https` keeps the pipe's write end open and
# the shell waits for EOF on it. Observed 2026-12-08: signal-recorder run
# 48144022597 sat 27.9 min after its commit until the job timeout cancelled the
# whole run; money-ready 48006222230 was killed 158 s into the merge fallback;
# mutation-lab 48132240019 hung 195 s in the same place. A job killed by
# timeout-minutes is reported `cancelled` and its already-committed data is
# never pushed. Redirect to a file instead of a pipe: the shell then waits only
# for `timeout`, which exits as soon as the git it started is dead.
_run_capped() {
    local _secs=$1; shift
    local _out
    _out=$(mktemp 2>/dev/null || echo "/tmp/run_capped_$$.log")
    timeout -k 10 "$_secs" "$@" >"$_out" 2>&1
    local _rc=$?
    _sanitize < "$_out" || true
    rm -f "$_out" 2>/dev/null || true
    return $_rc
}

# Shallow checkouts make pull --rebase flaky on high-churn main; deepen once.
# FIX 2026-05-06: Use DEEPEN_TIMEOUT and fail fast — don't burn runner clock.
# A timed-out deepen leaves the repo SHALLOW, so `pull --rebase` is the operation this
# script's own message calls impossible; attempting it anyway spends another full
# GIT_NET_TIMEOUT out of the budget. Measured 2026-12-12 (runs 48926651800, 48927246466):
# deepen 90s + rebase 90s + merge 90s exhausted the 270s budget, the attempt-2 budget
# check fired 3s after the rejected push, and MAX_RETRIES=8 never reached a second
# attempt — two data jobs lost their commit. Skip the rebase when deepen failed.
_DEEPEN_FAILED=false
_SHALLOW_FILE="$(git rev-parse --git-dir 2>/dev/null)/shallow"
if [ -f "$_SHALLOW_FILE" ]; then
    echo "  (shallow repo — deepening history for pull/rebase)"
    if ! _run_capped "${DEEPEN_TIMEOUT}" git fetch --no-recurse-submodules --filter=blob:none --deepen=150 origin "$TARGET_BRANCH"; then
        echo "  FATAL: deepen fetch timed out after ${DEEPEN_TIMEOUT}s — shallow repo cannot rebase"
        echo "  Falling back to merge strategy (preserves commit, no rebase needed)"
        _DEEPEN_FAILED=true
        git config pull.rebase false 2>/dev/null || true
    fi
fi

backoff=$INITIAL_BACKOFF
for attempt in $(seq 1 $MAX_RETRIES); do
    if [ "$(date +%s)" -ge "$DEADLINE" ]; then
        echo "ERROR: push budget of ${BUDGET_SEC}s exhausted after $((attempt-1)) attempt(s);"
        echo "       stopping before the step cap kills the job (set SAFE_PUSH_BUDGET_SEC to raise it)"
        exit 1
    fi
    echo "=== Push attempt $attempt/$MAX_RETRIES (budget ${BUDGET_SEC}s) ==="

    # Remember our commit before pull so we can detect if rebase dropped it
    PRE_PULL_HEAD=$(git rev-parse HEAD 2>/dev/null)

    # BUG FIX 2026-04-05: stash unstaged/untracked before rebase, pop after.
    # Without this, rebase fails with "cannot pull with rebase: You have unstaged
    # changes" when generators leave working-tree modifications. Observed in
    # enhanced-ml-crypto.yml run 24001259151 (all 7 push attempts failed).
    STASHED=false
    if ! git diff --quiet HEAD 2>/dev/null || [ -n "$(git ls-files --others --exclude-standard 2>/dev/null)" ]; then
        if git stash push --include-untracked --quiet -m "safe_push-pre-rebase-$$" 2>/dev/null; then
            STASHED=true
        fi
    fi

    # Pull latest before push — rebase keeps history linear.
    # Bounded by GIT_NET_TIMEOUT so a hung network call cannot burn the whole
    # workflow timeout-minutes (root cause of chronic "cancelled" runs).
    pull_ok=true
    # -X theirs: during rebase, "theirs" = the commits being replayed (our local
    # commit with generated data). Auto-resolves conflicts in our favor instead of
    # stopping the rebase. This is the key fix for the race condition — when
    # multiple workflows push to main concurrently, rebase conflicts on data files
    # are now auto-resolved instead of requiring manual resolution that often fails.
    # Skip a rebase already known to be impossible (shallow repo, deepen timed out) so the
    # budget survives for the merge/replay path and the push itself.
    if [ "$_DEEPEN_FAILED" = true ]; then
        echo "Skipping rebase: deepen timed out and the repo is still shallow — going straight to the merge strategy"
        false
    else
        _run_capped "${GIT_NET_TIMEOUT}" git pull --rebase --autostash --no-recurse-submodules -X theirs origin "$TARGET_BRANCH"
    fi || {
        pull_ok=false
        echo "Rebase failed or timed out, aborting rebase and trying merge strategy..."
        git rebase --abort 2>/dev/null || true
        # Merge fallback: -X ours prefers our local branch (our generated data).
        # In merge semantics (unlike rebase), "ours" = local HEAD = our commit.
        if ! _run_capped "${GIT_NET_TIMEOUT}" git pull --no-rebase --allow-unrelated-histories --no-recurse-submodules -X ours origin "$TARGET_BRANCH"; then
            echo "WARNING: Merge pull also failed on attempt $attempt"
            # Last resort. A shallow/partial clone can have NO common ancestor with
            # origin/main, and then rebase, merge AND --allow-unrelated-histories all
            # have nothing to work from - the push is simply rejected (fetch first)
            # and the workflow's commit silently never lands (4 workflows were doing
            # this: ab_analysis, actions-failure-guardian, dna-mutation-cycle,
            # alpha-gainer-capture).
            #
            # A depth-1 fetch of the tip always works. Replay our tree on top of it:
            # our generated files win, which is the same intent as -X ours.
            _MSG=$(git log -1 --format=%s 2>/dev/null || echo "update")
            if _run_capped "${GIT_NET_TIMEOUT}" git fetch --depth=1 --no-tags origin "$TARGET_BRANCH"; then
                if ! git merge-base --is-ancestor FETCH_HEAD HEAD 2>/dev/null; then
                    echo "no merge base with origin/main - replaying our commit on top of the remote tip"
                    # 2026-12-06: this used to be `git reset --soft FETCH_HEAD`,
                    # which keeps the INDEX — and the index is this job's stale
                    # checkout tree. Committing that records every file main
                    # changed since the checkout as a revert of main's version,
                    # not just deletions. Confirmed: bot commit fd2ad6a5d086
                    # ("QuanEngine ... [skip ci]") silently reverted #1532's six
                    # scoped workflow commits, the guard rule, AGENTS.md rows and
                    # the dashboard panel — 535 lines of hand-written code — while
                    # its own data files looked like a normal refresh. The
                    # deletion guard below only repaired DELETIONS, never
                    # modified-file reverts.
                    #
                    # Correct replay: apply ONLY the paths this job's own commit
                    # touched, on top of a clean tree at the remote tip.
                    _OURS=$(git rev-parse HEAD 2>/dev/null || echo "")
                    # 2026-12-22: pick a baseline that EXISTS and is an
                    # ANCESTOR of HEAD. "${_OURS}^" is neither when HEAD is
                    # still the shallow boundary: on a depth-1 checkout HEAD has
                    # no local parent, `git diff "${_OURS}^" "$_OURS"` errors,
                    # the path set comes back EMPTY, and control falls to the
                    # deletion-only branch below - which restores deleted paths
                    # but commits this job's stale copy of every file main
                    # changed since checkout.
                    #
                    # SCOPE, measured 2026-12-22: a caller that makes its own
                    # commit first (all 215 current callers do) has a second
                    # local commit, so HEAD^ DOES exist at depth 1 and the old
                    # expression worked. The empty path set is reachable only
                    # for a caller that stages WITHOUT committing - 0 of 215
                    # today. This is a latent-defect fix, NOT the proven cause
                    # of merge 2e2d7bb9913.
                    #
                    # Both candidates are checked for existence AND ancestry: a
                    # baseline that is not an ancestor of HEAD makes the diff
                    # describe unrelated trees, which is worse than empty.
                    _BASE=""
                    for _cand in "${GITHUB_SHA:-}" "${_OURS}^"; do
                        [ -z "$_cand" ] && continue
                        git cat-file -e "${_cand}^{commit}" 2>/dev/null || continue
                        git merge-base --is-ancestor "$_cand" "$_OURS" 2>/dev/null || continue
                        _BASE="$_cand"
                        break
                    done
                    _OUR_PATHS=$(git diff --name-only "${_BASE:-$(_OURS)}" "$_OURS" 2>/dev/null || echo "")
                    if [ -n "$_OURS" ] && [ -n "$_OUR_PATHS" ] && \
                       git reset --hard FETCH_HEAD >/dev/null 2>&1; then
                        _replayed=0
                        while IFS= read -r _p; do
                            [ -z "$_p" ] && continue
                            if git checkout "$_OURS" -- "$_p" 2>/dev/null; then
                                _replayed=$((_replayed + 1))
                            else
                                # The path only exists in our (stale) commit and
                                # the tip does not have it: drop it, don't commit
                                # a file main never had.
                                git rm -q --ignore-unmatch -- "$_p" >/dev/null 2>&1 || true
                            fi
                        done <<< "$_OUR_PATHS"
                        echo "  replayed $_replayed path(s) this job wrote onto the remote tip"
                        git commit --allow-empty -q -m "$_MSG" 2>/dev/null && echo "replayed commit on origin/main tip"
                        pull_ok=true
                    elif git reset --soft FETCH_HEAD 2>/dev/null; then
                        # `reset --soft` keeps the INDEX, and the index here is this
                        # job's STALE checkout tree. Committing it as-is records every
                        # path main gained since the checkout as a DELETION -- a data
                        # cron then reverts work merged minutes earlier. Confirmed
                        # 2026-12-05: polymarket-signals (026bbdd) deleted
                        # reports/gha_workflow_census.json + the doc that created it,
                        # and reverted the workflow guard that had just been merged;
                        # "Scanner data update" (2663a0b) deleted two updates/ docs.
                        # A data job never intends to delete, so put back any path the
                        # remote has and our stale tree lacks, before committing.
                        _restored=0
                        _leftover=""
                        while IFS= read -r _p; do
                            [ -z "$_p" ] && continue
                            if git checkout FETCH_HEAD -- "$_p" 2>/dev/null; then
                                _restored=$((_restored + 1))
                            else
                                _leftover="$_leftover $_p"
                            fi
                        done < <(git diff --cached --name-only --diff-filter=D 2>/dev/null)
                        if [ "$_restored" -gt 0 ]; then
                            echo "  restored $_restored path(s) the remote has and this stale checkout lacks"
                        fi
                        if [ -n "$_leftover" ]; then
                            echo "::warning::could not restore deleted path(s):$_leftover"
                        fi
                        git commit --allow-empty -q -m "$_MSG" 2>/dev/null && echo "replayed commit on origin/main tip"
                        pull_ok=true
                    fi
                fi
            fi
        fi
    }

    # Restore stashed working-tree changes (best-effort — if pop conflicts, drop
    # since this script only ships the committed HEAD, not working-tree state).
    # NOTE: a failed `git stash pop` leaves merge-conflict markers in the
    # working tree even after `git stash drop` (drop only removes the stash
    # entry). On the next iteration `git pull --rebase` then aborts with
    # "needs merge / unmerged files" and every subsequent retry fails the same
    # way. Reset the index+worktree to HEAD when pop fails so retries can
    # proceed cleanly.
    if [ "$STASHED" = true ]; then
        if ! git stash pop --quiet 2>/dev/null; then
            git stash drop --quiet 2>/dev/null || true
            git reset --hard HEAD --quiet 2>/dev/null || true
            git clean -fd --quiet 2>/dev/null || true
        fi
    fi

    # After git pull --rebase, replayed commits get new SHAs, so PRE_PULL_HEAD is usually NOT an
    # ancestor of HEAD even though nothing was lost. The old merge-base check falsely triggered
    # reset --hard and an infinite retry loop. Only exit early if we truly have nothing to push.
    POST_PULL_HEAD=$(git rev-parse HEAD 2>/dev/null)
    if [ "$pull_ok" = true ] && [ "$PRE_PULL_HEAD" != "$POST_PULL_HEAD" ]; then
        CURRENT_REMOTE_HEAD=$(git rev-parse origin/main 2>/dev/null || echo "")
        if [ -n "$CURRENT_REMOTE_HEAD" ] && [ "$POST_PULL_HEAD" = "$CURRENT_REMOTE_HEAD" ]; then
            echo "Commit already present on remote — push successful"
            exit 0
        fi
        AHEAD=$(git rev-list --count origin/main..HEAD 2>/dev/null || echo 0)
        if ! git merge-base --is-ancestor "$PRE_PULL_HEAD" HEAD 2>/dev/null; then
            if [ "${AHEAD:-0}" -eq 0 ]; then
                echo "Rebase left no commits ahead of origin — changes likely upstream already"
                exit 0
            fi
        fi
    fi

    # Check again if there's anything to push after pull
    LOCAL_HEAD=$(git rev-parse HEAD 2>/dev/null || echo "")
    REMOTE_HEAD=$(git rev-parse origin/main 2>/dev/null || echo "")
    if [ -n "$LOCAL_HEAD" ] && [ "$LOCAL_HEAD" = "$REMOTE_HEAD" ]; then
        echo "Already up to date after pull — nothing to push"
        exit 0
    fi

    # --- Post-integration deletion guard ---
    # The mass-delete guard at the top of this script inspects the index BEFORE
    # any pull, so it cannot see deletions that the integration step itself
    # stages: a stale checkout rebased/replayed onto a newer tip records every
    # path the tip gained as a `D`. That is how genome-daily-pipeline ("Update
    # DNA picks", 2026-12-05) deleted 16 source/docs files merged minutes
    # earlier, under the 15-path threshold, and pushed green. No caller of this
    # helper deletes files on purpose, so restore anything upstream still has
    # and amend the local commit before pushing.
    _UPSTREAM_REF="origin/${TARGET_BRANCH}"
    if git rev-parse -q --verify "$_UPSTREAM_REF" >/dev/null 2>&1; then
        _post_restored=0
        while IFS= read -r _p; do
            [ -z "$_p" ] && continue
            if git checkout "$_UPSTREAM_REF" -- "$_p" 2>/dev/null; then
                _post_restored=$((_post_restored + 1))
            fi
        done < <(git diff --name-only --diff-filter=D "$_UPSTREAM_REF..HEAD" 2>/dev/null | head -50)
        if [ "$_post_restored" -gt 0 ]; then
            # --allow-empty matters: if the stale commit ONLY deleted upstream
            # files, restoring them empties the commit and a plain --amend
            # refuses, leaving the deletion in HEAD to be pushed anyway.
            git commit -q --amend --no-edit --allow-empty 2>/dev/null || true
            echo "  post-integration guard: restored $_post_restored path(s) upstream still has"
        fi
    fi

    # --- Hub vintage guard: never publish an older generated board than origin's ---
    # A job that checked out before the exploration regen can integrate its stale copy
    # over the newer hub: measured 2026-12-09, commit e61c7985 moved main's hub from
    # generated_at 16:30:58Z / 106,791 fills back to 14:16:30Z / 106,790 and dropped
    # instrument_coverage. Restore the remote family and amend, so a stale checkout
    # cannot revert the board. A legitimately regenerated hub is NEWER and untouched.
    #
    # 2026-12-26: also passes the whole-file publishers staged in this commit, so a
    # stale checkout cannot resurrect rows main already deleted (measured 2026-12-24:
    # commit 51f8bef9671c brought back 26 deleted atr_percentile_gate_scanner rows and
    # dropped 19 another producer had just added). Only a RESURRECTION is refused -
    # a push that closes or prunes rows is routine (see row_set_reversion_for_push).
    if [ -f tools/hub_vintage_guard.py ]; then
        _hg_py=$(_hub_guard_python || true)
        if [ -n "$_hg_py" ]; then
            _hg_json_args=()
            # The caller has already committed, so the index matches HEAD: the
            # files this push changes are the range from the remote tip to HEAD.
            # After the pull above HEAD sits on origin's tip, so this is exactly
            # this job's own commit(s). A shallow or unreadable range is not an
            # error - the row-set check is a last line, not a validator.
            for _f in $(git diff --name-only --diff-filter=AM "origin/${TARGET_BRANCH}" HEAD 2>/dev/null || true); do
                case "$_f" in
                    *.json) _hg_json_args+=(--json-file "$_f") ;;
                esac
            done
            if ! "$_hg_py" tools/hub_vintage_guard.py --ref "origin/${TARGET_BRANCH}" "${_hg_json_args[@]+"${_hg_json_args[@]}"}"; then
                echo "::error::hub vintage guard failed (unreadable hub or JSON publisher); refusing to publish a stale or corrupt board"
                exit 1
            fi
        else
            echo "::warning::hub vintage guard skipped: no working python interpreter on PATH"
        fi
    fi

    # --- Source reversion guard: never publish an OLDER source file than origin's ---
    # The hub vintage guard covers generated artifacts; the same stale-branch merge also
    # reverts the code that generates them. Measured 2026-12-09: commit e61c7985 put back
    # a tools/strategy_hub.py that predated the instrument-coverage split, so two
    # regenerated hubs published without unknown_row_declared/_undeclared while every
    # workflow reported success. The guard restores only paths THIS commit never touched
    # since the merge base; a path both sides edited fails the step closed (exit 3).
    if [ -f tools/source_reversion_guard.py ]; then
        _sr_py=$(_hub_guard_python || true)
        if [ -n "$_sr_py" ]; then
            _sr_rc=0
            "$_sr_py" tools/source_reversion_guard.py --ref "origin/${TARGET_BRANCH}" || _sr_rc=$?
            if [ "$_sr_rc" -eq 3 ]; then
                echo "::error::source reversion guard: a protected source path was edited on both sides; refusing to choose (rebase and resolve by hand)"
                exit 1
            elif [ "$_sr_rc" -ne 0 ]; then
                echo "::error::source reversion guard failed (unreadable ref, rc=$_sr_rc); refusing to publish a possibly reverted source file"
                exit 1
            fi
        else
            echo "::warning::source reversion guard skipped: no working python interpreter on PATH"
        fi
    fi

    # Attempt push — sanitize output to avoid leaking tokens
    push_output=""
    push_rc=0
    if [ -n "$REMOTE_URL" ]; then
        push_output=$( _run_capped "${GIT_NET_TIMEOUT}" git push "$REMOTE_URL" HEAD:"$TARGET_BRANCH" ); push_rc=$?
    else
        # HEAD:"$TARGET_BRANCH" (not bare "main") so this also works when the runner checked
        # out a feature branch via workflow_dispatch. A bare "main" refspec fails
        # with "src refspec main does not match any" when no local main ref exists
        # — that silently stranded the 2026-05-28 tournament branch run's commit
        # (data reached the DB + FTP but never main, so the page reverted to 3 models).
        push_output=$( _run_capped "${GIT_NET_TIMEOUT}" git push origin HEAD:"$TARGET_BRANCH" ); push_rc=$?
    fi

    echo "$push_output" | _sanitize

    if [ $push_rc -eq 0 ]; then
        echo "Pushed successfully on attempt $attempt"
        exit 0
    fi

    # Detect transient ref-lock race conditions (concurrent push from another
    # workflow). These MUST be retried with a fresh pull+rebase — they are
    # NOT auth failures. Previously these caused false-positive exits via the
    # auth check below on the "rejected" substring.
    if echo "$push_output" | grep -qiE "cannot lock ref|remote rejected.*(is at|non-fast-forward|fetch first)"; then
        # Longer jitter to reduce thundering herd on concurrent retries
        jitter=$((RANDOM % 8 + 5))
        wait_time=$((backoff + jitter))
        if [ "$wait_time" -gt "$MAX_BACKOFF_SLEEP" ]; then
            wait_time=$MAX_BACKOFF_SLEEP
        fi
        echo "Push failed on attempt $attempt (ref-lock race), extended backoff ${wait_time}s..."
        sleep $wait_time
        backoff=$((backoff * 2))
        continue
    fi

    # Detect fatal auth errors — no point retrying these
    # NOTE: restrict to true credential/permission errors. Do NOT match bare
    # "403" or "401" which can appear in commit messages or unrelated output.
    #
    # 2026-12-07: git's own wording for an unauthorised push is
    #   fatal: unable to access 'https://github.com/...': The requested URL
    #   returned error: 403
    # which did not match any alternative here, so a workflow with
    # `permissions: contents: read` (gha-queue-audit run 47748921478) retried all
    # 8 times over ~9 minutes before failing. Match that exact phrasing so the
    # caller fails fast and the real cause (missing contents: write) is visible.
    if echo "$push_output" | grep -qiE "HTTP 403|HTTP 401|requested URL returned error: 40[13]|unable to access .*error: 40[13]|Authentication failed|Permission denied|could not read Username|invalid credentials|bad credentials"; then
        echo "ERROR: Authentication/permission failure — aborting (no retry)"
        exit 1
    fi

    # GH013 "Cannot force-push" / "push declined due to repository rule violations"
    # is almost always a RACING TIP in this repo, not a real rule violation:
    # volatile-alt-scanner run 46668479142 (2026-12-01 14:32Z) rebased onto
    # 896847f at :45, pushed at :53, and main had moved again in those 8 seconds —
    # so the push was merely non-fast-forward and GitHub's rule engine declined
    # it as "force-push". PR #1280 taught this loop to retry plain
    # non-fast-forward rejections; this is the rule-engine spelling of the same
    # race and it still hit the permanent branch below, failing without a retry.
    #
    # Rule: if the ONLY violation listed by the remote is "Cannot force-push",
    # rebase-and-retry — the next pull --rebase replays onto the new tip and the
    # push becomes a fast-forward. If any other rule is listed (signed commits,
    # required checks, GH001 large file, ...) or no violation detail is shown,
    # fall through to the permanent-rejection handling as before.
    if echo "$push_output" | grep -qiE "GH013|push declined due to repository rule"; then
        _violations=$(echo "$push_output" | sed -n 's/^remote: - //p')
        if [ -n "$_violations" ] && ! echo "$_violations" | grep -viq "cannot force-push"; then
            jitter=$((RANDOM % 8 + 5))
            wait_time=$((backoff + jitter))
            if [ "$wait_time" -gt "$MAX_BACKOFF_SLEEP" ]; then
                wait_time=$MAX_BACKOFF_SLEEP
            fi
            echo "Push declined as force-push but the only rule is force-push — racing tip, backing off ${wait_time}s then rebasing..."
            sleep "$wait_time"
            backoff=$((backoff * 2))
            continue
        fi
    fi

    # Detect permanent server-side rejection (pre-receive hook / branch protection /
    # GitHub error codes GH001 large-file, GH006 protected branch, GH007 signed-commit
    # required, etc). Retrying produces identical rejection but burns runner clock,
    # so fail fast.
    if echo "$push_output" | grep -qiE "pre-receive hook declined|push declined due to|protected branch|GH[0-9]{3}|refusing to (allow|update)"; then
        echo "ERROR: Push permanently rejected by remote (pre-receive hook / branch protection)"
        echo "$push_output" | tail -10
        exit 1
    fi

    # Add jitter (0-3s random) to backoff to reduce thundering herd
    jitter=$((RANDOM % 4))
    wait_time=$((backoff + jitter))
    if [ "$wait_time" -gt "$MAX_BACKOFF_SLEEP" ]; then
        wait_time=$MAX_BACKOFF_SLEEP
    fi
    echo "Push failed on attempt $attempt, backing off ${wait_time}s..."
    sleep $wait_time
    backoff=$((backoff * 2))
done

echo "ERROR: All $MAX_RETRIES push attempts failed"
exit 1
