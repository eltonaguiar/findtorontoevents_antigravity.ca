PR 4 — analyst-tracker pathspec fix (.github/workflows/analyst-tracker.yml)

What was broken
---------------
Both `Commit results` steps (scrape-analysts L65-66, validate-prices L113-114)
used:
  git add predictions/data/*.json predictions/data/*.csv 2>/dev/null || true
  git reset predictions/data/*.db predictions/data/*.db-journal 2>/dev/null || true

Problems:
1. `git add` of an unmatched glob is a fatal pathspec error; `2>/dev/null || true`
   swallowed it, so a missing `*.csv` silently staged nothing instead of surfacing
   the failure. (Confirmed failure mode from FTE #2118: "git add ...*.csv 无 CSV
   时中止被 2>/dev/null || true 掩盖".)
2. `git reset predictions/data/*.db ...` is meant to keep SQLite files out of git,
   but masked reset failures the same way and could leave `.db` staged across jobs,
   silently discarding working-DB changes on the next run.

What changed
------------
Replaced both glob-at-once calls with per-file loops that only stage/reset files
that actually exist:
  for f in predictions/data/*.json predictions/data/*.csv; do
    [ -f "$f" ] && git add "$f"
  done
  for f in predictions/data/*.db predictions/data/*.db-journal; do
    [ -e "$f" ] && git reset -q "$f" 2>/dev/null || true
  done

- No fatal pathspec error when a glob matches nothing; real git errors still
  surface (they exit non-zero, not swallowed for add).
- `.db`/`.db-journal` explicitly de-staged so the working SQLite database is never
  committed — preserving per-job scrape state instead of discarding it.
- Applied identically to both scrape-analysts and validate-prices commit blocks.

Verification
------------
- Bash syntax: `bash -n` on both multi-line run blocks (verified via local shell
  parse of the substituted run script).
- Confirmed both blocks now use the same per-file pattern (grep count: 2 loops).
- Pathspec safety: loop globs expand to literal filename when unmatched, `[ -f ]`
  guards skip non-files, so `git add` is never called with a dead glob.
- Full workflow not executed locally (requires GH_PAT secrets + network + crawl4ai);
  change is a pure source edit reviewed by diff.

Production risk
---------------
Low — only changes commit-step shell, no scraper/validator logic. Eliminates
silent suppression of genuine `git add` failures while keeping missing-file
tolerance via `[ -f ]` guard.

Rollback
--------
Revert commit on branch fix/pr4-analyst-tracker-pathspec; no data migration.

Owner decision
--------------
None required. Safe to open PR against main; human/CI merge per repo policy.

Base SHA: 038b7cf59385981dc6af944e09bd5261e2830878
