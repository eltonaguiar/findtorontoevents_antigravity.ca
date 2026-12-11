# 2026-12-11 - auto-shutdown-monitor: no pipefail, so every guard was dead code

## What was broken

`.github/workflows/auto-shutdown-monitor.yml` never set `shell:`, so every step
ran under GitHub's default `bash -e {0}`. Bash takes a pipeline's exit status
from the **last** command, and `tail`/`tee` always exit 0. Guards in the job were
therefore unreachable:

1. `python3 tools/backfill_null_pnl.py 2>&1 | tail -5 || echo "::warning ..."`
   - the `||` arm never fires. `backfill_null_pnl.py` has no try/except around
   its connect, so it raises and exits non-zero; the step still reported success.
   Demonstrated: `python3 -c 'raise SystemExit(3)' 2>&1 | tail -5 || echo X`
   under `bash -e` exits **0** and the `X` is never printed.
2. `python3 <<'PYEOF' 2>&1 || true` - the `closed_at` backfill could fail
   (1045, missing table) with the same green result.
3. The monitor step's `::error ... exit 1` HARD_STOP branch (landed separately)
   only runs if `grep` finds HARD_STOP in the report; if
   `auto_shutdown_monitor.py` itself crashes, `tee` truncates the file and the
   step still exits 0. Demonstrated: the crash case exits **0** without
   pipefail and **5** with it.

## What changed

* Job-level `defaults.run.shell: bash -euo pipefail {0}` on **both** jobs
  (`backfill-pnl`, `monitor`). This is the root fix; without it the per-step
  edits below are decorative.
* Backfill step: `|| { echo "::error ..."; exit 1; }`, and the heredoc's
  `|| true` removed.
* The HARD_STOP branch itself was already corrected on `main` before this
  branch; this PR makes it reachable rather than changing it.

## How it was verified

Each `run:` block was extracted from the YAML and executed under
`bash -euo pipefail` with the python invocations stubbed:

* backfill stub `sys.exit(3)` -> rc=1, `::error ... backfill_null_pnl.py failed`
* monitor stub `sys.exit(5)` -> rc=5 (was 0 without pipefail)
* monitor stub printing `HARD_STOP: src=x` -> rc=1, `::error ... HARD_STOP`
* monitor stub printing `all_ok` -> rc=0

YAML parses; both jobs read back `shell: bash -euo pipefail {0}`.

## Impact / rollback

The workflow will now go red when its backfill or monitor genuinely fails.
Single-file revert.

## Related

Same mask class as #2123 / #1966. `scripts/lint_workflow_masking.py` scores
this file 0 (`|| true` / `2>/dev/null` counts are zero here) - a structural
blind spot: a pipeline hiding a non-zero status is invisible to a text counter.
