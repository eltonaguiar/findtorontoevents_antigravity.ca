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
#   GIT_LOCAL_TIMEOUT              per-op cap for LOCAL git work (add/stash/reset/
#                                  commit), default 300s. Network caps alone did not
#                                  bound the step: on strategy-exploration run
#                                  48237612512 (2026-12-09) the commit step sat 55+
#                                  min inside the step with every network op capped,
#                                  so the unbounded part was index/commit work on the
#                                  ~50 MB hub + ~84 MB of flat-ledger exports.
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
# Which branch to integrate with and push to. Hardcoded "main" here was the same
# bug safe_push.sh fixed: a workflow_dispatch run started from a branch rebased
# against main and then pushed HEAD onto main, so the push was rejected and the
# whole retry budget burned. money-ready-snapshot run 48159745867 (dispatched on
# PR #1644's branch, 2026-12-08) spent the full 360 s budget failing exactly that
# way. On main - the normal case - this is a no-op change.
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

GIT_PULL_TIMEOUT=${GIT_PULL_TIMEOUT:-75} # slightly above the old 60s; hard total cap below
MAX_RETRIES=${SAFE_COMMIT_MAX_RETRIES:-8}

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
# Local (no-network) git work is capped separately: `git add`/`git commit` on the
# ~50 MB hub plus ~84 MB of ledger exports is the other way this step can overrun
# its budget, and MAX_TOTAL_SECONDS is only checked BETWEEN attempts.
GIT_LOCAL_TIMEOUT=${GIT_LOCAL_TIMEOUT:-300}
# Index-only mode asks for the TIP only. A plain `git fetch origin main` on this
# repo walks 371k commits and exceeded the 300s per-op cap twice in a row on
# run 48325909864 (2026-12-09): blobless fetch timed out, the full fallback timed
# out, the 900s budget died after 2 attempts, and the board stayed frozen at the
# 14:16 hub even though the regen and every gate had passed. Measured on the same
# repo from a client: `git clone --depth=1 --filter=blob:none --no-checkout` = 0.8s,
# and an index-only commit built on that shallow tip pushed in 30s. The shallow
# boundary is harmless here because the mode only needs the tip's TREE and parent.
SAFE_COMMIT_FETCH_DEPTH=${SAFE_COMMIT_FETCH_DEPTH:-1}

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
    # Never let one operation outlive the step's wall budget. The retry loops used
    # to check MAX_TOTAL_SECONDS only BETWEEN attempts, so a stalled fetch could
    # overshoot it by a whole attempt: run 48325909864 spent 600 s on attempt 1 and
    # 600 s on attempt 2, then aborted at 1203 s against a 900 s budget. Clamp to
    # what is actually left (and refuse to start an op with nothing left).
    local _remaining=$(( MAX_TOTAL_SECONDS - ( $(date +%s) - START_EPOCH ) ))
    if [ "$_remaining" -le 0 ]; then
        echo "::warning::commit/push budget ${MAX_TOTAL_SECONDS}s is spent - not starting '$1'"
        return 124
    fi
    if [ "$_secs" -gt "$_remaining" ]; then
        _secs=$_remaining
    fi
    local _out
    _out=$(mktemp 2>/dev/null || echo "/tmp/run_capped_$$.log")
    timeout -k 10 "$_secs" "$@" >"$_out" 2>&1
    local _rc=$?
    _sanitize < "$_out" || true
    rm -f "$_out" 2>/dev/null || true
    return $_rc
}

# --- Integrate the remote tip into the current branch ----------------------
# Three strategies, each capped, each reporting rc + elapsed so a timeout is
# never mistaken for a lost race. 2026-12-09: the blobless fetch + local rebase
# now runs FIRST - it is the one that actually works on a long-running job,
# because `git pull` performs a FULL fetch and on this repo the gap a 20-40 min
# job accumulates (main takes a commit every ~10 s) exceeds any sane per-op cap.
# The two pull strategies remain as fallbacks for servers that refuse the filter. Measured 2026-12-09 on strategy-exploration run 48286478196:
# 4/4 pulls -- and the pre-push rebase -- died at exactly 75 s, so HEAD was
# never integrated, every push was rejected "fetch first", and the hub did not
# publish for the whole 480 s budget. A blobless fetch of the same gap is ~1.8 MB
# and returns in about a second (see the index-only notes above); the rebase it
# feeds is LOCAL work bounded by GIT_LOCAL_TIMEOUT.
# --- A target ref that cannot exist ----------------------------------------
# A workflow_dispatch run pushes to the branch it was started from. When that
# branch is deleted while the job runs - a PR branch merged and cleaned up - every
# retry gets the same unanswerable answer:
#   fatal: couldn't find remote ref fix/gha-strategy-push-retries   (rc 128)
# On strategy-exploration run 48309938625 (2026-12-09) that burned all 8 index-only
# attempts and 186 s of a 900 s budget re-asking it. `ls-remote --exit-code`
# separates the two cases: rc 2 = no such ref (permanent), rc 128 = transport or
# auth problem (worth retrying). One round trip, so it is cheap to re-check.
_target_branch_missing() {
    local _rc=0
    timeout -k 10 "${GIT_NET_TIMEOUT}" git ls-remote --exit-code --heads origin \
        "refs/heads/${TARGET_BRANCH}" >/dev/null 2>&1 || _rc=$?
    [ "$_rc" -eq 2 ]
}

