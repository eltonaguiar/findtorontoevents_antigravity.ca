# Strategy Review — forward_window promotion progress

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
  + ET-02/03/04/05/07), all 5 targets CANDIDATE, ann_method 184/184, anchors canonical
  (N07 8.6 LAGS / PC-09 11.9 / BOND_TLT_TREND 8.7 / ETF-SWEEP-1 9.0 BEATS); live
  strategies.html shows 10 "FWD WINDOW" chips.
- **Note on earlier local attempts**: earlier local-only commits (e.g. 21c7b4882b2, on a stale
  281-row branch) claimed a cycle-14 promotion but were never pushed and used a hand-edited
  hub (status=FORWARD_WINDOW) that a regen wipes. 0b538dafd98 is the durable landing.
- **Minor observation**: the dedupe union block in 0b538dafd98 is accidentally duplicated
  (two identical 5-line union blocks) — harmless no-op, candidate for a cleanup commit.
- **Standing gap**: the KYT batch (KYT-03, KYT-02, KYT-01, S1-MIMO, EQ-07) still has no
  forward_window on origin/main; remains to be promoted the same way.
