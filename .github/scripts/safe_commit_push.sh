#!/bin/bash
# safe_commit_push.sh — Robust commit + push with exponential backoff
# Usage: safe_commit_push.sh "commit message" [files_to_add...]
#
# Handles: pull conflicts, push race conditions, exponential backoff + jitter
# Designed for GitHub Actions where many workflows push to main concurrently
# (~2400 commits/day on main as of 2026-12 — see issue #1389).
#
# Env knobs (all optional):
#   MAX_TOTAL_SECONDS              wall-clock budget (default 360)
#   SAFE_COMMIT_INITIAL_JITTER_MAX desync sleep before attempt 1 (default 12)
#   SAFE_COMMIT_MAX_BACKOFF_SLEEP  cap per sleep (default 45)
#   SAFE_COMMIT_MAX_RETRIES        retry count (default 8)
#   GIT_PULL_TIMEOUT / GIT_NET_TIMEOUT  per-op network caps
<<<<<<< HEAD
=======
#   GIT_LOCAL_TIMEOUT              per-op cap for LOCAL git work (add/stash/reset/
#                                  commit), default 300s. Network caps alone did not
#                                  bound the step: on strategy-exploration run
#                                  48237612512 (2026-12-09) the commit step sat 55+
#                                  min inside the step with every network op capped,
#                                  so the unbounded part was index/commit work on the
#                                  ~50 MB hub + ~84 MB of flat-ledger exports.
>>>>>>> origin/main
#   TOKEN_FOR_PUSH / GH_PAT        push auth
#
# Workflow template for git writers (do NOT invent a global serialize group —
# that would queue ~250 writers; prefer per-workflow groups + this helper):
#   permissions:
#     contents: write
#   concurrency:
#     group: auto-commit-main-${{ github.workflow }}
#     cancel-in-progress: false
#   env:
#     MAX_TOTAL_SECONDS: "480"   # raise for heavy trees (CT uses 900)

set -euo pipefail

# Never block on a credential prompt. A missing/expired token must fail fast,
# not hang until the pull timeout (copy-trader run 46945853402 burned ~10 min
# on five 60s pull timeouts and then tried to push a stale HEAD).
export GIT_TERMINAL_PROMPT=0
export GIT_ASKPASS=/bin/true
# Don't kill slow-but-alive RPC transfers. Git's default low-speed guard
# (1000 bytes/s for 30s) aborts healthy pushes/pulls on this busy repo with
# "error: RPC failed; curl 28 Operation too slow" - seen repeatedly on
# copy-trader scan (run 47144610813): every push attempt burned ~60s on two
# curl-28 kills, and by the time the slow push finished the remote tip had
# moved again, so every attempt was rejected "! [rejected] main -> main
# (fetch first)" until the 300s commit budget ran out. 0 disables the limit.
export GIT_HTTP_LOW_SPEED_LIMIT=0
export GIT_HTTP_LOW_SPEED_TIME=999999

# `timeout -k 10` everywhere: a bare `timeout N` only sends TERM, and git can
# ignore/take many seconds to die while its children hold the pipe. On
# crypto-intraday-sim (run 47690005808) a 75s-capped merge pull ran ~190s, ate
# the 360s budget, and the step failed with the push still unintegrated — the
# cap has to be a real cap. After the grace period TERM becomes KILL.
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
# Which branch to integrate with and push to. Hardcoded "main" here was the same
# bug safe_push.sh fixed: a workflow_dispatch run started from a branch rebased
# against main and then pushed HEAD onto main, so the push was rejected and the
# whole retry budget burned. money-ready-snapshot run 48159745867 (dispatched on
# PR #1644's branch, 2026-12-08) spent the full 360 s budget failing exactly that
# way. On main - the normal case - this is a no-op change.
<<<<<<< HEAD
TARGET_BRANCH="${SAFE_PUSH_BRANCH:-${GITHUB_REF_NAME:-main}}"

=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
# The branch to integrate with and push to. An explicit override wins; otherwise only a
# workflow_dispatch run takes the branch it was started from. GITHUB_REF_NAME alone is not
# enough: on pull_request runs it is "<n>/merge", and the helper then pushes to a ref that
# does not exist on the remote.
TARGET_BRANCH="${SAFE_PUSH_BRANCH:-}"
if [ -z "$TARGET_BRANCH" ]; then
    if [ "${GITHUB_EVENT_NAME:-}" = "workflow_dispatch" ] && [ -n "${GITHUB_REF_NAME:-}" ]; then
        TARGET_BRANCH="$GITHUB_REF_NAME"
    else
        TARGET_BRANCH="main"
    fi
fi

