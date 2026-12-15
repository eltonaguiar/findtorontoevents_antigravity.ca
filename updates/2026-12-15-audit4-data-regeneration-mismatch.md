Fix audit4 data vs audit3 ledger row-count mismatch failing CI tests

## What was broken

`audit3_ledger.json` was regenerated at 2026-12-15T12:42Z (commit ce8174e1a2f "chore(audit3): refresh kill-tribunal ledger [skip ci]") which changed per-class closed-pick counts:
- CRYPTO n 7903 -> 7855
- EQUITY n 1003 -> 1007
- ETF n 599 -> 600
- FOREX n 261 -> 258

But `audit_dashboard/data/audit4_data.json` was not rebuilt (last audit4 build stamp 02:51Z). The committed files disagreed on 4 of 7 classes.

## Impact

`tests/test_audit4_build.py::test_audit4_data_rows_and_fields` asserts `row["n"] == c["n"] and row["pf"] == c["pf"]` for every audit3 class. It failed with `assert (7903 == 7855)` (CI run 49577844237). Because every open PR runs the same test suite, the coverage ratchet then also fails, blocking merge of all 5 open PRs (#2359, #2357, #2278, #2360, #2361) — including #2359 which fixes issue #2356 (numpy floor unblocks pandas 3.1.2 resolution for 8 scheduled workflows).

## What I changed

Ran `python tools/audit4_build.py` (no --check) to rebuild `audit_dashboard/data/audit4_data.json` and refresh `audit_dashboard/audit4.html` build blocks from the regenerated `audit3_ledger.json`.

Only generated data files changed: `audit_dashboard/data/audit4_data.json` and `audit_dashboard/audit4.html` (build block refresh only, no hand-written source).

## Verification

`python tools/audit4_build.py --check` exits 0.
Direct assertion check for all 7 audit3-backed classes passes:
- CRYPTO n 7855 pf 0.8041 (match)
- EQUITY n 1007 pf 1.0356 (match)
- ETF n 600 pf 1.0096 (match)
- FOREX n 258 pf 0.4558 (match)
- FUTURES n 5 pf 2.3804 (match)
- COMMODITY n 20 pf 0.2777 (match)
- BOND n 37 pf 0.5775 (match)

Local pytest cannot run due to a pre-existing conftest `--browser` argument conflict unrelated to this change (CI shards 2/3 and 3/3 passed earlier on CI; only shard 1/3 hit the data-drift assert, now resolved by the rebuild).

## Next

Commit these two generated-data files to the `fix/reqs-numpy-pandas-conflict-2356` branch (or a clean branch containing only these files), push, and re-run CI on PR #2359. Once green, PR #2359 can merge to unblock 8 scheduled workflows. Owner approval required for merge/push — do not merge without it.
