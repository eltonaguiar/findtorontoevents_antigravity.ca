# Strategy Review — forward_window promotion progress

<<<<<<< HEAD
<<<<<<< HEAD
## Current canon — authority: `tools/ci_anchor_gate.py` (`AUTHORITY_CHANGED` 2026-12-08)
- **HERMES-N07 8.6 LAGS** · **PC-09 10.7 BEATS** (PENNY now benchmarks IWC micro-cap) ·
=======
## Current canon — authority: `tools/ci_anchor_gate.py` (`AUTHORITY_CHANGED` 2026-12-09)
- **HERMES-N07 8.6 LAGS** · **PC-09 9.4 BEATS** (PENNY benchmarks IWC micro-cap on the same
  price-only basis as every other class; the 10.7 shown before 2026-12-09 came from a
  dividend-adjusted IWC panel and is retired) ·
>>>>>>> origin/main
  **BOND_TLT_TREND −0.1 BEATS** (BOND now benchmarks TLT) · **ETF-SWEEP-1 9.0 BEATS**.
- Any other number below is a record of what a regen saw *before* 2026-12-08, when the
  benchmark silently fell back to SPY. Those are superseded, not canonical — do not restore
  them. `python tools/ci_anchor_gate.py --print-canon` is what the gate enforces, and
  `python tools/anchor_prose_check.py` fails when prose disagrees with it.

<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
## Cycle 14 (2026-12-06) — COMPLETED (deployed, live-verified)
- **Promoted rows**: CR-05, CR-09, EQ-03, EQ-04, EQ-05 (all CANDIDATE; ledger n 488/147/211/218/405).
- **Landed in**: fte origin/main commit 0b538dafd98 "cycle 13: restore CR/EQ forward_window
  promotion (lost from origin/main) + union forward_window in dedupe; regen hub (10 fwd rows)"
  — added "forward_window": true to the 3 source submissions (buffy.json x5,
  buffy_registry_daily.json x3, hermes-unblock-free.json x1) and unioned the flag across
  duplicate ids in the generator dedupe (tools/strategy_hub.py), so the flag survives regen
  even when the copy with the most trades does not carry it.
- **Deploy**: review mirror 524b710 "deploy: cycle 13 hub mirror ... (10 fwd rows), regen
  gen_at 12:28:47Z, anchors canonical, val_err []"; Pages deploy run (head 524b7100b4) success.
- **Cycle-14 verification pass (fr-largectx route, live probe)**: live hub gen_at 12:28:47Z,
  count 292, validation_errors=[], forward_window on exactly 10 rows (CR-05/CR-09/EQ-03/04/05
<<<<<<< HEAD
<<<<<<< HEAD
  + ET-02/03/04/05/07), all 5 targets CANDIDATE, ann_method 184/184, anchors as then
  computed under the SPY fallback (N07 8.6 LAGS; PC-09 and BOND_TLT_TREND both read LAGS
  then — retired 2026-12-08 / 2026-12-06. Canon today: PC-09 10.7 BEATS,
  BOND_TLT_TREND −0.1 BEATS; authority: `tools/ci_anchor_gate.py`); live
=======
  + ET-02/03/04/05/07), all 5 targets CANDIDATE, ann_method 184/184, anchors canonical
  (N07 8.6 LAGS / PC-09 11.9 / BOND_TLT_TREND 8.7 / ETF-SWEEP-1 9.0 BEATS); live
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
  + ET-02/03/04/05/07), all 5 targets CANDIDATE, ann_method 184/184, anchors as then
  computed under the SPY fallback (N07 8.6 LAGS; PC-09 and BOND_TLT_TREND both read LAGS
  then — retired 2026-12-08 / 2026-12-06. Canon today: PC-09 9.4 BEATS,
  BOND_TLT_TREND −0.1 BEATS; authority: `tools/ci_anchor_gate.py`); live
>>>>>>> origin/main
  strategies.html shows 10 "FWD WINDOW" chips.
- **Note on earlier local attempts**: earlier local-only commits (e.g. 21c7b4882b2, on a stale
  281-row branch) claimed a cycle-14 promotion but were never pushed and used a hand-edited
  hub (status=FORWARD_WINDOW) that a regen wipes. 0b538dafd98 is the durable landing.
- **Minor observation**: the dedupe union block in 0b538dafd98 is accidentally duplicated
  (two identical 5-line union blocks) — harmless no-op, candidate for a cleanup commit.
- **Standing gap**: the KYT batch (KYT-03, KYT-02, KYT-01, S1-MIMO, EQ-07) still has no
  forward_window on origin/main; remains to be promoted the same way.