>>>>>>> origin/main
GIT_PULL_TIMEOUT=${GIT_PULL_TIMEOUT:-75} # slightly above the old 60s; hard total cap below
MAX_RETRIES=${SAFE_COMMIT_MAX_RETRIES:-8}
START_EPOCH=$(date +%s)
# 2026-12-04 (theorylab / #1389): default 300→360 — room for jittered retries
# without overrunning common 5–10m jobs. Heavy writers already override higher
# (ETF 480, CT 900). Short jobs can still set MAX_TOTAL_SECONDS=240.
MAX_TOTAL_SECONDS=${MAX_TOTAL_SECONDS:-360}
INITIAL_BACKOFF=3  # seconds
MAX_BACKOFF_SLEEP=${SAFE_COMMIT_MAX_BACKOFF_SLEEP:-45}
INITIAL_JITTER_MAX=${SAFE_COMMIT_INITIAL_JITTER_MAX:-12}
GIT_NET_TIMEOUT=${GIT_NET_TIMEOUT:-120}  # per-op cap. The low-speed guard no longer kills
                                          # slow-but-alive transfers, and MAX_TOTAL_SECONDS
                                          # below still bounds the whole step, so a longer
                                          # per-op cap cannot overrun the job.
<<<<<<< HEAD
=======
# Local (no-network) git work is capped separately: `git add`/`git commit` on the
# ~50 MB hub plus ~84 MB of ledger exports is the other way this step can overrun
# its budget, and MAX_TOTAL_SECONDS is only checked BETWEEN attempts.
GIT_LOCAL_TIMEOUT=${GIT_LOCAL_TIMEOUT:-300}
>>>>>>> origin/main

# Seed bash RANDOM from the run id so concurrent runners do not share the
# same jitter sequence when they finish a cron minute together.
if [ -n "${GITHUB_RUN_ID:-}" ]; then
    RANDOM=$(( GITHUB_RUN_ID % 32768 ))
fi

# Cap a sleep to MAX_BACKOFF_SLEEP and account for the remaining wall budget.
_backoff_sleep() {
    local base=$1
    local jitter=$2
    local wait_time=$((base + jitter))
    if [ "$wait_time" -gt "$MAX_BACKOFF_SLEEP" ]; then
        wait_time=$MAX_BACKOFF_SLEEP
    fi
    local elapsed=$(( $(date +%s) - START_EPOCH ))
    local remaining=$(( MAX_TOTAL_SECONDS - elapsed ))
    if [ "$remaining" -le 0 ]; then
        echo "::error::Commit/push budget ${MAX_TOTAL_SECONDS}s exhausted before backoff; aborting"
        exit 1
    fi
    if [ "$wait_time" -gt "$remaining" ]; then
        wait_time=$remaining
    fi
    echo "backing off ${wait_time}s (base=${base} jitter=${jitter} budget_left=${remaining}s)..."
    sleep "$wait_time"
}

