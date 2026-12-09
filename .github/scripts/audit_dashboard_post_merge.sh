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
if [ -f audit_dashboard/data/anti_overfit_audit.json ]; then
  # Exit code 3 is the tool's own "REFUSING: two contradictory rows" verdict, not a
  # generic failure. Let it through so the caller can tell a payload refusal from a
  # transport problem (2026-12-09: collapsing it to 1 made the workflow deploy a
  # payload its own gate had just rejected, for 47 minutes).
  python3 tools/apply_dsr_probation_labels.py --apply || exit $?
  python3 tools/apply_dsr_probation_labels.py --check || exit 1
  if ! git diff --quiet -- audit_dashboard/data/anti_overfit_audit.json; then
    git add audit_dashboard/data/anti_overfit_audit.json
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
