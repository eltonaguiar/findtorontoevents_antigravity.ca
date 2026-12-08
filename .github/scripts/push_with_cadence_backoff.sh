#!/usr/bin/env bash
# push_with_cadence_backoff.sh — merge + push with a backoff LONGER than this
# repository's commit cadence.
#
# Why this exists (issue #1551 / audit-dashboard run 47819508641):
#   The inline audit-dashboard retry loop waited 6 s, then 10 s, then gave up.
#   main receives a bot commit every 15-20 s, so every retry re-fetched,
#   re-merged and lost the ref-lock race again. 41 of 58 steps were skipped and
#   the freshly built payload was never deployed. More attempts at a
#   sub-cadence delay only produce more log lines, so the delay is the fix.
#
# Policy (defaults):
#   4 attempts; waits of 20 s, 60 s and 150 s, each jittered UPWARD by 0-30 %.
#   The jitter is one-sided on purpose: the base is a policy floor (20 s is the
#   top of the measured 15-20 s commit cadence), so jitter must only add wait,
#   never subtract it. The earlier 15/45/120 s +/-30 % schedule jittered the
#   first wait down to 11-14 s, i.e. 4 of its 9 possible first waits were still
#   shorter than the cadence they were meant to clear.
#   Every attempt re-fetches and re-merges origin/<branch> before pushing.
#   Exhaustion is fatal and names the ref, every sha git reported, and the
#   competing commit (author + subject) now at the tip.
#
# Usage:
#   bash .github/scripts/push_with_cadence_backoff.sh [branch]
#   bash .github/scripts/push_with_cadence_backoff.sh --print-schedule
#
# Env:
#   PUSH_MAX_ATTEMPTS        default 4
#   PUSH_BACKOFF_SCHEDULE    default "20 60 150" (one wait per retry)
#   PUSH_JITTER_PCT          default 30 (percent, applied upward only:
#                            delay = base + [0, +PCT])
#   PUSH_POST_MERGE_HOOK     optional script run after every merge, pre-push
#   PUSH_BRANCH / SAFE_PUSH_BRANCH / GITHUB_REF_NAME  branch, default main
#   TOKEN_FOR_PUSH / GH_PAT  only used to redact output
#   GIT_PULL_TIMEOUT         default 120 s per merge
#   GIT_NET_TIMEOUT          default 120 s per push
#
# The caller owns the commit: this helper never stages or commits. The caller
# must also make the tree clean enough for `git pull` (audit-dashboard stashes
# out-of-scope changes first).
set -uo pipefail

export GIT_TERMINAL_PROMPT=0
export GIT_ASKPASS=/bin/true
# Do not kill slow-but-alive transfers; the per-op timeout below is the cap.
export GIT_HTTP_LOW_SPEED_LIMIT=0
export GIT_HTTP_LOW_SPEED_TIME=999999

BRANCH="${1:-${PUSH_BRANCH:-${SAFE_PUSH_BRANCH:-${GITHUB_REF_NAME:-main}}}}"
MAX_ATTEMPTS="${PUSH_MAX_ATTEMPTS:-4}"
BACKOFF_SCHEDULE="${PUSH_BACKOFF_SCHEDULE:-20 60 150}"
JITTER_PCT="${PUSH_JITTER_PCT:-30}"
POST_MERGE_HOOK="${PUSH_POST_MERGE_HOOK:-}"
GIT_PULL_TIMEOUT="${GIT_PULL_TIMEOUT:-120}"
GIT_NET_TIMEOUT="${GIT_NET_TIMEOUT:-120}"
_TOKEN="${TOKEN_FOR_PUSH:-${GH_PAT:-}}"

read -r -a _SCHEDULE <<< "$BACKOFF_SCHEDULE"
if [ "${#_SCHEDULE[@]}" -eq 0 ]; then
  _SCHEDULE=(20 60 150)
