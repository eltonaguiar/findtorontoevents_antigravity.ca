# 2026-12-19: DSR-passer stress board - costs-x2, breakeven, MinTRL, WFE

## Why
33 hub rows pass DSR >= 0.95, but DSR alone is a multiple-testing haircut on the
Sharpe, not a survivability check. Before any promotion the remaining gates the
plan named were: PBO, WFE, breakeven cost, capacity, MinTRL, costs-x2.

## What was measured (and where)
Script: `C:\Users\zerou\diag\dsr_passer_stress_board.py`
Board: `C:\Users\zerou\diag\dsr_passer_stress_board.json`
Source: each row's own trade ledger in `docs/strategy_hub/strategies_hub.json`.

Per row, from its own closed trades:

* **costs-x2** - `mean(net) - mean(cost_bps_rt)/100`: the mean net return if the
  round-trip cost doubled. All 33 passers stay positive (worst: HEN-TAC-EQ-RSI2 at
  +0.45 %/trade).
* **breakeven cost** - `(mean(net) + mean(cost)) * 100` bps: the round-trip cost at
  which the edge is exactly zero. Range 65 bp (HEN-TAC-EQ-RSI2) to 1,729 bp
  (FU_MULTI_TREND).
* **MinTRL** - Bailey/Lopez de Prado minimum track-record length at one-sided 95 %,
  with skew/kurtosis correction. All rows with n >= 100 have n well above their
  MinTRL except HEN-TAC-EQ-RSI2 (n=3,331 vs MinTRL 320 - still 10x).
* **WFE** - walk-forward efficiency = mean(second half) / mean(first half) after
  ordering trades by exit time.
* **PBO** - already measured globally: `docs/strategy_hub/pbo_cscv.json`
  (CSCV, 215 configs, 70 splits, PBO = 0.0). Every DSR passer is in that matrix.

## Findings
* No DSR passer is a cost artefact: every one survives 2x cost.
* **WFE is where the passers separate.** Ten CRYPTO rows have WFE < 0.4 - their
  second-half per-trade mean is less than 40 % of the first half, i.e. decaying
  edges: HEN-TAC-CRY-RANGEBRK 0.15, CRYPTO_BB_BREAKOUT 0.17, KYT-03/BBBREAK 0.21,
  KYT-02/DONCH20 0.24, HERMES-N02 0.26, R3-MIMO 0.30, KYT-04/VOLBRK 0.36.
* The most stable rows are EQUITY: HERMES-EQUITY-RSI-PM14-25 (WFE 3.31),
  BRKOUT-TSLA20 (2.90), HRV-EQU-1 (2.59), RSI-LLY14-30 (2.37). Their second half
  is stronger than their first, so they are not just riding a fading regime.
* **Capacity remains NOT MEASURABLE** from hub data: no row carries ADV or
  position sizing, so the price-impact ceiling cannot be computed here. It stays
  open and must not be reported as passed.
* Caveat on WFE: half-split means ignore overlap between concurrent trades and
  are regime-sensitive; they rank stability, they do not prove it.

## Consequence
* HERMES-EQUITY-RSI-PM14-25 remains the cleanest forward candidate (n=269,
  t=6.31, WFE 3.31, MinTRL 18, 2x-cost +1.24 %) and is now registered in
  `state/forward_test/plan.json`.
* The CRYPTO rows with WFE < 0.4 must not be promoted on DSR alone.
* Capacity is the one named gate with no measurement - an owner with position
  sizing / ADV data must supply it.
