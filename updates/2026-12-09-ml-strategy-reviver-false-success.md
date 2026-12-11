# ML Strategy Reviver reported SUCCESS while dropping its picks (2026-12-09)

**Run:** `ml-strategy-reviver.yml` 48417808309 (`revive`), concluded **SUCCESS**.

## What was broken

The "Commit and push" step contained a malformed multi-line `git add`:

```bash
git add -f alpha_engine/data/ml_reviver_picks.json 2>/dev/null || true
        alpha_engine/data/active_picks.json || true
```

The second line is not a continuation of the first: bash executed
`alpha_engine/data/active_picks.json` **as a command**, which failed with

```
/home/runner/work/_temp/xxxx.sh: line 4: alpha_engine/data/active_picks.json: Permission denied
```

`|| true` swallowed that error, so `active_picks.json` was never staged. The
merger had just written 8 picks (`Merged 8 reviver picks into active_picks.json
(total: 80)`), but the commit was empty, `safe_push.sh` printed
`Nothing to push` and exited 0, and the retry loop's last command (`sleep 3`)
made the step green. The 8 picks were lost silently.

Secondary problem: `ml_reviver_merger.py` rewrote `active_picks.json` as a whole
file, so every row another producer had merged in the same hour was overwritten.

## What changed

- `ml_reviver_merger.py` now writes through the sanctioned single-owner store:
  `merge_write(owner="ml_strategy_reviver", incoming=...)`. The store takes a
  file lock, replaces only this producer's slice, and preserves foreign rows.
- The workflow step now stages both files in one explicit `git add -f`, runs
  under `set -euo pipefail`, has no `|| true` / `continue-on-error`, skips the
  commit when nothing is staged, and `exit 1`s (with `::error::`) if
  `safe_push.sh` fails on all 3 attempts.

## Verification

- `yaml.safe_load` parses the workflow; `py_compile` passes the merger.
- Running the merger in a disposable clone: `Merged 8 reviver picks into
  active_picks.json (owner=ml_strategy_reviver, duplicates=0, foreign
  preserved=76, total=84)`.
- No permission error is possible any more: there is no bare path used as a
  command, and a failed `git add` aborts the step under `set -e`.
