# Round 7 — Parallel Verification & Artifacts (2026-12-05)

Fleet deleg_ef42d57f (4 children, all completed). Parent-verified results:

## 1. buffy-bench — VERIFIED
- AIModelBenchmarks main: `bench_results.html` **contains** the Overall Effective Score table (`id="effective"`) + Linux Strata gap-fill. Independently confirmed by parent fetch of raw main file.
- findtorontoevents_antigravity.ca PR #1485 (same-named branch) merged but only touched docs/reports — no bench HTML/generator.
- ServiceNow_Learning_... and BESTIEJOB: no trace.

## 2. pred-tracking — STAND UP
- `docs/strategy_hub/predictions/class_predictions_tracker.json`: 10 classes, 8 signals, 10 falsifier rubrics, live yfinance baselines (10/10 fetched, parent-probed genuine).
- `verify_tracker.py` — stdlib checker; horizon 2026-12-05 → 2026-12-10.
- NOTE: live baselines differ from outlook md levels (SPY 728.08 live vs 739.63 signal; BTC 43.5K vs ~94K; DOGE 0.0436 vs 0.0577). Annotated in tracker; verification uses live T0 baselines. Some falsifiers already breached at T0 (SPY < 734.94 stop) → those classes are FALSIFIED from the start; that itself is the honest finding.

## 3. ingest-variants — STAGED (trades pending engine re-run)
- Two KEEP variants built as strategy-record/v1 submissions:
  - COMMODITY-GOLD-SILVER-Z60-MR-V1 (z60_1.5_30d, n=38 t=1.86)
  - GOLD_SILVER_RATIO_MR-V5 (original GS MR, n=76 t=1.51)
- Trade arrays NOT filled: parent attempt to regenerate from GLD/SLV pkl and GC=F/SI=F futures did not reproduce hunt n/t (different engine params). No fabricated trades. Submissions carry `trades_present:false` + note. Blocked on sweep-engine re-run before hub regen; do NOT ingest as-is.

## 4. data-reconcile — LISTS READY
- `backfill_ids.json` (91), `mark_suspect_ids.json` (140), `verify_ids.json` (188), `detail.json` (279 ids) + `*_by_source.json` mapping each id to its source submission file.
- Backfill 91 across 9 submission files; mark_suspect 140 across 30 files; verify 188 across 34 files. Nominal md counts 91/143/217; CSV-derived exact counts authoritative.