if [ $# -eq 0 ]; then
    echo "ERROR: No commit message given. Usage: safe_commit_push.sh \"message\" <file> [file...]"
    echo "       This helper commits and pushes; it is not a push-only tool."
    exit 2
fi
commit_msg="$1"
shift
files_to_add=("$@")

if [ ${#files_to_add[@]} -eq 0 ]; then
    echo "ERROR: No files specified to commit"
    exit 1
fi

git config user.name "github-actions[bot]"
git config user.email "github-actions[bot]@users.noreply.github.com"
# HTTP transport tuning for data-heavy pushes: no low-speed kill (see above),
# a larger post buffer for big pack uploads, and HTTP/1.1 to avoid GitHub
# server-side chunked stalls that surface as curl 28.
git config http.lowSpeedLimit 0 || true
git config http.lowSpeedTime 999999 || true
git config http.postBuffer 524288000 || true
git config http.version HTTP/1.1 || true

# Auto-inject PAT into origin URL if available (fixes 403 for workflows without explicit token)
_TOKEN="${TOKEN_FOR_PUSH:-${GH_PAT:-}}"
if [ -n "$_TOKEN" ] && [ -n "${GITHUB_REPOSITORY:-}" ]; then
    git remote set-url origin "https://x-access-token:${_TOKEN}@github.com/${GITHUB_REPOSITORY}.git" 2>/dev/null || true
fi

# Helper: sanitize output to prevent token leakage in logs
_sanitize() {
    if [ -n "$_TOKEN" ]; then
        sed "s/${_TOKEN}/***TOKEN***/g"
    else
        cat
    fi
}

<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
# --- Capped execution that cannot be held open by an orphan child ----------
# `timeout 75 git pull ... 2>&1 | sed` does NOT bound the step: when timeout
# kills git, its spawned `git-remote-https` keeps the pipe's write end open, so
# the shell still waits for EOF on it. Observed 2026-12-08: money-ready run
# 48006222230 was killed 158 s into the merge fallback and mutation-lab run
# 48132240019 hung 195 s in the same place - both ended `cancelled` because the
# JOB timeout fired, discarding work that had already been generated. Same shape
# in safe_push.sh. Redirect to a file instead of a pipe so the shell waits only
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

<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
# Helper: prove that a prior rejected push actually landed before exiting 0.
# Checks the remote tip first; if it moved, fetches and checks ancestry.
_remote_has_head() {
    local local_head remote_tip
    local_head=$(git rev-parse HEAD 2>/dev/null || echo "")
    [ -n "$local_head" ] || return 1
<<<<<<< HEAD
<<<<<<< HEAD
    remote_tip=$(timeout -k 10 "${GIT_NET_TIMEOUT}" git ls-remote origin "refs/heads/$TARGET_BRANCH" 2>/dev/null | awk 'NR==1{print $1}')
=======
    remote_tip=$(timeout -k 10 "${GIT_NET_TIMEOUT}" git ls-remote origin refs/heads/main 2>/dev/null | awk 'NR==1{print $1}')
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
    remote_tip=$(timeout -k 10 "${GIT_NET_TIMEOUT}" git ls-remote origin "refs/heads/$TARGET_BRANCH" 2>/dev/null | awk 'NR==1{print $1}')
>>>>>>> origin/main
    [ -n "$remote_tip" ] || return 1
    if [ "$local_head" = "$remote_tip" ]; then
        return 0
    fi
<<<<<<< HEAD
<<<<<<< HEAD
    if timeout -k 10 "${GIT_NET_TIMEOUT}" git fetch -q --no-recurse-submodules origin "$TARGET_BRANCH" 2>/dev/null; then
=======
    if timeout -k 10 "${GIT_NET_TIMEOUT}" git fetch -q --no-recurse-submodules origin main 2>/dev/null; then
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
    if timeout -k 10 "${GIT_NET_TIMEOUT}" git fetch -q --no-recurse-submodules origin "$TARGET_BRANCH" 2>/dev/null; then
>>>>>>> origin/main
        git merge-base --is-ancestor "$local_head" FETCH_HEAD 2>/dev/null && return 0
    fi
    return 1
}

# --- Index-only mode (opt-in): SAFE_COMMIT_INDEX_ONLY=1 -------------------
# For data writers on very large trees. copy-trader-intelligence commits 47
# generated files on a ~6GB tree while main takes a commit roughly every 14s.
# Rebase and merge both have to move the whole working tree, and that costs
# more than the gap between main's commits, so every attempt is already stale
# by the time it pushes:
#   run 47533161762 / 47522130183 (2026-12-05): 240s rebase timeout, ~250s
#   merge fallback, then "! [rejected] main -> main (fetch first)"; attempt 2
#   repeated the same 240s+ cycle and the 1500s budget was exhausted.
# This mode never touches the working tree. It fetches the current origin tip
# and builds a commit whose PARENT is that tip and whose TREE is origin's tree
# with only `files_to_add` replaced. A lost race therefore costs a fetch plus
# an index rewrite (seconds), so the loop can simply retry; there is no merge
# commit and no stale-base window between integrate and push.
# Semantics match the -X ours merge it replaces: caller-owned paths win, every
# other path keeps origin's content. A file deleted from disk is left at
# origin's version, so this mode is for producers that only add or modify.
if [ "${SAFE_COMMIT_INDEX_ONLY:-0}" = "1" ]; then
    _idx_file=$(mktemp "${TMPDIR:-/tmp}/safe-commit-index.XXXXXX") || {
        echo "::error::could not create a temporary index file"; exit 1;
    }
    rm -f "$_idx_file"   # git creates it on read-tree; an empty file is not an index
    _index_only_cleanup() { rm -f "$_idx_file"; }
    trap _index_only_cleanup EXIT

    _attempt=0
    _prior_rejected=false
    _backoff=$INITIAL_BACKOFF
    while [ "$_attempt" -lt "$MAX_RETRIES" ]; do
        _attempt=$((_attempt + 1))
        if [ $(( $(date +%s) - START_EPOCH )) -ge "$MAX_TOTAL_SECONDS" ]; then
            echo "::error::Commit/push budget ${MAX_TOTAL_SECONDS}s exhausted after $((_attempt-1)) attempt(s); aborting instead of overrunning the job"
            exit 1
        fi
        echo "=== Index-only push attempt $_attempt/$MAX_RETRIES (budget ${MAX_TOTAL_SECONDS}s) ==="

        # Report the fetch's rc and duration: a killed fetch (rc 124) produces no
        # git output at all, so without this the log read as a race loss when the
        # real problem was GIT_NET_TIMEOUT=120 on a network fetch that needs
        # longer (run 47546956701: attempts 1-8 each died at exactly 120s).
        _fetch_start=$(date +%s)
        _fetch_rc=0
        _fetch_out=""
        _fetch_mode="full"
        # A blobless fetch moves only commits and trees. The difference here is
        # not marginal: a blobless clone of this repo's whole 52,062-file tree
        # takes 0.54s / 1.8MB, while a FULL fetch of the same repo exceeded
        # 420s on a hosted runner (run 47555293590: rc=124 four times in a row,
        # 4 x 420s = the entire 1500s budget spent on nothing). This mode never
        # needs origin's blob contents — the tree is assembled from origin's
        # tree objects plus files already in our working tree — so ask for the
        # cheap half first and fall back to a full fetch if the server or the
        # local git refuses the filter.
        if [ "${SAFE_COMMIT_BLOBLESS_FETCH:-1}" = "1" ]; then
<<<<<<< HEAD
<<<<<<< HEAD
            _fetch_out=$( _run_capped "${GIT_NET_TIMEOUT}" git fetch --quiet --filter=blob:none --no-tags --no-recurse-submodules origin "$TARGET_BRANCH" ); _fetch_rc=$?
=======
            _fetch_out=$(timeout -k 10 "${GIT_NET_TIMEOUT}" git fetch --quiet --filter=blob:none --no-tags --no-recurse-submodules origin main 2>&1) || _fetch_rc=$?
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
            # Same `set -e` trap as the push sites below: `var=$(cmd); rc=$?` kills the
            # script when the fetch fails, so the blobless->full fallback and the retry
            # would be dead code. Fetch failures are expected on a lost race.
            _fetch_out=$( _run_capped "${GIT_NET_TIMEOUT}" git fetch --quiet --filter=blob:none --no-tags --no-recurse-submodules origin "$TARGET_BRANCH" ) && _fetch_rc=0 || _fetch_rc=$?
>>>>>>> origin/main
            if [ "$_fetch_rc" -eq 0 ]; then
                _fetch_mode="blobless"
            fi
        fi
        if [ "$_fetch_rc" -ne 0 ]; then
            _fetch_rc=0
<<<<<<< HEAD
<<<<<<< HEAD
            _fetch_out=$( _run_capped "${GIT_NET_TIMEOUT}" git fetch --quiet --no-tags --no-recurse-submodules origin "$TARGET_BRANCH" ); _fetch_rc=$?
=======
            _fetch_out=$(timeout -k 10 "${GIT_NET_TIMEOUT}" git fetch --quiet --no-tags --no-recurse-submodules origin main 2>&1) || _fetch_rc=$?
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
            _fetch_out=$( _run_capped "${GIT_NET_TIMEOUT}" git fetch --quiet --no-tags --no-recurse-submodules origin "$TARGET_BRANCH" ) && _fetch_rc=0 || _fetch_rc=$?
>>>>>>> origin/main
            _fetch_mode="full (blobless refused)"
        fi
        _fetch_took=$(( $(date +%s) - _fetch_start ))
        if [ -n "$_fetch_out" ]; then
            printf '%s\n' "$_fetch_out" | _sanitize
        fi
        if [ "$_fetch_rc" -ne 0 ]; then
<<<<<<< HEAD
            echo "::warning::fetch of origin/main failed rc=${_fetch_rc} after ${_fetch_took}s (${_fetch_mode}, GIT_NET_TIMEOUT=${GIT_NET_TIMEOUT}s) on index-only attempt $_attempt"
            _backoff_sleep "$_backoff" $((RANDOM % 4)); _backoff=$((_backoff * 2))
            continue
        fi
        echo "fetched origin/main in ${_fetch_took}s (${_fetch_mode})"
=======
            echo "::warning::fetch of origin/${TARGET_BRANCH} failed rc=${_fetch_rc} after ${_fetch_took}s (${_fetch_mode}, GIT_NET_TIMEOUT=${GIT_NET_TIMEOUT}s) on index-only attempt $_attempt"
            _backoff_sleep "$_backoff" $((RANDOM % 4)); _backoff=$((_backoff * 2))
            continue
        fi
        echo "fetched origin/${TARGET_BRANCH} in ${_fetch_took}s (${_fetch_mode})"
>>>>>>> origin/main
        _base=$(git rev-parse --verify -q FETCH_HEAD || true)
        if [ -z "$_base" ]; then
            echo "::warning::no FETCH_HEAD after fetch on index-only attempt $_attempt"
            _backoff_sleep "$_backoff" $((RANDOM % 4)); _backoff=$((_backoff * 2))
            continue
        fi

        # Build origin's tree in a private index, then overlay only our paths.
        if ! GIT_INDEX_FILE="$_idx_file" git read-tree "$_base"; then
            echo "::error::could not read the tree of $_base into a temporary index"
            exit 1
        fi
        for f in "${files_to_add[@]}"; do
            if [ ! -e "$f" ]; then
                echo "::warning::path missing from the working tree, leaving origin's version: $f"
                continue
            fi
<<<<<<< HEAD
            GIT_INDEX_FILE="$_idx_file" git add -f -- "$f" 2>/dev/null || \
=======
            timeout -k 10 "$GIT_LOCAL_TIMEOUT" env GIT_INDEX_FILE="$_idx_file" git add -f -- "$f" 2>/dev/null || \
>>>>>>> origin/main
                echo "::warning::could not stage $f"
        done
        _tree=$(GIT_INDEX_FILE="$_idx_file" git write-tree)
        if [ "$_tree" = "$(git rev-parse "${_base}^{tree}")" ]; then
<<<<<<< HEAD
            echo "origin/main already holds these file contents — nothing to push"
=======
            echo "origin/${TARGET_BRANCH} already holds these file contents — nothing to push"
>>>>>>> origin/main
            exit 0
        fi

        _commit=$(git commit-tree "$_tree" -p "$_base" -m "$commit_msg")
        git update-ref -m "safe_commit_push index-only" HEAD "$_commit" 2>/dev/null || true

<<<<<<< HEAD
<<<<<<< HEAD
        push_output=$( _run_capped "${GIT_NET_TIMEOUT}" git push --quiet origin "$_commit:refs/heads/$TARGET_BRANCH" ); push_rc=$?
=======
        push_output=$(timeout -k 10 "${GIT_NET_TIMEOUT}" git push --quiet origin "$_commit:refs/heads/main" 2>&1) && push_rc=0 || push_rc=$?
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
        # `var=$(cmd); rc=$?` aborts under `set -e` the instant the push fails, so the auth
        # and retry classification below never runs - that is what turned 20 push tests red.
        push_output=$( _run_capped "${GIT_NET_TIMEOUT}" git push --quiet origin "$_commit:refs/heads/$TARGET_BRANCH" ) && push_rc=0 || push_rc=$?
>>>>>>> origin/main
        echo "$push_output" | _sanitize

        if [ $push_rc -eq 0 ]; then
            if [ "$_prior_rejected" = false ] || _remote_has_head; then
                echo "Pushed $(git rev-parse --short "$_commit") on index-only attempt $_attempt"
                exit 0
            fi
<<<<<<< HEAD
            echo "::warning::push returned success but origin/main does not contain $_commit — retrying"
=======
            echo "::warning::push returned success but origin/${TARGET_BRANCH} does not contain $_commit — retrying"
>>>>>>> origin/main
        fi

        if echo "$push_output" | grep -qiE "(^|[[:space:](])(401|403)([[:space:])]|$)|Authentication failed|Permission denied|remote: Permission to|could not read Username|terminal prompts disabled|could not read Password|invalid credentials|bad credentials"; then
            echo "ERROR: Authentication/permission failure - aborting (no retry)"
            exit 1
        fi

        _prior_rejected=true
<<<<<<< HEAD
        echo "index-only attempt $_attempt lost the race to main — retrying from a fresh base"
=======
        echo "index-only attempt $_attempt lost the race to ${TARGET_BRANCH} — retrying from a fresh base"
>>>>>>> origin/main
        _backoff_sleep "$_backoff" $((RANDOM % 4))
        _backoff=$((_backoff * 2))
    done

    echo "ERROR: All $MAX_RETRIES index-only push attempts failed"
    exit 1
fi

<<<<<<< HEAD
# Stage files
for f in "${files_to_add[@]}"; do
    git add "$f" 2>/dev/null || true
=======
# Stage files (each add capped: a huge generated ledger must not hold the step open)
for f in "${files_to_add[@]}"; do
    timeout -k 10 "$GIT_LOCAL_TIMEOUT" git add "$f" 2>/dev/null || true
>>>>>>> origin/main
done

# Check if anything to commit
if git diff --cached --quiet; then
    echo "No changes to commit"
    exit 0
fi

# Stash staged changes so we can pull cleanly
<<<<<<< HEAD
git stash 2>/dev/null || true
=======
timeout -k 10 "$GIT_LOCAL_TIMEOUT" git stash 2>/dev/null || true
>>>>>>> origin/main

# Desync cron-aligned finishers before the first pull/push. Many workflows end
# near the same minute; without this they all hit "fetch first" together and
# the pure exponential sleeps (3/6/12/…) stay synchronized. Cap is small so
# short jobs still fit under MAX_TOTAL_SECONDS.
if [ "${INITIAL_JITTER_MAX}" -gt 0 ]; then
    _init_jitter=$((RANDOM % (INITIAL_JITTER_MAX + 1)))
    if [ "$_init_jitter" -gt 0 ]; then
        echo "Initial desync jitter ${_init_jitter}s (cap ${INITIAL_JITTER_MAX}s) before commit/push"
        sleep "$_init_jitter"
    fi
fi

backoff=$INITIAL_BACKOFF
prior_push_rejected=false
for attempt in $(seq 1 $MAX_RETRIES); do
 if [ $(( $(date +%s) - START_EPOCH )) -ge $MAX_TOTAL_SECONDS ]; then
  echo "::error::Commit/push budget ${MAX_TOTAL_SECONDS}s exhausted after $((attempt-1)) attempt(s); aborting instead of overrunning the job"
  exit 1
 fi
    echo "=== Push attempt $attempt/$MAX_RETRIES (budget ${MAX_TOTAL_SECONDS}s) ==="

    # Fresh pull before each attempt (bounded by GIT_NET_TIMEOUT to avoid hangs).
    # --autostash: after attempt 1 the generated JSON/files_to_add are committed but
    # OTHER files touched by the same run (e.g. contract/cadence/lock files) remain
    # unstaged; a plain `git pull --rebase` then fails with "You have unstaged
    # changes", the remote tip is never integrated, and every retry push is rejected
    # "fetch first" → all MAX_RETRIES fail (copy-trader run 46856040081, 2026-12-02).
    # autostash stashes those unstaged files, rebases, and restores them.
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
    _run_capped "${GIT_PULL_TIMEOUT}" git pull --rebase --autostash --no-recurse-submodules origin "$TARGET_BRANCH" || {
        echo "Rebase failed or timed out, trying merge strategy..."
        git rebase --abort 2>/dev/null || true
        _run_capped "${GIT_PULL_TIMEOUT}" git pull --no-rebase --no-recurse-submodules -X ours origin "$TARGET_BRANCH" || true
<<<<<<< HEAD
=======
    timeout -k 10 "${GIT_PULL_TIMEOUT}" git pull --rebase --autostash --no-recurse-submodules origin main 2>&1 | _sanitize || {
        echo "Rebase failed or timed out, trying merge strategy..."
        git rebase --abort 2>/dev/null || true
        timeout -k 10 "${GIT_PULL_TIMEOUT}" git pull --no-rebase --no-recurse-submodules -X ours origin main 2>&1 | _sanitize || true
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
    }

    # Restore our stashed changes
    if [ "$attempt" -eq 1 ]; then
        git stash pop 2>/dev/null || {
            # Stash-pop conflict semantics (verified 2026-12-02):
            #   --ours   = current HEAD = origin/main AFTER the pull above (stale/remote)
            #   --theirs = the stashed changes = THIS run's locally generated output
            # (the conflict markers read "<<<<<<< Updated upstream" vs
            #  ">>>>>>> Stashed changes"). The old code took --ours for generated files
            # and then re-resolved every still-unmerged path with --theirs, so the
            # --ours pass was dead code and ALL conflicts silently took the local
            # version — including shared files this workflow does not own, which could
            # clobber newer origin data. Resolve each side explicitly and stage it
            # immediately: `git checkout --ours/--theirs` only touches the working
            # tree and leaves the index unmerged, so an un-staged path is re-resolved
            # by the next pass.
            #   * caller-generated files  -> --theirs (local, freshly generated)
            #   * everything else         -> --ours   (origin, keep the newer remote)
            _conflicted=$(git diff --name-only --diff-filter=U 2>/dev/null | wc -l | tr -d ' ')
            echo "::warning::Stash-pop conflict on ${_conflicted:-0} file(s) — keeping generated files local, shared files at origin"
            for f in "${files_to_add[@]}"; do
                git checkout --theirs -- "$f" 2>/dev/null && git add -- "$f" 2>/dev/null || true
            done
            while IFS= read -r _p; do
                [ -z "$_p" ] && continue
                git checkout --ours -- "$_p" 2>/dev/null && git add -- "$_p" 2>/dev/null || true
            done < <(git diff --name-only --diff-filter=U 2>/dev/null)
            # Fail loudly on any unusual conflict type the resolver above could
            # not settle (e.g. delete/modify) instead of silently committing
            # nothing or, worse, committing conflict markers.
            _left=$(git diff --name-only --diff-filter=U 2>/dev/null || true)
            if [ -n "$_left" ]; then
                echo "::error::Unresolved stash-pop conflicts remain — aborting so conflicts are not masked:"
                printf '%s\n' "$_left" | sed 's/^/::error::  /'
                exit 1
            fi
            git stash drop 2>/dev/null || true
        }
    fi

<<<<<<< HEAD
    # Re-stage our target files and commit
    for f in "${files_to_add[@]}"; do
        git add "$f" 2>/dev/null || true
=======
    # 2026-12-09: unstage whatever the paths above left behind BEFORE re-adding only our
    # files. `git pull --rebase --autostash` (the retry path above) pops the stash into the
    # INDEX, so every local modification comes back staged; the commit at the end of this
    # function then commits all of it and the files_to_add contract is bypassed. Measured
    # on strategy-exploration: commit b40a1cd046b5 (2026-12-09T06:14:21Z) carried 21 files
    # and 805,601 changed lines, lead file docs/strategy_hub/all_trades.json at
    # +430,408/-109,958 - a 46 MB sidecar that is NOT in that workflow's files=() list. It
    # happens only on the runs that lost a push race, which is why 3 of the last 8
    # exploration commits carry it and the rest do not: contention -> rejected push ->
    # autostash -> whole-tree commit -> ~100 MB push -> more likely to lose again.
    timeout -k 10 "$GIT_LOCAL_TIMEOUT" git reset -q 2>/dev/null || true

    # Re-stage our target files and commit
    for f in "${files_to_add[@]}"; do
        timeout -k 10 "$GIT_LOCAL_TIMEOUT" git add "$f" 2>/dev/null || true
>>>>>>> origin/main
    done

    if git diff --cached --quiet; then
        # A rejected push leaves a committed HEAD but no staged diff. Reuse the
        # common push/auth/retry path below, then prove that HEAD reached origin.
        if [ "$prior_push_rejected" = true ]; then
            if _remote_has_head; then
<<<<<<< HEAD
                echo "Verified: origin/main contains local HEAD $(git rev-parse --short HEAD)"
                exit 0
            fi
            echo "No new diff, but local HEAD is ahead of origin/main - retrying push of existing commit"
=======
                echo "Verified: origin/${TARGET_BRANCH} contains local HEAD $(git rev-parse --short HEAD)"
                exit 0
            fi
            echo "No new diff, but local HEAD is ahead of origin/${TARGET_BRANCH} - retrying push of existing commit"
>>>>>>> origin/main
            # Re-integrate the latest remote tip NOW, immediately before the push.
            # With dozens of workflows writing to main, the base can move again
            # between the loop-top pull and this push; pushing a stale base is the
            # #1 cause of "! [rejected] main -> main (fetch first)" rejections.
            # Rebasing here closes that window.
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
            _run_capped "${GIT_PULL_TIMEOUT}" git pull --rebase --autostash --no-recurse-submodules origin "$TARGET_BRANCH" || {
                echo "Pre-push rebase failed or timed out, trying merge strategy..."
                git rebase --abort 2>/dev/null || true
                _run_capped "${GIT_PULL_TIMEOUT}" git pull --no-rebase --no-recurse-submodules -X ours origin "$TARGET_BRANCH" || true
<<<<<<< HEAD
=======
            timeout -k 10 "${GIT_PULL_TIMEOUT}" git pull --rebase --autostash --no-recurse-submodules origin main 2>&1 | _sanitize || {
                echo "Pre-push rebase failed or timed out, trying merge strategy..."
                git rebase --abort 2>/dev/null || true
                timeout -k 10 "${GIT_PULL_TIMEOUT}" git pull --no-rebase --no-recurse-submodules -X ours origin main 2>&1 | _sanitize || true
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
            }
        else
            echo "No changes after pull — already up to date"
            exit 0
        fi
    fi

    # BUG FIX (issue #141): refuse to commit if any staged file contains unresolved
    # git conflict markers. The stash-pop recovery path above can leave <<<<<<< / =======
    # / >>>>>>> markers inside JSON/data files (e.g. ai_challenge_summary.json,
    # stock_prices.json, swarm_weights.json) and the auto-commit would push broken data
    # straight to main. If markers are found, unstage, drop the stash, and exit non-zero
    # so the workflow fails loudly instead of silently corrupting the default branch.
    _marker_hits=""
    while IFS= read -r _staged; do
        [ -z "$_staged" ] && continue
        [ -f "$_staged" ] || continue
        if git check-attr binary -- "$_staged" 2>/dev/null | grep -q 'binary: set'; then
            continue
        fi
        if grep -lE '^(<<<<<<<|=======$|>>>>>>>)' -- "$_staged" >/dev/null 2>&1; then
            _marker_hits="${_marker_hits}${_staged}\n"
        fi
    done < <(git diff --cached --name-only --diff-filter=ACM 2>/dev/null)
    if [ -n "$_marker_hits" ]; then
        echo "::error::Refusing to commit — unresolved git conflict markers detected:"
        printf "%b" "$_marker_hits" | sed 's/^/::error::  /'
        git reset HEAD -- . 2>/dev/null || true
        git stash drop 2>/dev/null || true
        exit 1
    fi

    # Only commit if HEAD doesn't already have our message (avoid duplicate commits)
<<<<<<< HEAD
    git diff --cached --quiet || git commit -m "$commit_msg" 2>/dev/null || true

    # Push — capture exit code for retry logic (bounded so hangs don't burn job time)
<<<<<<< HEAD
    push_output=$( _run_capped "${GIT_NET_TIMEOUT}" git push origin "HEAD:$TARGET_BRANCH" ); push_rc=$?
=======
    push_output=$(timeout -k 10 "${GIT_NET_TIMEOUT}" git push origin main 2>&1) && push_rc=0 || push_rc=$?
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
    git diff --cached --quiet || timeout -k 10 "$GIT_LOCAL_TIMEOUT" git commit -m "$commit_msg" 2>/dev/null || true

    # Push — capture exit code for retry logic (bounded so hangs don't burn job time)
    # Same `set -e` trap as the index-only path: a rejected push must reach the
    # classification below instead of killing the script with an invisible exit 1.
    push_output=$( _run_capped "${GIT_NET_TIMEOUT}" git push origin "HEAD:$TARGET_BRANCH" ) && push_rc=0 || push_rc=$?
>>>>>>> origin/main
    echo "$push_output" | _sanitize

    if [ $push_rc -eq 0 ]; then
        if [ "$prior_push_rejected" = false ] || _remote_has_head; then
            echo "Pushed successfully on attempt $attempt"
            exit 0
        fi
<<<<<<< HEAD
        echo "::warning::Push returned success but origin/main does not contain local HEAD — retrying"
=======
        echo "::warning::Push returned success but origin/${TARGET_BRANCH} does not contain local HEAD — retrying"
>>>>>>> origin/main
    fi

    # Ref-lock/non-fast-forward races are retryable, even when a SHA contains
    # 401/403. Set the flag before continuing so a committed HEAD is re-pushed.
    # Extended jitter (5-12s) matches safe_push.sh — plain exponential alone
    # re-collides when N writers share the same backoff clock (#1389).
    if echo "$push_output" | grep -qiE "cannot lock ref|but is at|failed to lock|stale info|remote rejected.*(is at|non-fast-forward|fetch first)"; then
        prior_push_rejected=true
        echo "Push rejected with a ref-lock/non-fast-forward race on attempt $attempt, retrying after fresh pull..."
        _backoff_sleep "$backoff" $((RANDOM % 8 + 5))
        backoff=$((backoff * 2))
        continue
    fi

    # Keep HTTP status boundaries so hashes cannot be mistaken for auth errors.
    if echo "$push_output" | grep -qiE "(^|[[:space:](])(401|403)([[:space:])]|$)|Authentication failed|Permission denied|remote: Permission to|could not read Username|terminal prompts disabled|could not read Password|invalid credentials|bad credentials"; then
        echo "ERROR: Authentication/permission failure - aborting (no retry)"
        exit 1
    fi

    # GH013 / "Cannot force-push" is a non-fast-forward rejection on a protected
    # branch. A fresh pull --rebase on the next attempt turns it into a
    # fast-forward, so classify it as retryable instead of stalling here.
    if echo "$push_output" | grep -qiE "GH013|Cannot force-push"; then
        prior_push_rejected=true
        echo "Push rejected with GH013/non-fast-forward on attempt $attempt, retrying after fresh pull..."
        _backoff_sleep "$backoff" $((RANDOM % 8 + 5))
        backoff=$((backoff * 2))
        continue
    fi

    prior_push_rejected=true
    echo "Push failed on attempt $attempt..."
    _backoff_sleep "$backoff" $((RANDOM % 4))
    backoff=$((backoff * 2))  # exponential backoff: 3, 6, 12, 24, … (capped per sleep)
done

echo "ERROR: All $MAX_RETRIES push attempts failed"
exit 1