# Same fact, read off a git command's own output (fetch/push already told us).
_is_missing_ref_error() {
    printf '%s' "${1:-}" | grep -qiE "couldn't find remote ref|remote ref does not exist|Repository not found|not our ref|no such remote branch"
}

_integrate_remote() {
    # Deleted mid-run: nothing below can succeed, so stop instead of paying for
    # three capped network strategies on every remaining attempt.
    if _target_branch_missing; then
        echo "::error::origin has no branch '${TARGET_BRANCH}' - the ref this run pushes to was deleted; aborting without retrying (non-retryable)"
        exit 1
    fi
    local _t0 _rc

    # Strategy 1 (cheapest first): blobless fetch + LOCAL rebase.
    # 2026-12-09: this used to be strategy 3, reached only after TWO full `git pull`
    # attempts that each burn GIT_PULL_TIMEOUT. Runs 48412095589 / 48412215685 spent
    # their whole budget there (rebase pull rc=124 at 150s, merge pull rc=124 at 150s,
    # then "! [rejected] ... (fetch first)") and never reached this path at all.
    # The blobless fetch moves ~1.8 MB for the whole gap and returns in seconds, and the
    # rebase it feeds is local work bounded by GIT_LOCAL_TIMEOUT, so trying it first
    # removes up to 2 x GIT_PULL_TIMEOUT of guaranteed-dead time per attempt.
    # Same semantics as the rebase pull below (rebase onto the remote tip, autostash),
    # so ordering changes only which transport is tried first.
    _t0=$(date +%s)
    if _run_capped "${GIT_NET_TIMEOUT}" git fetch --quiet --filter=blob:none --no-tags --no-recurse-submodules origin "$TARGET_BRANCH"; then
        echo "blobless fetch of origin/${TARGET_BRANCH} took $(( $(date +%s) - _t0 ))s"
        _t0=$(date +%s)
        if timeout -k 10 "${GIT_LOCAL_TIMEOUT}" git rebase --autostash FETCH_HEAD; then
            echo "local rebase onto FETCH_HEAD took $(( $(date +%s) - _t0 ))s"
            return 0
        fi
        echo "::warning::local rebase onto FETCH_HEAD failed after $(( $(date +%s) - _t0 ))s (cap ${GIT_LOCAL_TIMEOUT}s): trying rebase pull"
        git rebase --abort 2>/dev/null || true
    else
        echo "::warning::blobless fetch of origin/${TARGET_BRANCH} failed after $(( $(date +%s) - _t0 ))s (cap ${GIT_NET_TIMEOUT}s): trying rebase pull"
    fi

    # Strategy 2: `git pull --rebase` performs a FULL fetch of the gap. Kept as the
    # fallback for repos/servers that refuse the blob filter.
    _t0=$(date +%s)
    _run_capped "${GIT_PULL_TIMEOUT}" git pull --rebase --autostash --no-recurse-submodules origin "$TARGET_BRANCH" && return 0
    _rc=$?
    echo "::warning::rebase pull failed rc=${_rc} after $(( $(date +%s) - _t0 ))s (cap ${GIT_PULL_TIMEOUT}s): trying merge strategy"
    git rebase --abort 2>/dev/null || true

    # Strategy 3: merge with caller-wins conflict resolution.
    _t0=$(date +%s)
    _run_capped "${GIT_PULL_TIMEOUT}" git pull --no-rebase --no-recurse-submodules -X ours origin "$TARGET_BRANCH" && return 0
    _rc=$?
    echo "::warning::merge pull failed rc=${_rc} after $(( $(date +%s) - _t0 ))s (cap ${GIT_PULL_TIMEOUT}s): no integrate strategy left"
    git merge --abort 2>/dev/null || true
    return 1
}

