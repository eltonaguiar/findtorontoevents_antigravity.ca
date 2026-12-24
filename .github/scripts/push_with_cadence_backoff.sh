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
#   The jitter is one-sided on purpose: the base is a policy floor (20 s is
#   measured against the commit cadence), so jitter must only add wait, never
#   subtract it. The earlier 15/45/120 s +/-30 % schedule jittered the first
#   wait down to 11-14 s, i.e. 4 of its 9 possible first waits were still
#   shorter than the cadence they were meant to clear.
#   Every attempt re-fetches and re-merges origin/<branch> before pushing.
#   Exhaustion is fatal and names the ref, every sha git reported, and the
#   competing commit (author + subject) now at the tip.
#
# Evidence capture (2026-12-08, kanban t_1ffd2b2c):
#   The helper used to name the competing commit ONLY when it ran out of
#   attempts. Runs that collided once and then won therefore published nothing
#   about who beat them, which made a diffuse race look like a phantom periodic
#   competitor and sent an investigation hunting a cron to offset.
#   Now, on EVERY rejected push:
#     Push attempt 1 failed against 842dcf9e1d by Copy Trader Bot: Copy trader
#     intelligence scan 2026-12-07 22:04 UTC [skip ci], retrying in 22s
#   and on every failed merge the failure class is printed (a partial-clone
#   promisor fetch failure is NOT a competitor — it never reaches `git push`).
#   Counters are printed and, under GitHub Actions, appended to
#   $GITHUB_STEP_SUMMARY: push_attempts, push_collisions, collisions_by_author,
#   merge_failures (+ per-cause counts). Two or three runs then name the
#   competitor without anyone reading a 2 MB log.
#
# Usage:
#   bash .github/scripts/push_with_cadence_backoff.sh [branch]
#   bash .github/scripts/push_with_cadence_backoff.sh --print-schedule
#   printf '%s' "<merge output>" | bash .github/scripts/push_with_cadence_backoff.sh --classify-merge-error
#
# Env:
#   PUSH_MAX_ATTEMPTS        default 4
#   PUSH_BACKOFF_SCHEDULE    default "20 60 150" (one wait per retry)
#   PUSH_JITTER_PCT          default 30 (percent, applied upward only:
#                            delay = base + [0, +PCT])
#   PUSH_POST_MERGE_HOOK     optional script run after every merge, pre-push
#                            (sees PUSH_PRE_MERGE_HEAD, the commit this attempt
#                            started from, so it can restore a whole file the
#                            line-based merge hybridised)
#   PUSH_BRANCH / SAFE_PUSH_BRANCH / GITHUB_REF_NAME  branch, default main
#   TOKEN_FOR_PUSH / GH_PAT  only used to redact output
#   GIT_PULL_TIMEOUT         default 120 s per merge
#   GIT_NET_TIMEOUT          default 120 s per push
#   GITHUB_STEP_SUMMARY      when set (GitHub Actions), the counters are
#                            appended there as a markdown table
#   PUSH_STATS_FILE          optional path to also write the counters as JSON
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

# A merge that dies in git's partial-clone machinery (checkout uses
# `filter: blob:none`) is NOT a competing writer: it never reaches `git push`.
# Naming the class separately stops the next investigation from hunting a cron
# to offset. Classes:
#   partial-clone-promisor — `could not fetch <obj> from promisor remote` /
#                            `remote error: upload-pack: not our ref <sha>`
#   local-changes          — the tree was not clean enough for `git pull`
#   merge-conflict         — anything else (content conflict, network, ...)
_classify_merge_error() {
  local text
  text=$(cat)
  if printf '%s' "$text" | grep -qiE 'from promisor remote|upload-pack: not our ref'; then
    echo partial-clone-promisor
  elif printf '%s' "$text" | grep -qiE 'refusing to merge unrelated histories'; then
    echo unrelated-histories
  elif printf '%s' "$text" | grep -qiE 'would be overwritten by merge|Your local changes|not possible to fast-forward|Please commit your changes'; then
    echo local-changes
  else
    echo merge-conflict
  fi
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

# ---------------------------------------------------------------------------
# Evidence counters
#
# _STATS_COMPETITORS holds one line per rejected push:
#   <sha>\t<author>\t<subject>
# Plain strings (not associative arrays) so this keeps working on bash 3.2.
# ---------------------------------------------------------------------------
_STATS_ATTEMPTS=0
_STATS_PUSH_REJECTIONS=0
_STATS_MERGE_FAILURES=0
_STATS_COMPETITORS=""
_STATS_COMPETITOR_DETAIL=""
_STATS_CAUSE_PARTIAL_CLONE=0
_STATS_CAUSE_LOCAL_CHANGES=0
_STATS_CAUSE_MERGE_CONFLICT=0
_STATS_CAUSE_UNRELATED=0

_bump_merge_cause() {
  case "$1" in
    partial-clone-promisor) _STATS_CAUSE_PARTIAL_CLONE=$(( _STATS_CAUSE_PARTIAL_CLONE + 1 )) ;;
    local-changes)          _STATS_CAUSE_LOCAL_CHANGES=$(( _STATS_CAUSE_LOCAL_CHANGES + 1 )) ;;
    unrelated-histories)    _STATS_CAUSE_UNRELATED=$(( _STATS_CAUSE_UNRELATED + 1 )) ;;
    *)                      _STATS_CAUSE_MERGE_CONFLICT=$(( _STATS_CAUSE_MERGE_CONFLICT + 1 )) ;;
  esac
}

