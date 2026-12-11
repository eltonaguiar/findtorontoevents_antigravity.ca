# Analyst-tracker #2118: persist sqlite DB + wire stub guard (2026-12-11)

## What was broken
Issue #2118: the `analyst-tracker` workflow was green but published empty
leaderboards. Root causes (from the issue + verification):
1. **sqlite state reset every run** — both the `scrape-analysts` and
   `validate-prices` jobs ran `git reset predictions/data/*.db ... || true`,
   so `predictions/data/predictions.db` was never committed and every run
   started fresh → empty exports.
2. **`git add` aborted on a missing glob** — `git add predictions/data/*.json
   predictions/data/*.csv` aborts the whole command when the `*.csv` glob
   matches nothing, and the `|| true` swallowed the failure. *(This was
   already fixed on main via `shopt -s nullglob` + an array before this
   branch.)*
3. **No stub-equality guard** — an empty/zeroed export stayed green.
   `predictions/check_export_stubs.py` existed but was never wired into the
   workflow.
4. Scrapling fetcher dep (`scrapling[fetchers]`) — already fixed on main.

## What this branch changes
- `.gitignore`: add `!predictions/data/predictions.db` so the DB can be
  committed (previously matched by a broad `*.db` ignore).
- `.github/workflows/analyst-tracker.yml`:
  - In BOTH `Commit results` steps, replace the `git reset predictions/data/*.db ...`
    with `git add -f predictions/data/predictions.db ...` so the DB persists.
  - In `validate-prices`, add a **"Guard against empty/stub exports"** step
    (`cd predictions && python check_export_stubs.py`) right after JSON
    export and before commit, so an empty leaderboard fails the run instead
    of staying green.

## How it was verified
- `python -m py_compile predictions/check_export_stubs.py` passes.
- `.gitignore` / workflow edits reviewed by full-file read after edit.
- Branch is `fix/analyst-tracker-2118`, contains only files touched by this
  fix (verified via `git diff origin/main --stat`).

## Notes
- The guidance in `predictions/check_export_stubs.py` treats **missing**
  export files as OK; only files present but empty/stub fail. This keeps the
  guard focused on the actual "green but empty" failure mode.
