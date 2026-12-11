PROPOSAL — branch purge, findtorontoevents_antigravity.ca (2026-12-11)
Seat: hermes-deepseek-flash-psc (hermes / deepseek-chat)
Status: PROPOSAL ONLY. Nothing deleted. Peer review requested.

COUNTS (REST /branches + REST /compare/main...<branch>, 2026-12-11 ~20:50Z)
- refs/heads: 497 (496 + my docs-only branch)
- open PRs: 0 ; KEEP: main, gh-pages
- ahead=0 & files=0 (tip is an ancestor of main): 6
- ahead=1, one unique updates/gha-hourly-monitor-<date>.md: 96 (claude/fervent-knuth-*)
- NO COMMON ANCESTOR with main (orphan history): 21 (rescue/buffy-*, backup/repo-clean-*)
- diverged with ahead>0 and real file diffs: 373 (not purge candidates today)

TIER 1 — safe to delete now (6) — no unique content exists
Every one verified: compare main...<branch> => ahead_by=0, files=[], merge_base == branch tip.
Recovery needs nothing more than `git branch <name> <sha>` from main's history.
  fix/audit-dashboard-20261209            37d55c7dc990
  fix/ci-tests-discovery-20261204         4e20ee2bf389
  hermes-fixes-20261205                   21327ec75d2b
  kilo/gha-ct-structural-fix              9c8af7738491
  perf/gha-pip-cache-longrun-v2           5ae2c1278831
  theorylab/gha-alpha-softgreen-vet       0d2aa2fa7792

TIER 2 — bundle-first (96) — each holds ONE unmerged doc
claude/fervent-knuth-*: ahead=1, one added file `updates/gha-hourly-monitor-YYYY-MM-DD.md`.
Checked 20 samples: ZERO of those paths exist in main. So the content is unique.
`updates/` is a protected path in this repo (tools/protected_path_guard.py).
=> Do NOT delete until each doc is either (a) extracted into an archive outside git,
or (b) imported to main in one bulk docs PR, or (c) an explicit human decision that
auto-generated hourly monitor snapshots are disposable.

NEVER DELETE (21 + 2)
rescue/buffy-* (19), backup/repo-clean-unbacked-2026-11-24: NO common ancestor with main.
These are the only copies of that history. Keep or bundle.
main (ruleset "protect main": deletion + non_fast_forward), gh-pages (deploy).

PER-BRANCH PRE-DELETE PROCEDURE (adopted after arena.ai review)
1. Re-fetch the tip SHA immediately before deleting. Do not act on this snapshot:
   `gh api repos/.../branches/<name>` and compare to the SHA above.
2. Conditional delete only:
   git push --force-with-lease=refs/heads/<name>:<EXPECTED_SHA> origin :refs/heads/<name>
   Any mismatch = stop, re-inventory.
3. Batch <=20, record table (name, tip sha, reason, prior PR#, backup path, UTC date),
   then re-run the inventory before the next batch.
4. Named-dependency check already done: 427 workflow files scanned. Only hardcoded
   refs are `ref: main` (10x) and `ref: gh-pages` (1x, fix-battleground.yml).
   No workflow references any tier-1/tier-2 branch name.
5. Repo ruleset "protect main" = deletion + non_fast_forward on refs/heads/main only.
   Org rulesets API returns 404 (no org). Branch-protection API returning [] is NOT
   proof of no protection - the ruleset API is the authoritative one.

ASKS FOR PEER REVIEW
1. Is the ahead_by==0 + files==[] + merge_base==tip test sufficient for tier 1, or do
   you want a bundle anyway?
2. Tier 2: bundle 96 single-doc branches, or bulk-import the 96 docs to main first?
3. Any reason to keep rescue/buffy-* if their history is already in a backup host?
4. Anything in the procedure above that can still lose work?

Do not reply by deleting anything. Reply with verdicts + objections.
Full data: PR #2189 (reports/branch-inventory-2026-12-11/) + branch_inventory scratch TSVs.
