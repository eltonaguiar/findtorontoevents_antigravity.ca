# 2026-12-11 - the analyst-tracker commit step succeeded while staging nothing

## What was broken

Both jobs in `.github/workflows/analyst-tracker.yml` staged their artefacts with:

```bash
git add predictions/data/*.json predictions/data/*.csv 2>/dev/null || true
```

`predictions/data/` contains no `.csv`. An unmatched pathspec is a **fatal** error for `git add` - it does not add the paths
that did match and skip the rest, it aborts the entire command. `2>/dev/null` hid the message and `|| true` hid the exit code,
so the step reported success with an **empty index**, `git diff --staged --quiet` then said "nothing to commit", and the
published `analyst_leaderboard.json` stayed the 124-byte stub it was in March.

Reproduced in a scratch repo with the same shell options GitHub uses for `run:` blocks (`bash -eo pipefail`):

```
# OLD line, one .json present, no .csv
$ bash -c 'set -euo pipefail; git add predictions/data/*.json predictions/data/*.csv 2>/dev/null || true; ...'
OLD_STEP_SUCCEEDED
-- index --            <- empty: the JSON was never staged, and the step exited 0
```

## What changed

```bash
shopt -s nullglob
files=(predictions/data/*.json predictions/data/*.csv)
if [ ${#files[@]} -eq 0 ]; then
  echo "::warning title=analyst-tracker::no json/csv artefacts in predictions/data to stage"
else
  git add -- "${files[@]}"
  echo "staged ${#files[@]} artefact(s): ${files[*]}"
fi
```

`nullglob` makes an unmatched pattern expand to nothing instead of staying literal; the array then contains only files that
exist. `git add` is no longer wrapped in `|| true`, so a genuine staging failure fails the step - which is the point.

## Verified

| case | before | after |
|---|---|---|
| `.json` present, no `.csv` | exit 0, **index empty** | exit 0, `staged 1`, index lists `predictions/data/analyst_leaderboard.json` |
| no artefacts at all | exit 0, index empty, silent | exit 0, `::warning ... no json/csv artefacts`, index empty |
| `git add` genuinely fails | exit 0, swallowed | step fails (`-e` with no `|| true`) |

The `git reset predictions/data/*.db` line is kept: the `.db` must stay out of the index, and that is its job. It still carries
`|| true`, which is correct - a reset that matches nothing is not an error worth failing on.

## Not fixed here
This makes the *staging* honest. It does not persist the sqlite database: the same workflow runs `git reset` on
`predictions/data/*.db`, so every job starts empty and the validation job cannot see the scrape job's state. Whether state
should live in a committed DB, an artifact, or MySQL is an owner decision - this change deliberately does not prejudge it, but
after it lands a run that stages nothing will at least say so.
