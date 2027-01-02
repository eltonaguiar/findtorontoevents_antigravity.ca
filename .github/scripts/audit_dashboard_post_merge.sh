#!/usr/bin/env bash
# audit_dashboard_post_merge.sh — post-merge gate for audit-dashboard.yml's
# "Commit updated data" step.
#
# push_with_cadence_backoff.sh runs this after every `git pull`/merge and
# before every push attempt. A line-based three-way merge (-X ours) can
# hybridise generated JSON, so the payload must be re-verified after each
# merge, not only before the first one. Any failure here aborts the push: the
# old inline loop treated these gates as fatal with `|| exit 1`.
#
# Usage: bash .github/scripts/audit_dashboard_post_merge.sh [attempt]
set -uo pipefail

attempt="${1:-?}"

# Safety check: conflict markers in generated files (belt-and-suspenders)
if grep -rq '<<<<<<' audit_dashboard/index.html; then
  echo "Conflict markers found in index.html after merge — regenerating"
  # Must not swallow generator failure (S0): a green push with conflict
  # markers still in HTML is worse than failing this attempt and retrying.
  python -m audit_trail.dashboard_generator 2>&1
  # dashboard_data.json / dashboard_payload.json intentionally NOT
  # re-added here — see the repo-bloat note in the PHASE 1 git-add loop.
  # They are .gitignored and FTP-deployed, not committed.
  git add audit_dashboard/index.html || true
  bash .github/scripts/assert_no_conflict_markers.sh || exit 1
  git commit --amend --no-edit
fi

# The pull above is a LINE-BASED three-way merge of generated JSON
# (-X ours, resolved hunk by hunk), so it can hybridise this payload:
# 2026-11-20T20:46 produced 81 rows / 77 labelled from two 80-row sides, one
# strategy emitted twice, four rows stripped of labels they already carried on
# main. The sidecar step far above verified the labels *before* this commit and
# pull, so nothing caught it and the hybrid was pushed. Verify again here, then
# commit the repair as part of this same push.
LABELS_FILE=audit_dashboard/data/anti_overfit_audit.json
if [ -f "$LABELS_FILE" ]; then
  # Exit code 3 is the tool's own "REFUSING: two contradictory rows" verdict, not a
  # generic failure. Let it through so the caller can tell a payload refusal from a
  # transport problem (2026-12-09: collapsing it to 1 made the workflow deploy a
  # payload its own gate had just rejected, for 47 minutes).
  _label_rc=0
  python3 tools/apply_dsr_probation_labels.py --apply || _label_rc=$?
  # Verify as well as re-stamp, and treat BOTH failures as the same class of
  # defect: a line-based merge hybridised the payload.
  #  - exit 3 is the tool's own "REFUSING: two contradictory rows" verdict
  #    (2026-12-09: differing duplicate rows);
  #  - exit 1 from --check is the same hybrid seen as a declared count that no
  #    longer matches its rows. Measured 2026-12-26T06:22Z: the merge kept main's
  #    rows in this run's payload, so `n_strategies_audited=103 but the payload
  #    has 105 rows`, and the run failed here with the deploy-freshness check
  #    right behind it. The old code only repaired the exit-3 shape.
  _check_rc="$_label_rc"
  if [ "$_check_rc" -eq 0 ]; then
    python3 tools/apply_dsr_probation_labels.py --check || _check_rc=$?
  fi
  if [ "$_check_rc" -ne 0 ] && [ -n "${PUSH_PRE_MERGE_HEAD:-}" ] \
     && ! git diff --quiet "$PUSH_PRE_MERGE_HEAD" -- "$LABELS_FILE"; then
    # Hybrid repair (2026-12-09). `git pull -X ours` merges hunk by hunk, so when
    # this run's freshly generated payload and main's copy both carry a row for the
    # same strategy at non-overlapping positions, BOTH rows survive with different
    # metrics and the tool rightly refuses. Observed as claude_ml_moderate_mut
    # (2026-12-09T08:18Z) and ensemble (11:39Z) -- a different key each run, the
    # signature of a merge artefact rather than a generator bug.
    # audit-dashboard is this file's ONLY producer (tools/anti_overfit_audit_sidecar.py
    # runs in the same job), so the pre-merge copy is authoritative: restore it and
    # re-stamp instead of failing the run and leaving the dashboard stale for a
    # whole cron interval.
    echo "merge hybridised ${LABELS_FILE} (label gate rc=${_check_rc}); restoring the pre-merge payload ${PUSH_PRE_MERGE_HEAD}"
    if git checkout "$PUSH_PRE_MERGE_HEAD" -- "$LABELS_FILE" \
       && python3 tools/apply_dsr_probation_labels.py --apply \
       && python3 tools/apply_dsr_probation_labels.py --check; then
      echo "restored the pre-merge payload and re-stamped its labels"
      _check_rc=0
    else
      echo "::error::the pre-merge payload also fails the label gate; refusing to push a payload this run cannot verify"
      exit 3
    fi
  fi
  [ "$_check_rc" -eq 0 ] || exit "$_check_rc"
  # `git checkout <commit> -- <path>` stages the restored copy, so a worktree-only
  # diff misses it; check the index too or the repair never becomes a commit.
  if ! git diff --quiet -- "$LABELS_FILE" \
     || ! git diff --cached --quiet -- "$LABELS_FILE"; then
    git add "$LABELS_FILE"
    git commit -m "chore(audit-dashboard): re-stamp publication labels after merge [skip ci]" || true
  fi
fi

# A line-based merge can hybridise ANY generated artifact, not just the
# labelled one above. Bound the check to the directories this job commits, so
# another bot's payload can never block a clean run.
python3 tools/detect_merge_hybrid.py --rev-range HEAD^..HEAD \
  --under audit_dashboard/data alpha_engine/data audit_trail/data \
          copy_trader_intel/data prediction_market_agents/data \
          ml_gatekeeper/data reports \
  --report audit_dashboard/data/hybrid_gate_report.json || exit 1

# Commit the post-merge entry before the push, so the trail describes THIS run.
# The entry carries no timestamp: a retry that sees the same numbers writes
# identical bytes and this guard creates no commit.
if [ -f audit_dashboard/data/hybrid_gate_report.json ] \
   && ! git diff --quiet -- audit_dashboard/data/hybrid_gate_report.json; then
  git add audit_dashboard/data/hybrid_gate_report.json
  git commit -m "chore(audit-dashboard): hybrid gate report [skip ci]" || true
fi

# Verify publish consistency — still non-fatal for the push loop, but surface a
# visible ::warning instead of silent `|| true` (S0 soft-mask).
if ! python3 .github/scripts/verify_dashboard_publish_consistency.py; then
  echo "::warning title=publish consistency check failed::verify_dashboard_publish_consistency.py exited non-zero; attempt ${attempt} continues but published HTML may disagree with FTP/data"
fi

exit 0
