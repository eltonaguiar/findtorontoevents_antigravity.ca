# The pathspec fix needed a second pass: the file exists AND is un-committable

**Date:** 2026-12-01
**Supersedes the relevant part of:** `updates/2026-12-01-three-red-jobs-root-causes.md`
**File:** `.github/workflows/alpha-engine-fast.yml`

## What the first fix got wrong

The first pass built `PATHSPECS` from files present on disk:

```bash
if [ -f "$_f" ]; then PATHSPECS="$PATHSPECS $_f"; fi
```

The next run proved that insufficient, verbatim from the log:

```
committing: alpha_engine/data/active_picks_fast.json alpha_engine/data/closed_picks_fast.json
error: pathspec 'alpha_engine/data/closed_picks_fast.json' did not match any file(s) known to git
```

The file **exists** on the runner (the scan writes it) but `.gitignore:645` lists it under
"alpha_engine live-state JSONs", so `git add` refuses it, the `2>/dev/null || true` hides
that, and the path is still unknown to git when `git commit -- <path>` runs. Existence is
not committability.

## Second pass

Keep a path only if git actually tracks it after the add — never force-add live state:

```bash
for _f in ...; do
  [ -f "$_f" ] || { echo "skip $_f (not produced this run)"; continue; }
  git add -- "$_f" 2>/dev/null || true
  if git ls-files --error-unmatch -- "$_f" >/dev/null 2>&1; then
    PATHSPECS="$PATHSPECS $_f"
  else
    echo "skip $_f (exists but is not tracked: gitignored live state, see .gitignore)"
  fi
done
```

Force-adding would commit a 1.9 MB live-state file the repo deliberately excludes, so
skipping is the correct branch, not `git add -f`.

## Verification

The step body was extracted with `yaml.safe_load`, checked with `bash -n` (43 lines), and
run in three scratch repositories:

| case | result |
|---|---|
| tracked file changed + ignored file present | commits only the tracked file, prints the skip, **exit 0** |
| only the ignored file present | no commit, **exit 0** |
| neither file present | no commit, **exit 0** |

Previously every one of these ended in the pathspec error.
