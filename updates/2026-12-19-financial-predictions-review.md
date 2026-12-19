# Financial predictions review — 2026-12-19

Read fresh copies of both tracker workbooks (Trading Edge Tracker `1Cdchwmj…`, Per-Asset-Class Plan Tracker `1S8w3Potz…`) and both GitHub repos (`antigravity_review_Nov192026`, `findtorontoevents_antigravity.ca`).

## Bottom line

0 of 10 asset classes are money-ready. No strategy has cleared the promotion gates on forward evidence.

## Sheet 1 — Trading Edge Tracker

- LIVE PICKS ROLLUP (as of 2026-12-18): 85 pick rows, 59 open, 0 closed. Win rate 37.65%, avg P/L +1.20%. Feed status AGING (last pick 2026-12-15). Best class CRYPTO (63.64% WR, +6.91% avg).
- FORWARD tab: hermes has 85 open marks, 0 closed exits — nothing measurable yet. Many rows flagged OPEN-STALE (mark crossed TP/SL but not closed).
- Paper picks that did move: LINK +7% TP, ADA +7% TP (closed 2026-12-18); BTC and INJ still open (~+3 to +4% avg).
- Other ideas on the sheet: dip_buy_3bar_5pct (backtest n=334 non-overlapping, avg +0.905%, t=3.08, CI [+0.33%,+1.47%]; multiplicity verdict FAILS narrowly → paper watch only). insider_purchase_mirror (backtest n=198, 20d excess +2.50%, WR 58.1%, PF 2.03, t=3.09; budget for 20 trials). BAC row had a stale entry price (correction noted).
- Carry forward test started 2026-12-18 (H-2026-12-18-CARRY-01, daily mark cron). Only lead with a pre-registered day-0 row.

## Sheet 2 — Per-Asset-Class Plan Tracker

Verdicts now: CRYPTO KILL/NOT_PROVEN; EQUITY WEAK/NOT_READY; ETF WEAK (slot 4 etf_xsmom WITHDRAWN after frozen gate FAIL); FUTURES WEAK; COMMODITY KILL; FOREX KILL/hard freeze; BOND KILL/park; MEME FAIL; PENNY_STOCK NO_TEST; MUTUAL_FUND NOT_PROVEN.

Best leads listed (paper only): CRYPTO funding carry BTC/ETH/SOL (OOS ~7.1%/yr, Sharpe ~8; clears T-bills only at ≥2× perp leverage or with yield-bearing collateral); ETF M_L252_k8 (withdrawn); FUTURES TSMOM on ETF proxies (data-blocked); MUTUAL_FUND H-MF-02 (parked).

## Repos

- `antigravity_review_Nov192026`: README bottom line = no strategy clears cost and deflation gates; capital $0. `docs/BEST_PER_CLASS_2026-12-14.md`: CRYPTO sign-ensemble Sharpe 0.816–0.900; EQUITY KELT PF 1.343 n=37; ETF KELT PF 2.503 n=28; FUTURES ledger net PF 1.25 n=103; COMMODITY/FOREX no edge.
- `docs/strategies_tournament.json` walkforward: 2 of 6 pass OOS gates — quality_screen_equity (CAGR 14.09%, Sharpe 0.91, PF 2.71, n=65, +69.2% vs bench +76.7%) and regime_momentum_spy (CAGR 12.73%, Sharpe 0.60, PF 6.85, n=16, +61.4% vs bench +78.7%). Both still trail buy-and-hold. Other 4 fail (negative OOS return).
- `findtorontoevents_antigravity.ca` `docs/strategy_hub/strategies.json`: 296 strategies, 19 CANDIDATE, 4 GATE, `money_ready=false`. Top backtest candidates (mean net %/trade): CRYPTO_BB_BREAKOUT 11.74% n=375 t=3.89 PF 3.57; PC-09 11.27% n=154; R3-MIMO 11.23% n=329 PF 3.35; FU_MULTI_TREND 17.21% n=40 PF 10.28 (small n); KYT-01..04 CRYPTO 4.8–6.1% n=157–289 t=3.8–4.5; ETF-SWEEP-1/2 1.6–1.7% n≈760. None is forward-proven.
- `docs/strategy_hub/forward_progress.json`: 0 realized forward trades on the registered tests (KYT-05 FOREX n=9, tiny).
- `audit_dashboard/data/validation_gate_by_class.json` (2026-12-16, 496 ledger rows): overall verdict `reject`; CRYPTO H-119 n=442 PF 1.298 DSR 0.55 verdict reject; ETF/COMMODITY insufficient_data.
