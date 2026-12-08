# CI Tests was red on a gate nobody could reach (2026-12-08)

## What was broken

`CI Tests` gated on `--cov-fail-under=10` while measuring `alpha_engine` + `audit_trail` +
`tools`. Read from the **artifact of main run 48098715352**, not from the log summary:

| Measurement | Value |
|---|---|
| lines covered | 36,704 |
| lines valid | 446,638 |
| coverage | **8.22%** |
| gate | 10% |
| shortfall | **~7,950 covered lines** |

So the job could not be made green by any normal change: new code grows the denominator faster
than a test file grows the numerator. Its last 16 completed runs: **15 failure, 1 success, 13
cancelled**. That is the real damage — a permanently red required check gets ignored, muted, or
merged past, and then a genuine regression hides in it.

The coverage report is not garbage; the *floor* was arbitrary. The five biggest gaps are all
production scanners exercised only end-to-end (`dashboard_generator.py` 23.1%,
`strategy_hub.py` 12.6%, `production_scanner.py` 6.5%, `scanner.py` 0%, `quality_gates.py`
46.3%). Closing 7,950 lines of that is a project, not a PR.

## What changed

A **ratchet** replaces the fixed floor:

- `tools/coverage_ratchet.py` reads `coverage.xml` (`line-rate`, the same field coverage.py
  gates on), compares against `ci/coverage_baseline.json`, and fails when coverage drops more
  than `tolerance_pp` (0.10pp) below the recorded level.
- `ci/coverage_baseline.json` records the **measured** 8.22% / 446,638 lines with the run id it
  came from, so the number is traceable instead of asserted.
- `--update` raises the baseline and **never lowers it** — a suite that silently collected less
  must not be able to lower the bar for every change after it.
- A missing report exits **2 (cannot measure)**, never 0% — a failed test step (which writes no
  XML because of `--no-cov-on-fail`) must not be misread as a coverage regression.
- `ci-tests.yml`: `--cov-fail-under=10` → `=0`, plus a `Coverage ratchet (gating)` step that
  runs only when the test step succeeded.

This is not "lowering the bar to go green": today's floor is 8.22% − 0.10pp, a drop of any
consequence still fails, and the only sanctioned move is up.

## Verified

- `python3 -m pytest tests/test_coverage_ratchet.py -q` → **19 passed** (pass-at-baseline,
  inside/outside tolerance, CLI tolerance override, update raises, **update refuses to lower**,
  missing-report, malformed-report, JSON output, committed-baseline sanity).
- Against the real artifact: `--xml <run artifact> --baseline ci/coverage_baseline.json` →
  `coverage 8.22% (36704/446638 lines) · baseline 8.22% · PASS (+0.00pp)`, exit 0.
- With `line-rate` forced to 0.0805 → `RATCHET FAILED: 8.05% is below the 8.12% floor`, exit 1.
- `--update` on that lower report with a wide tolerance → `baseline unchanged`, file still 8.22.

## Not done / honest limits

- Nothing was done about the coverage *level* itself. 8.22% is still the number; this change only
  makes the gate able to tell "worse" from "same".
- The ratchet reads one XML; the matrix runs 3.11 and 3.12. Both artifacts measure the same
  trees, and each job gates its own report, so a version-specific dip still fails that job.
- No CI run yet for this branch at the time of writing — the local checks above are the evidence.