fi
_LAST_INDEX=$(( ${#_SCHEDULE[@]} - 1 ))

# Concurrent runners that start on the same cron minute must not share a
# jitter sequence. Seed from the run id when GitHub provides one, mixed with
# the shell PID so two invocations in the same job (and two jobs in the same
# run on different runners) do not draw identical waits.
if [ -n "${GITHUB_RUN_ID:-}" ]; then
  RANDOM=$(( (GITHUB_RUN_ID + $$) % 32768 ))
fi

_jittered_delay() {
  # Sets JITTERED to base + [0, JITTER_PCT] percent, never below 1 second.
  # One-sided on purpose: the base is a floor that must stay above the commit
  # cadence, so jitter only ever adds wait. Symmetric jitter turned the 15 s
  # base into 11 s, which is shorter than the 15-20 s cadence it targets.
  local base=$1 span delta
  span=$(( base * JITTER_PCT / 100 ))
  if [ "$span" -lt 0 ]; then span=0; fi
  delta=0
  if [ "$span" -gt 0 ]; then
    delta=$(( RANDOM % (span + 1) ))
  fi
  JITTERED=$(( base + delta ))
  [ "$JITTERED" -lt 1 ] && JITTERED=1
}

_sanitize() {
  if [ -n "$_TOKEN" ]; then
    sed "s|${_TOKEN}|***TOKEN***|g"
  else
    cat
  fi
}

_is_auth_failure() {
  printf '%s' "$1" | grep -qiE 'HTTP (401|403)|Authentication failed|Permission denied|could not read Username|invalid credentials|bad credentials'
}

_is_permanent_rejection() {
  printf '%s' "$1" | grep -qiE 'pre-receive hook declined|push declined due to|protected branch|GH[0-9]{3}|refusing to (allow|update)'
}

_timeout_prefix() {
  # Echo a timeout wrapper when available. Kept as a string so an absent
  # `timeout` (minimal containers) still runs the plain command.
  local seconds=$1
  if command -v timeout >/dev/null 2>&1; then
    printf 'timeout -k 10 %s' "$seconds"
  fi
}

_run_git_with_timeout() {
  local seconds=$1
  shift
  local prefix
  prefix=$(_timeout_prefix "$seconds")
  if [ -n "$prefix" ]; then
    # shellcheck disable=SC2086
    $prefix git "$@"
  else
    git "$@"
  fi
}

_all_output=""
_push_rejected=0

_report_failure() {
  local expected tip named who
  expected=$(git rev-parse HEAD 2>/dev/null || echo unknown)

  echo ""
  if [ "$_push_rejected" -eq 1 ]; then
    echo "::error title=push-ref-lock::cannot lock ref 'refs/heads/${BRANCH}' — push failed after ${MAX_ATTEMPTS} attempts"
  else
    echo "::error title=push-merge-failed::could not merge origin/${BRANCH} after ${MAX_ATTEMPTS} attempts; push never got a clean tree"
  fi
  echo "  our commit (expected base): ${expected}"

  # git names the shas it saw for a ref-lock rejection:
  #   cannot lock ref 'refs/heads/main': is at <actual> but expected <base>
  named=$(printf '%s\n' "$_all_output" \
    | grep -oE 'is at [0-9a-f]{7,40} but expected' \
    | awk '{print $3}' | sort -u || true)
  if [ -n "$named" ]; then
    while IFS= read -r sha; do
      [ -n "$sha" ] && echo "  ref was held by: ${sha}"
    done <<< "$named"
  fi

  # Resolve the sha that actually holds the ref now. The commit subject of a
  # bot writer names its workflow ("Dashboard pick trader: ... [skip ci]"), so
  # sha + author + subject is enough to identify the competing workflow.
  if _run_git_with_timeout "$GIT_NET_TIMEOUT" fetch --quiet origin "$BRANCH" 2>/dev/null; then
    tip=$(git rev-parse --verify "origin/${BRANCH}" 2>/dev/null || true)
  fi
  if [ -z "${tip:-}" ]; then
    tip=$(git rev-parse --verify FETCH_HEAD 2>/dev/null || true)
  fi
  if [ -n "${tip:-}" ]; then
    echo "  competing ref tip: ${tip}"
    who=$(git log -1 --format='%h %an <%ae> — %s' "$tip" 2>/dev/null || true)
    [ -n "$who" ] && echo "  competing commit:  ${who}"
  fi
  echo "  The competing commit subject above names the workflow that held the lock."
  echo "  Nothing was published; refusing to exit 0."
  exit 1
}

if [ "${1:-}" = "--print-schedule" ]; then
  for i in "${!_SCHEDULE[@]}"; do
    _jittered_delay "${_SCHEDULE[$i]}"
    echo "retry[$((i + 1))] base=${_SCHEDULE[$i]}s delay=${JITTERED}s"
  done
  exit 0
fi

attempt=1
while [ "$attempt" -le "$MAX_ATTEMPTS" ]; do
  echo "Push attempt ${attempt}/${MAX_ATTEMPTS}: re-fetching and re-merging origin/${BRANCH}..."

  merge_output=$(_run_git_with_timeout "$GIT_PULL_TIMEOUT" pull \
    --no-rebase --no-recurse-submodules --allow-unrelated-histories \
    -X ours --no-edit origin "$BRANCH" 2>&1)
  merge_rc=$?
  printf '%s\n' "$merge_output" | _sanitize

  if [ "$merge_rc" -ne 0 ]; then
    git merge --abort >/dev/null 2>&1 || true
    _all_output="${_all_output}${merge_output}"$'\n'
    echo "::warning::merge with origin/${BRANCH} failed on attempt ${attempt}"
  else
    if [ -n "$POST_MERGE_HOOK" ]; then
      if ! bash "$POST_MERGE_HOOK" "$attempt"; then
        echo "::error::post-merge gate failed on attempt ${attempt}; refusing to push an unverified payload"
        exit 1
      fi
    fi

    push_output=$(_run_git_with_timeout "$GIT_NET_TIMEOUT" push origin "HEAD:${BRANCH}" 2>&1)
    push_rc=$?
    _push_rejected=1
    printf '%s\n' "$push_output" | _sanitize
    _all_output="${_all_output}${push_output}"$'\n'

    if [ "$push_rc" -eq 0 ]; then
      echo "Pushed successfully on attempt ${attempt}"
      exit 0
    fi

    if _is_auth_failure "$push_output"; then
      echo "::error title=push-auth::Authentication/permission failure on attempt ${attempt}; retrying cannot fix credentials"
      exit 1
    fi
    if _is_permanent_rejection "$push_output"; then
      echo "::error title=push-permanent::Push permanently rejected by remote (branch protection / pre-receive hook); retrying cannot succeed"
      exit 1
    fi
  fi

  if [ "$attempt" -lt "$MAX_ATTEMPTS" ]; then
    schedule_index=$(( attempt - 1 ))
    [ "$schedule_index" -gt "$_LAST_INDEX" ] && schedule_index=$_LAST_INDEX
    base=${_SCHEDULE[$schedule_index]}
    _jittered_delay "$base"
    echo "Push attempt ${attempt} failed, retrying in ${JITTERED}s (base ${base}s, jitter +0..+${JITTER_PCT}%)..."
    sleep "$JITTERED"
  fi

  attempt=$(( attempt + 1 ))
done

_report_failure
