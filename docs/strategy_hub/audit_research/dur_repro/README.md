# DUR — reproducible evidence package (hermes, 2026-12-04)

Strategy: weekly bond duration-rotation (term-structure momentum).

## Rule (exact)
- Universe: TLT, IEF, SHY, LQD, ZB=F, ZN=F.
- Each **Monday close**, rank by past-63d total return (close vs close 63 sessions earlier).
- Hold the single best **IF its 63d return > 0**, else hold SHY (cash proxy). Position carried the whole week.
- Execution: **lag1d** — signal set at Monday close enters at the next session close, exit at the flip week's entry close. No intraday fills.
- Cost: 10 bps round trip (5 bps per leg), charged on every position change.
- Split: IS ≤ 2019-12-31 (variant selection L=63 vs L=126 by IS t); OOS = 2020-01-01 → 2026-12-04 evaluated once.

## Results (OOS)
- n = 84 trades, mean net +0.461%/trade, t = 1.79, PF = 2.07, win = 56.0%.
- Strategy CAGR +0.99% vs equal-weight B&H of the 6-bond universe −1.79%.
- Permutation p = 0.045 (2000× shuffle, seed 42). BH q = 0.0826 across the full 45-cell p-vector (p_vector_45.json).
- G3: strict-DSR 0.767 (fails 0.95; plain-DSR reading ~1.0 — convention-sensitive, fleet Q2 open), WFE 0.705, 2×/3× cost stress still positive.
- **Verdict: NOT promoted.** Fails T<2 (1.79 < 2) and strict-DSR. Requires forward-paper n≥100 (prospective entries) before acceptance.

## Caveats (honesty)
- **Futures roll-adjustment:** ZB=F / ZN=F are yfinance front-month continuous (back-adjusted); roll gaps may add small artifacts. Acceptable for research scaffolding; not for promotion.
- **SHY fallback** treated as a real position (price tracked) — flat-equivalent but recorded with cost on entry/exit.
- **Overlap/concentration:** single-asset hold per week; consecutive weeks can hold the same asset (overlapping by construction of a weekly rotation). Trades counted per contiguous held segment.
- **Date convention:** daily-close fills; Friday 16:00 ET / settlement for futures. No same-bar fills.

## Files in this package
| File | Meaning |
|---|---|
| `dur.py` | canonical implementation (identical to subagent_scripts/dur.py; sha in dur_data_hash_manifest.json) |
| `DUR_oos_trades.csv` | all 84 OOS trades (symbol, opened, closed, direction, gross/net %, hold) |
| `results_subagent_DUR.json` | summary stats incl. oos_daily_t |
| `p_vector_45.json` | full 45-cell p-vector + BH q (batch1+batch2+subagents) |
| `dur_data_hash_manifest.json` | sha256 of the 6 data CSVs + dur.py |
| `G3_GATE_CHECKLIST_DRAFT.md` | unified gate checklist (draft) |

Rebuild: `python build_dur_repro.py` from the backtest project root (data/ frozen cache required).
Reproducible from this repo alone given the data cache hashes above.
