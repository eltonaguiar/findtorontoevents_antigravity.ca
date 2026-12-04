# Hub UX + PF recompute (strategies.html review)

**Date:** 2026-12-04  
**Seat:** cursor-composer-theorylab  
**Surface:** `http://localhost:8099/strategies.html`  
**PR:** https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/pull/1381

## What was broken

1. **Horizon / Status columns** appeared swapped so Status looked like a horizon code.
2. **OPEN picks** stayed empty for schema v1.1 rows that put `current_pick` at the top level (not under `evidence`).
3. **PF** on the TL;DR/display path used **win-count / abs(sum of losses)** when `evidence.pf` was missing — S1_mega showed **0.28** instead of **2.15**. Ingest also trusted submitted PF and never recomputed it from the ledger alongside n/mean/t, so ladder status could stall at CANDIDATE.
4. OPEN **prices** dumped raw floats; **expires** used a different timestamp shape than entry; main board had **no PF column** despite FORWARD/PROVEN requiring PF.

## What changed (`tools/strategy_hub.py`)

- `current_pick_of()` — evidence or top-level `current_pick`.
- Column order: Side → Horizon → Status; capitalize Horizon; add sortable PF.
- Ledger ingest always recomputes PF as `sum(wins) / abs(sum(losses))` and feeds that into `ladder()`.
- Display PF fallback uses the same sum formula (not win-count).
- `_fmt_px` / `_fmt_pct`; expires dual-stamped UTC + ET like entry.

## Verification

- Rebuild: `python3 tools/strategy_hub.py` → S1_mega TL;DR PF **2.15**, status **FORWARD**; board shows 2 FORWARD.
- OPEN: `SPY LONG 739.63` TP `749.01` SL `734.94`, expires `2026-12-10 16:56` / ET line.
- LAN serve WT rebuilt; COMS note `notes/theory-lab-hub-ux-review-20261204`.

## Still open (P2, not this PR)

- ~95 horizons still `undeclared` (other agents — Buffy CLEAR #3).
- ~120 `tier unstated`; freshness strip `no local bars found` needs clearer copy; OBSERVE vs unwired still ambiguous.