_record_competitor() {
  local sha=${1:-unknown} author=${2:-unknown} subject=${3:-unknown}
  _STATS_COMPETITORS="${_STATS_COMPETITORS}${sha}"$'\t'"${author}"$'\t'"${subject}"$'\n'
  _STATS_COMPETITOR_DETAIL="${_STATS_COMPETITOR_DETAIL}${sha} by ${author}: ${subject}"$'\n'
}

# Resolve the commit that beat our push into COMPETING_SHA / COMPETING_AUTHOR /
# COMPETING_SUBJECT. Prefers the sha git named in the rejection hint (it is the
# exact tip that held the ref) and only fetches when that object is not local.
# The fetch is what the next attempt would do anyway, so it costs no extra
# round-trip — it just happens before the sleep instead of after it.
COMPETING_SHA=""
COMPETING_AUTHOR=""
COMPETING_SUBJECT=""
_resolve_competing_tip() {
  local push_output=$1 hint sha line
  COMPETING_SHA=""
  COMPETING_AUTHOR=""
  COMPETING_SUBJECT=""

  # `cannot lock ref 'refs/heads/main': is at <actual> but expected <base>`
  hint=$(printf '%s\n' "$push_output" \
    | grep -oE 'is at [0-9a-f]{7,40} but expected' \
    | awk '{print $3}' | head -1 || true)

  sha=""
  if [ -n "$hint" ] && git cat-file -e "${hint}^{commit}" 2>/dev/null; then
    sha=$hint
  fi
  if [ -z "$sha" ]; then
    # The competing tip is normally not in this clone yet; fetch it. Bounded by
    # GIT_NET_TIMEOUT and never fatal: a failed fetch degrades to "sha only".
    _run_git_with_timeout "$GIT_NET_TIMEOUT" fetch --quiet --no-tags \
      --no-recurse-submodules origin "$BRANCH" >/dev/null 2>&1 || true
    sha=$(git rev-parse --verify "origin/${BRANCH}" 2>/dev/null || true)
    if [ -z "$sha" ] && [ -n "$hint" ] && git cat-file -e "${hint}^{commit}" 2>/dev/null; then
      sha=$hint
    fi
    [ -z "$sha" ] && sha=$hint
  fi
  [ -z "$sha" ] && return 1

  COMPETING_SHA=$sha
  line=$(git log -1 --format='%an'$'\t''%s' "$sha" 2>/dev/null || true)
  if [ -n "$line" ]; then
    COMPETING_AUTHOR=${line%%$'\t'*}
    COMPETING_SUBJECT=${line#*$'\t'}
  fi
  return 0
}

# A one-line, log-sized description of the competitor for the retry line.
_competitor_phrase() {
  if [ -z "$COMPETING_SHA" ]; then
    printf 'against an unnamed competing commit'
  elif [ -n "$COMPETING_AUTHOR" ]; then
    printf 'against %s by %s: %s' "${COMPETING_SHA:0:10}" "$COMPETING_AUTHOR" "$COMPETING_SUBJECT"
  else
    printf 'against %s (author not resolvable in this clone)' "${COMPETING_SHA:0:10}"
  fi
}

_publish_stats() {
  local rc=$1 outcome pairs n a a_json json authors_txt cause_txt stats_file
  if [ "$rc" -eq 0 ]; then outcome=success; else outcome=failure; fi

  pairs=""
  if [ -n "$_STATS_COMPETITORS" ]; then
    pairs=$(printf '%s' "$_STATS_COMPETITORS" \
      | awk -F'\t' 'NF>=2 && $2!="" {c[$2]++} END {for (x in c) print c[x] "\t" x}' \
      | sort -k2 || true)
  fi
  json=""
  authors_txt=""
  while IFS=$'\t' read -r n a; do
    [ -z "${a:-}" ] && continue
    a_json=$(printf '%s' "$a" | tr -d '"\\')
    json="${json}${json:+,}\"${a_json}\":${n}"
    authors_txt="${authors_txt}${authors_txt:+, }${a} (${n})"
  done <<< "$pairs"
  [ -z "$authors_txt" ] && authors_txt="none"

  cause_txt="partial-clone-promisor: ${_STATS_CAUSE_PARTIAL_CLONE}, local-changes: ${_STATS_CAUSE_LOCAL_CHANGES}, merge-conflict: ${_STATS_CAUSE_MERGE_CONFLICT}"

  {
    echo ""
    echo "Push backoff summary: attempts=${_STATS_ATTEMPTS}/${MAX_ATTEMPTS} push_collisions=${_STATS_PUSH_REJECTIONS} merge_failures=${_STATS_MERGE_FAILURES} outcome=${outcome}"
    echo "collisions_by_author: ${authors_txt}"
    echo "PUSH_BACKOFF_STATS {\"push_attempts\":${_STATS_ATTEMPTS},\"max_attempts\":${MAX_ATTEMPTS},\"push_collisions\":${_STATS_PUSH_REJECTIONS},\"collisions_by_author\":{${json}},\"merge_failures\":${_STATS_MERGE_FAILURES},\"merge_failure_causes\":{\"partial-clone-promisor\":${_STATS_CAUSE_PARTIAL_CLONE},\"local-changes\":${_STATS_CAUSE_LOCAL_CHANGES},\"merge-conflict\":${_STATS_CAUSE_MERGE_CONFLICT},\"unrelated-histories\":${_STATS_CAUSE_UNRELATED}},\"outcome\":\"${outcome}\"}"
  } 2>/dev/null || true

  if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
    {
      echo ""
      echo "### Push cadence backoff"
      echo ""
      echo "| metric | value |"
      echo "| --- | --- |"
      echo "| push_attempts | ${_STATS_ATTEMPTS}/${MAX_ATTEMPTS} |"
      echo "| push_collisions | ${_STATS_PUSH_REJECTIONS} |"
      echo "| collisions_by_author | ${authors_txt} |"
      echo "| merge_failures | ${_STATS_MERGE_FAILURES} (${cause_txt}) |"
      echo "| outcome | ${outcome} |"
      if [ -n "$_STATS_COMPETITOR_DETAIL" ]; then
        echo ""
        echo "Competing commits:"
        printf '%s' "$_STATS_COMPETITOR_DETAIL" | sed '/^$/d; s/^/- /'
      fi
    } >> "$GITHUB_STEP_SUMMARY" 2>/dev/null || true
  fi

  stats_file="${PUSH_STATS_FILE:-}"
  if [ -n "$stats_file" ]; then
    printf '{"push_attempts":%s,"push_collisions":%s,"collisions_by_author":{%s},"merge_failures":%s,"outcome":"%s"}\n' \
      "$_STATS_ATTEMPTS" "$_STATS_PUSH_REJECTIONS" "$json" "$_STATS_MERGE_FAILURES" "$outcome" \
      > "$stats_file" 2>/dev/null || true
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
    if [ -n "$who" ]; then
      _record_competitor "${tip:0:10}" \
        "$(git log -1 --format='%an' "$tip" 2>/dev/null || echo unknown)" \
        "$(git log -1 --format='%s' "$tip" 2>/dev/null || echo unknown)"
    fi
  fi
  echo "  The competing commit subject above names the workflow that held the lock."
  echo "  Nothing was published; refusing to exit 0."
  exit 1
}

# --- partial-clone promisor recovery ----------------------------------------
# A promisor gap is not a competitor and is not retryable as written: the object
# git needs to compute a merge base is gone from the remote (`upload-pack: not
# our ref <sha>` paired with `could not fetch <sha> from promisor remote`), so
# every attempt re-issues the same impossible fetch and the payload never lands.
# Production case: audit-dashboard run 48269989336, 2026-12-09T11:38:46Z —
# "Commit updated data" failed and 41 downstream steps were skipped, leaving the
# live site on stale data even though the payload had been built successfully.
#
# A depth-1 fetch never walks history, so it needs no missing object. Merging
# FETCH_HEAD still records the live tip as a parent, so the push stays a
# fast-forward; blobs for files we touch are already in the working tree.
#
# 2026-12-24 (audit-dashboard run 51544217504, 08:19Z): depth 1 is not always
# enough. The fetch writes a shallow boundary at the tip, so `git merge-base
# HEAD FETCH_HEAD` is searched only within that single commit and finds nothing
# even though HEAD's own history is complete and shares ancestors with main —
# the log showed `depth-1 fallback: no common ancestor found`, the next attempt
# then classified the same condition as `unrelated-histories` and failed fast,
# so the payload was never published. Deepening walks the tip's parents (commit
# objects only, no blobs, so the filter=blob:none clone stays small) until a
# real merge base appears. The fail-closed rule is unchanged: no merge base,
# no merge.
_shallow_merge_fallback() {
  local out rc depth
  echo "promisor gap: retrying the merge with a depth-1 fetch (no history walk)"
  out=$(_run_git_with_timeout "$GIT_NET_TIMEOUT" fetch --quiet --no-tags \
    --no-recurse-submodules --depth=1 origin "$BRANCH" 2>&1)
  rc=$?
  if [ "$rc" -ne 0 ]; then
    printf '%s\n' "$out" | _sanitize
    echo "::warning::depth-1 fetch failed too; this promisor gap is not recoverable in this clone"
    return 1
  fi
  # Same refusal as the retry loop: with no common ancestor, -X ours would keep
  # this job's old copies of every shared file. (Review of #2565, 2026-12-22.)
  if ! git merge-base HEAD FETCH_HEAD >/dev/null 2>&1; then
    # The shallow boundary hides the ancestor. Deepen the tip's side only.
    for depth in 50 250 1000; do
      echo "   no merge base within the depth-1 boundary; deepening origin/${BRANCH} by ${depth} commits"
      out=$(_run_git_with_timeout "$GIT_NET_TIMEOUT" fetch --quiet --no-tags \
        --no-recurse-submodules --deepen="$depth" origin "$BRANCH" 2>&1)
      rc=$?
      if [ "$rc" -ne 0 ]; then
        printf '%s\n' "$out" | _sanitize
        echo "::warning::deepen=${depth} fetch failed; this promisor gap is not recoverable in this clone"
        return 1
      fi
      if git merge-base HEAD FETCH_HEAD >/dev/null 2>&1; then
        echo "   merge base found after deepening by ${depth} commits"
        break
      fi
    done
  fi
  if ! git merge-base HEAD FETCH_HEAD >/dev/null 2>&1; then
    echo "::warning::fallback: no common ancestor found between HEAD and FETCH_HEAD after deepening; not merging"
    return 1
  fi
  out=$(_run_git_with_timeout "$GIT_PULL_TIMEOUT" merge --no-edit -X ours FETCH_HEAD 2>&1)
  rc=$?
  if [ "$rc" -ne 0 ]; then
    printf '%s\n' "$out" | _sanitize
    git merge --abort >/dev/null 2>&1 || true
    echo "::warning::depth-1 merge failed; falling back to the normal retry schedule"
    return 1
  fi
  return 0
}

if [ "${1:-}" = "--print-schedule" ]; then
  for i in "${!_SCHEDULE[@]}"; do
    _jittered_delay "${_SCHEDULE[$i]}"
    echo "retry[$((i + 1))] base=${_SCHEDULE[$i]}s delay=${JITTERED}s"
  done
  exit 0
fi

if [ "${1:-}" = "--classify-merge-error" ]; then
  _classify_merge_error
  exit 0
fi

# Counters are published on every exit path (success, auth/permanent fail-fast,
# exhaustion) so a run's step summary always states whether it collided.
trap '_publish_stats $?' EXIT

attempt=1
while [ "$attempt" -le "$MAX_ATTEMPTS" ]; do
  _STATS_ATTEMPTS=$attempt
  echo "Push attempt ${attempt}/${MAX_ATTEMPTS}: re-fetching and re-merging origin/${BRANCH}..."

  # The hook runs after a LINE-BASED merge (-X ours resolves hunk by hunk, so a
  # generated JSON can end up with two rows for one key when the two sides'
  # insertions do not overlap). Hand it the commit this attempt started from so
  # it can restore an authoritative whole file instead of failing the push.
  PUSH_PRE_MERGE_HEAD=$(git rev-parse HEAD 2>/dev/null || true)
  export PUSH_PRE_MERGE_HEAD

  # 2026-12-22: refuse to JOIN UNRELATED HISTORIES. --allow-unrelated-histories plus
  # -X ours lets a stale checkout merge a branch with no shared ancestor: with no
  # merge base git cannot see that only one side changed a file, so "ours" wins for
  # every file both sides hold and a job's OLD copies replace newer files on main.
  # Measured: that is how seven merged fixes were silently set back (merge
  # 2e2d7bb9913), reproduced in throwaway repos (same parents: shared history keeps
  # the fix, no shared history loses it). A retry cannot create a merge base, so
  # this fails fast instead of burning attempts.
  merge_output=""
  merge_rc=0
  if _run_git_with_timeout "$GIT_NET_TIMEOUT" fetch --quiet --no-tags origin "$BRANCH" >/dev/null 2>&1 \
     && ! git merge-base HEAD FETCH_HEAD >/dev/null 2>&1; then
    merge_rc=1
    merge_output="fatal: refusing to merge unrelated histories (no common ancestor found between HEAD and origin/${BRANCH}, or the history is not available locally); a stale checkout must not overwrite newer files on the branch"
  else
  merge_output=$(_run_git_with_timeout "$GIT_PULL_TIMEOUT" pull \
    --no-rebase --no-recurse-submodules --allow-unrelated-histories \
    -X ours --no-edit origin "$BRANCH" 2>&1)
  merge_rc=$?
  fi
  printf '%s\n' "$merge_output" | _sanitize

  merge_class=""
  merge_detail=""
  if [ "$merge_rc" -ne 0 ]; then
    git merge --abort >/dev/null 2>&1 || true
    _all_output="${_all_output}${merge_output}"$'\n'
    merge_class=$(_classify_merge_error <<< "$merge_output")
    merge_detail=$(printf '%s\n' "$merge_output" | grep -m1 -E 'fatal:|error:' | cut -c1-160 || true)
    # A promisor gap is recoverable in-place; every other merge failure is not.
    # Retrying it unchanged just re-issues the impossible fetch four times.
    if [ "$merge_class" = "partial-clone-promisor" ] && _shallow_merge_fallback; then
      echo "Recovered from the promisor gap on attempt ${attempt}: merged origin/${BRANCH} via a depth-1 fetch"
      merge_rc=0
      merge_class=""
      merge_detail=""
    else
      _STATS_MERGE_FAILURES=$(( _STATS_MERGE_FAILURES + 1 ))
      _bump_merge_cause "$merge_class"
      echo "::warning::merge with origin/${BRANCH} failed on attempt ${attempt} (${merge_class})"
    fi
  fi

  if [ "$merge_rc" -eq 0 ]; then
    if [ -n "$POST_MERGE_HOOK" ]; then
      _hook_rc=0
      bash "$POST_MERGE_HOOK" "$attempt" || _hook_rc=$?
      if [ "$_hook_rc" -ne 0 ]; then
        echo "::error::post-merge gate failed on attempt ${attempt}; refusing to push an unverified payload"
        # Propagate the gate's own exit code. 3 means the gate REFUSED the payload
        # (a verification verdict, e.g. two contradictory rows), which is not a
        # transport failure: callers use it to avoid publishing what the gate just
        # rejected. Everything else keeps the previous exit 1.
        exit "$_hook_rc"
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

    # Rejected: name the commit that actually holds the ref, on every retry —
    # not only on exhaustion. This is the evidence the earlier version threw
    # away, and it is what makes a diffuse race diagnosable.
    _STATS_PUSH_REJECTIONS=$(( _STATS_PUSH_REJECTIONS + 1 ))
    _resolve_competing_tip "$push_output" || true
    if [ -n "$COMPETING_SHA" ]; then
      _record_competitor "${COMPETING_SHA:0:10}" "${COMPETING_AUTHOR:-unknown}" "${COMPETING_SUBJECT:-unknown}"
    else
      _record_competitor "unknown" "unknown" "unresolved competing tip"
    fi
  fi

  if [ "$merge_class" = "unrelated-histories" ]; then
    echo "::error title=unrelated-histories::origin/${BRANCH} shares no ancestor with this checkout; refusing to merge (it would overwrite newer files with this job's old copies). Retry cannot fix this - re-clone the workspace."
    break
  fi
  if [ "$attempt" -lt "$MAX_ATTEMPTS" ]; then
    schedule_index=$(( attempt - 1 ))
    [ "$schedule_index" -gt "$_LAST_INDEX" ] && schedule_index=$_LAST_INDEX
    base=${_SCHEDULE[$schedule_index]}
    _jittered_delay "$base"
    if [ -n "$merge_class" ]; then
      echo "Push attempt ${attempt} failed, merging origin/${BRANCH} (${merge_class}${merge_detail:+: ${merge_detail}}), retrying in ${JITTERED}s (base ${base}s, jitter +0..+${JITTER_PCT}%)..."
    else
      echo "Push attempt ${attempt} failed $(_competitor_phrase), retrying in ${JITTERED}s (base ${base}s, jitter +0..+${JITTER_PCT}%)..."
    fi
    sleep "$JITTERED"
  fi

  attempt=$(( attempt + 1 ))
done

_report_failure