# Helper: prove that a prior rejected push actually landed before exiting 0.
# Checks the remote tip first; if it moved, fetches and checks ancestry.
_remote_has_head() {
    local local_head remote_tip
    local_head=$(git rev-parse HEAD 2>/dev/null || echo "")
    [ -n "$local_head" ] || return 1
    remote_tip=$(timeout -k 10 "${GIT_NET_TIMEOUT}" git ls-remote origin "refs/heads/$TARGET_BRANCH" 2>/dev/null | awk 'NR==1{print $1}')
    [ -n "$remote_tip" ] || return 1
    if [ "$local_head" = "$remote_tip" ]; then
        return 0
    fi
    if timeout -k 10 "${GIT_NET_TIMEOUT}" git fetch -q --no-recurse-submodules origin "$TARGET_BRANCH" 2>/dev/null; then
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
# Fail fast when the target branch never existed on this remote (SAFE_PUSH_BRANCH
# typo, or a dispatch from a branch that was already deleted). main is the default
# and not worth the round trip; _integrate_remote also re-checks per attempt for the
# branch-deleted-mid-run case.
if [ "$TARGET_BRANCH" != "main" ] && _target_branch_missing; then
    echo "::error::origin has no branch '${TARGET_BRANCH}' - cannot push to a ref that does not exist; aborting without retrying (non-retryable)"
    exit 1
fi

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
            # Same `set -e` trap as the push sites below: `var=$(cmd); rc=$?` kills the
            # script when the fetch fails, so the blobless->full fallback and the retry
            # would be dead code. Fetch failures are expected on a lost race.
            _fetch_out=$( _run_capped "${GIT_NET_TIMEOUT}" git fetch --quiet --depth="${SAFE_COMMIT_FETCH_DEPTH}" --filter=blob:none --no-tags --no-recurse-submodules origin "$TARGET_BRANCH" ) && _fetch_rc=0 || _fetch_rc=$?
            if [ "$_fetch_rc" -eq 0 ]; then
                _fetch_mode="blobless"
            fi
        fi
        if [ "$_fetch_rc" -eq 124 ]; then
            # A timeout is congestion, not the server refusing the blob filter.
            # Retrying a stalled connection with a FULL fetch moves strictly more
            # data and burns a second whole cap: run 48325909864 spent 300 s
            # blobless + 300 s full on attempt 1, 600 s more on attempt 2, then
            # aborted 303 s past MAX_TOTAL_SECONDS=900 without reaching the cheap
            # retry that recovered copy-trader-intelligence minutes later
            # (48330152609: blobless fetch 421 s, then 0 s and a clean push).
            _fetch_mode="blobless (timed out)"
        elif [ "$_fetch_rc" -ne 0 ]; then
            _fetch_rc=0
            _fetch_out=$( _run_capped "${GIT_NET_TIMEOUT}" git fetch --quiet --depth="${SAFE_COMMIT_FETCH_DEPTH}" --no-tags --no-recurse-submodules origin "$TARGET_BRANCH" ) && _fetch_rc=0 || _fetch_rc=$?
            _fetch_mode="full (blobless refused)"
        fi
        _fetch_took=$(( $(date +%s) - _fetch_start ))
        if [ -n "$_fetch_out" ]; then
            printf '%s\n' "$_fetch_out" | _sanitize
        fi
        if [ "$_fetch_rc" -ne 0 ]; then
            # A missing ref is final: attempt 2 asks the same question and gets the
            # same rc 128. Only transport/auth failures deserve the backoff.
            if _is_missing_ref_error "$_fetch_out"; then
                echo "::error::origin/${TARGET_BRANCH} does not exist (${_fetch_mode}, rc=${_fetch_rc}) - aborting without retrying (non-retryable)"
                exit 1
            fi
            echo "::warning::fetch of origin/${TARGET_BRANCH} failed rc=${_fetch_rc} after ${_fetch_took}s (${_fetch_mode}, depth=${SAFE_COMMIT_FETCH_DEPTH}, GIT_NET_TIMEOUT=${GIT_NET_TIMEOUT}s) on index-only attempt $_attempt"
            _backoff_sleep "$_backoff" $((RANDOM % 4)); _backoff=$((_backoff * 2))
            continue
        fi
        echo "fetched origin/${TARGET_BRANCH} in ${_fetch_took}s (${_fetch_mode}, depth=${SAFE_COMMIT_FETCH_DEPTH})"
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
        # Hub vintage guard (index-only): the working copy of a generated board can be
        # older than the tip this tree is built on. Keep origin's copy for those paths
        # instead of overlaying a stale hub - the same reversion that moved main's hub
        # backwards on 2026-12-09 (commit e61c7985).
        # Generalised to every caller-supplied file: a whole-file JSON publisher whose
        # on-disk copy is older than origin's blob for the same path is skipped too
        # (2026-12-24: copy-trader-intelligence overlaid a 36-minute-stale
        # alpha_engine/data/active_picks.json and reverted 19 rows / resurrected 26).
        _stale_hub_paths=""
        if [ -f tools/hub_vintage_guard.py ]; then
            _hg_py=$( _hub_guard_python || true )
            if [ -n "$_hg_py" ]; then
                _guard_args=()
                for _f in "${files_to_add[@]}"; do
                    _guard_args+=(--json-file "$_f")
                done
                _stale_hub_paths=$( "$_hg_py" tools/hub_vintage_guard.py --stale-paths --ref "$_base" "${_guard_args[@]}" 2>/dev/null || true )
                if [ -n "$_stale_hub_paths" ]; then
                    echo "hub vintage guard: working copy is older than $_base; skipping (keeping origin's copy of):"
                    printf '%s\n' "$_stale_hub_paths" | sed 's/^/  /'
                fi
            fi
        fi
        # Source paths need no guard here: this tree is built from origin's own tree, so a
        # protected source file keeps origin's copy unless the caller names it in
        # files_to_add - and naming it IS the intent the reversion guard would look for.
        for f in "${files_to_add[@]}"; do
            if [ ! -e "$f" ]; then
                echo "::warning::path missing from the working tree, leaving origin's version: $f"
                continue
            fi
            if [ -n "$_stale_hub_paths" ] && printf '%s\n' "$_stale_hub_paths" | grep -qxF -- "$f"; then
                echo "  skipped $f: working copy is older than $_base; keeping origin's copy of $f (hub vintage guard)"
                continue
            fi
            timeout -k 10 "$GIT_LOCAL_TIMEOUT" env GIT_INDEX_FILE="$_idx_file" git add -f -- "$f" 2>/dev/null || \
                echo "::warning::could not stage $f"
        done
        _tree=$(GIT_INDEX_FILE="$_idx_file" git write-tree)
        if [ "$_tree" = "$(git rev-parse "${_base}^{tree}")" ]; then
            echo "origin/${TARGET_BRANCH} already holds these file contents — nothing to push"
            exit 0
        fi

        _commit=$(git commit-tree "$_tree" -p "$_base" -m "$commit_msg")
        git update-ref -m "safe_commit_push index-only" HEAD "$_commit" 2>/dev/null || true

        # `var=$(cmd); rc=$?` aborts under `set -e` the instant the push fails, so the auth
        # and retry classification below never runs - that is what turned 20 push tests red.
        push_output=$( _run_capped "${GIT_NET_TIMEOUT}" git push --quiet origin "$_commit:refs/heads/$TARGET_BRANCH" ) && push_rc=0 || push_rc=$?
        echo "$push_output" | _sanitize

        if [ $push_rc -eq 0 ]; then
            if [ "$_prior_rejected" = false ] || _remote_has_head; then
                echo "Pushed $(git rev-parse --short "$_commit") on index-only attempt $_attempt"
                exit 0
            fi
            echo "::warning::push returned success but origin/${TARGET_BRANCH} does not contain $_commit — retrying"
        fi

        if echo "$push_output" | grep -qiE "(^|[[:space:](])(401|403)([[:space:])]|$)|Authentication failed|Permission denied|remote: Permission to|could not read Username|terminal prompts disabled|could not read Password|invalid credentials|bad credentials"; then
            echo "ERROR: Authentication/permission failure - aborting (no retry)"
            exit 1
        fi

        _prior_rejected=true
        echo "index-only attempt $_attempt lost the race to ${TARGET_BRANCH} — retrying from a fresh base"
        _backoff_sleep "$_backoff" $((RANDOM % 4))
        _backoff=$((_backoff * 2))
    done

    echo "ERROR: All $MAX_RETRIES index-only push attempts failed"
    exit 1
fi

# Stage files (each add capped: a huge generated ledger must not hold the step open)
for f in "${files_to_add[@]}"; do
    timeout -k 10 "$GIT_LOCAL_TIMEOUT" git add "$f" 2>/dev/null || true
done

# Check if anything to commit
if git diff --cached --quiet; then
    echo "No changes to commit"
    exit 0
fi

# Stash staged changes so we can pull cleanly
timeout -k 10 "$GIT_LOCAL_TIMEOUT" git stash 2>/dev/null || true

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
    # Bounded integration with three strategies (see _integrate_remote above).
    _integrate_remote || true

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
    done

    if git diff --cached --quiet; then
        # A rejected push leaves a committed HEAD but no staged diff. Reuse the
        # common push/auth/retry path below, then prove that HEAD reached origin.
        if [ "$prior_push_rejected" = true ]; then
            if _remote_has_head; then
                echo "Verified: origin/${TARGET_BRANCH} contains local HEAD $(git rev-parse --short HEAD)"
                exit 0
            fi
            echo "No new diff, but local HEAD is ahead of origin/${TARGET_BRANCH} - retrying push of existing commit"
            # Re-integrate the latest remote tip NOW, immediately before the push.
            # With dozens of workflows writing to main, the base can move again
            # between the loop-top pull and this push; pushing a stale base is the
            # #1 cause of "! [rejected] main -> main (fetch first)" rejections.
            # Rebasing here closes that window.
            _integrate_remote || true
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
    git diff --cached --quiet || timeout -k 10 "$GIT_LOCAL_TIMEOUT" git commit -m "$commit_msg" 2>/dev/null || true

    # Hub vintage guard: never publish an older generated board than origin's tip.
    # Measured 2026-12-09 (commit e61c7985): a stale checkout's merge took the older
    # hub, moving main from 16:30:58Z / 106,791 fills back to 14:16:30Z / 106,790 and
    # dropping instrument_coverage. Restore the remote family and amend.
    if [ -f tools/hub_vintage_guard.py ]; then
        _hg_py=$( _hub_guard_python || true )
        if [ -n "$_hg_py" ]; then
            if ! "$_hg_py" tools/hub_vintage_guard.py --ref "origin/${TARGET_BRANCH}"; then
                echo "::error::hub vintage guard failed (unreadable hub); refusing to publish a stale or corrupt board"
                exit 1
            fi
        else
            echo "::warning::hub vintage guard skipped: no working python interpreter on PATH"
        fi
    fi

    # --- Source reversion guard: never publish an OLDER source file than origin's ---
    # Companion to the hub vintage guard above: the same stale-branch merge that reverts a
    # generated board also reverts the code that generates it (measured 2026-12-09 at
    # e61c7985: tools/strategy_hub.py came back without the instrument-coverage split).
    # Only paths this commit never touched since the merge base are restored, so a genuine
    # edit survives; a path both sides edited fails the step closed (exit 3). Paths this
    # run authored are passed as --intent for the no-merge-base (shallow) case.
    if [ -f tools/source_reversion_guard.py ]; then
        _sr_py=$( _hub_guard_python || true )
        if [ -n "$_sr_py" ]; then
            _sr_intent=()
            for _f in "${files_to_add[@]}"; do _sr_intent+=(--intent "$_f"); done
            _sr_rc=0
            "$_sr_py" tools/source_reversion_guard.py --ref "origin/${TARGET_BRANCH}" "${_sr_intent[@]}" || _sr_rc=$?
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

    # Push — capture exit code for retry logic (bounded so hangs don't burn job time)
    # Same `set -e` trap as the index-only path: a rejected push must reach the
    # classification below instead of killing the script with an invisible exit 1.
    push_output=$( _run_capped "${GIT_NET_TIMEOUT}" git push origin "HEAD:$TARGET_BRANCH" ) && push_rc=0 || push_rc=$?
    echo "$push_output" | _sanitize

    if [ $push_rc -eq 0 ]; then
        if [ "$prior_push_rejected" = false ] || _remote_has_head; then
            echo "Pushed successfully on attempt $attempt"
            exit 0
        fi
        echo "::warning::Push returned success but origin/${TARGET_BRANCH} does not contain local HEAD — retrying"
    fi

    # A deleted target ref is not a race: the next attempt cannot succeed, so do
    # not spend the remaining budget on it.
    if _is_missing_ref_error "$push_output"; then
        echo "ERROR: origin/${TARGET_BRANCH} does not exist - aborting (no retry)"
        exit 1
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
