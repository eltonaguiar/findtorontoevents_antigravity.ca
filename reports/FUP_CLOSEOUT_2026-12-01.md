# FUP closeout — Kilo, 2026-12-01T12:18Z

## Completed with artifacts
- FUP-01/02: quick-forward scorer fixed (forming 1h bar dropped, realized frozen); QLIKE model .9899 vs trailing
  1.0514, straddle 2/10, two runs bit-identical (d4572a10…). research/FUP01_QUICK_FORWARD_RESCORE_2026-12-01.md
- FUP-33: VWAP 4h with mandatory 1-bar lag KILL — n=6,184, mean -16.52 bp, PF .853, both halves negative.
  research/FUP33_VWAP_LAG_2026-12-01.md
- FUP-38/37: forward-ingest exit 3 was HTTP 412 on a cold cache; main now has the warm step. Verified run
  46644154277 success (admissible=1, added=0, duplicates=1) and ledger commit bc25f4c.
- FUP-18: PR #1268 merged; gate-config-emit run 46642944517 success (pushed attempt 1).
- FUP-07: allow_nan isolated from the 100-commit #1259; PR #1272 merged (51362ad), tests 8 passed.
- FUP-05: PBO zero-fill removed; PR #1270 merged (3cf1c38).
- FUP-43: hyrotrader_journal trades=0; account_snapshot is a manual Apr-2026 Hyro reading (equity 4929.34,
  -70.66, high-water 5070.30, last session 2026-04-08). Not a writer crash; do not invent fills.
- FUP-44: audit3 real ledger 362 cells/0 pass, forward gate 66 hypotheses/0 eligible; failure is small n and CIs
  spanning zero, not missing sharpe/sortino fields.
- FUP-48: origin db_freshness generated_at 2026-05-23 vs local 12-01; publish non-fatal.
- FUP-46: E-ANON underperforms B&H (+23.4 vs +29.9 bp). FUP-47: per-class cost table.

## Exact blockers
- FUP-39: real diagnostics are quality_gates.py:6957 ("Pick rejected: no symbol") and :6965 (corrupted row);
  audit_trail/ is not ghcopilot-owned, so the warning patch needs that owner.
- FUP-41: audit3 63609da5 and dashboard_data ed25b59c have artifact:null ("sidecar never committed/overwritten");
  live /audit e346e65f unretrievable; local regen c0942d9e vs e710692c. Needs data owner to re-derive canonical
  rows, publish the file, update the manifest, and add the missing digest-artifact-guard workflow to main.
- FUP-31: no panel-keeper script/process/cron exists in this checkout.
- 9 unlisted paths need a narrow Kilo ownership entry; the shared worktree also has another agent's staged files,
  so they were left untouched.
