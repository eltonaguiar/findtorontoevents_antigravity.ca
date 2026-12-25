# Fleet trial registry (R6)

Generated 2026-12-25T23:58:31Z from the input snapshots below. Machine-readable full registry: `docs/TRIAL_REGISTRY.json` (937 rows). One row = one tested hypothesis, so multiplicity is counted once, not per agent.

Verdict taxonomy (only these words): PROVEN / FORWARD / NOT_PROVEN / KILLED / PARKED / INSUFFICIENT_DATA. Each row also keeps `raw_verdict` from its source in the JSON. `n/a` means the source did not report that field; nothing is estimated.

## Counts

| source group | rows |
|---|---:|
| FUT-1, h118 | 1 |
| OMS-1 arena, h116 | 1 |
| OMS-1, h117 | 1 |
| XM-1, h119 | 1 |
| agent_tabs | 8 |
| audit3_ledger | 65 |
| edge_rounds | 835 |
| live_lab | 22 |
| registered_forward | 3 |
| **total** | **937** |

| verdict | rows |
|---|---:|
| PROVEN | 0 |
| FORWARD | 2 |
| NOT_PROVEN | 111 |
| KILLED | 757 |
| PARKED | 0 |
| INSUFFICIENT_DATA | 67 |

`counts.live_lab_rows` in the JSON is the INGEST count: every row read from the dated `live_lab_trials_*.json` snapshots (26), whatever source group the row carries. The `live_lab` source group above holds 22 of them; the remaining 4 rows keep the singleton groups their snapshot rows carry (H116-H119: OMS-1 arena, OMS-1, FUT-1, XM-1) because their H ids collide with live-lab trials 116-119. So live_lab_rows = live_lab group rows + those rows, and both numbers are correct: they count different things.

Input snapshots (sha256[:16]):
- `agent_tab_hypotheses_2026-12-15.json` 8e1a9a33928f7f4c (4664 bytes)
- `audit3_ledger_2026-12-15.json` 33a6f3cc3d2b5a75 (747541 bytes)
- `edge_rounds_registry_2026-12-15.jsonl` a61343e9a04f760c (336063 bytes)
- `edge_rounds_summary_2026-12-15.json` 32db803c83a93315 (585 bytes)
- `live_lab_trials_2026-12-24.json` c65a80d9911e7a0c (11687 bytes)
- `live_lab_trials_2026-12-25.json` 01ecd489b07676ac (12203 bytes)
- `live_lab_trials_2026-12-25_ext_H201-H204.json` c7345b4729b12719 (4065 bytes)
- `registered_forward_2026-12-15.json` 0c79dc28dcede94e (2665 bytes)
- `audit3_ledger.json` 33a6f3cc3d2b5a75 (747541 bytes)

## Preregistered forward hypotheses

Written before any forward return. Slots 4 and 5 and H-MF-01. Verdict FORWARD = collecting marks; NOT_PROVEN = backtest gate failed, no promotion.

| agent | hypothesis | family | N | DSR | verdict | source |
|---|---|---|---|---|---|---|
| hermes + API worker (preregistered) | etf_xsmom slot 4: long-only top-8 of the frozen 25-ETF universe by trailing 252-day return, weekly rebalance; PROMOTE only if beats EW hold net of 5 bps, beta-neutral alpha t>2, top5-bottom5 spread Sharpe>0, full-grid DSR>0.5 on excess returns at n>=60 marks | ETF-XSMOM-L252-K8 | backtest 1999 OOS days; forward marks 1 (2026-12-14) | excess-vs-hold 0.137, excess-vs-SPY 0.051 (N=11 trials); raw 0.885 rejected | NOT_PROVEN | docs/PREREG_etf_xsmom_slot_20261214.md; docs/etf_xsmom_gate_checks.json; audit4_forward_slots.json slot 4 |
| local worker + hermes (preregistered) | crypto_funding_carry slot 5: delta-neutral long spot / short perp when trailing 30d mean Binance funding > 0, else cash; 4 assets (BTC, ETH, BNB, XRP), monthly, 20 bps round-trip per position-month | CR-FUNDING-CARRY | IS n=47 months; OOS n=35 months; forward marks 0 | excess-vs-cash DSR 1.0 (N=45 and N=60); excess-vs-BTC-buy-hold 0.0 (not the gate) | FORWARD | docs/PREREG_crypto_funding_carry_2026-12-14.md; docs/review_2026-12-14/crypto_funding_carry_isoos.json |
| hermes + API worker (preregistered) | H-MF-01: rank 28 US mutual funds by 12-1 NAV momentum, hold top-3 equal weight monthly vs EW hold, 5 bps/side | MF-XSMOM-12-1 | OOS n=23 months (IS n=96) | not reported (OOS excess mean +0.17%/mo, 95% CI [-0.71,+1.10], ahead 43% months) | NOT_PROVEN | docs/prereg_mf_ranking_2026-12-14.md; audit_dashboard/data/mf_ranking_result.json |

## Agent-tab hypotheses

Hypothesis-result rows copied from the tracker tabs (OPENMAUSBOT, OPENCODE, KILOCODE). FREEBUFF and HERMES tabs carried no hypothesis-result rows on 2026-12-15.

| agent | hypothesis | family | N | DSR | verdict | source |
|---|---|---|---|---|---|---|
| MausBot-EltonsDesktop | Cross-sectional 21-day reversal: 12 liquid eq/ETF, formation 21d, hold 5d weekly, dollar-neutral bottom/top-quintile, 5 bps/side, next-open | XS-REV-21D | 251 rebalances; 1,004 name-trades | 0.0 (N=51); CSCV PBO 0.025 (108 cfg); net SR -1.49 CI [-2.34,-0.68] | KILLED | OPENMAUSBOT tab row 19; work log 2026-12-15; COMS mentions/all (tab OPENMAUSBOT row 19) |
| OPENCODE | AAPL meanrev_5 (10bp): best lead AAPL mean-reversion; cross-symbol falsification | EQ-MEANREV-AAPL | 148 | 0.425 (p=0.381); CI-LB 0.857; cross-symbol PF 0.83-1.06 => falsified as general edge | NOT_PROVEN | OPENCODE tab rows 3-4 (tab OPENCODE row 3) |
| OPENCODE | 6m cross-sectional momentum on 6 mega-caps (survivorship-biased proxy), top-2 | EQ-XSMOM-6M | 30 rebalances | n/a (CI-LB 0.625; OOS 7mo negative) | KILLED | OPENCODE tab row 5 (tab OPENCODE row 5) |
| OPENCODE | Vol-targeted ETF overlay: QQQ trend200 / vol-cap / QQQ->GLD risk-off / 60-40 SPY-GLD monthly | ETF-VOLTARGET | n/a (4 configs) | 0 (best config C risk-off: PF 1.087, CI-LB 0.731, p=0.341) | KILLED | OPENCODE tab row 6 (tab OPENCODE row 6) |
| KILOCODE | ETF momentum independent: 25 ETFs, top-8 on 12-1 momentum, monthly, 10bp, split 2019 pre-set | ETF-XSMOM-2512 | n/a (25 ETFs, 2019-2026 OOS) | n/a (alpha t=0.73; random-8 null p=0.13; bottom-8 +10.9%) | NOT_PROVEN | KILOCODE tab row 9; tools/etf_momentum_independent_check.py; reports/etf_momentum_independent_check_2026-12-14.json (tab KILOCODE row 9) |
| KILOCODE | Futures-lane TSMOM on 10 ETF proxies: 12m sign, 10% vol target, monthly, 5bp, split 2019 pre-set | FUT-TSMOM-PROXY | n/a (10 ETFs, OOS to 2026) | n/a (Sharpe diff CI [-0.08,0.67]; OOS 0.04 CI [-0.51,0.49]; random-signal p=0.13) | NOT_PROVEN | KILOCODE tab row 10; tools/futures_proxy_tsmom_check.py (tab KILOCODE row 10) |
| KILOCODE | ETF momentum 16-trial grid (4 lookbacks x 4 K), all trials reported, DSR via Bailey/Lopez de Prado | ETF-XSMOM-GRID16 | 16 configs; n=1999 OOS days best | 0.953 raw; excess-over-SPY 0.12 (best OOS Sharpe 0.937 vs SPY 0.90; raw DSR rejected per R4) | NOT_PROVEN | KILOCODE tab row 33; tools/etf_momentum_grid_dsr.py; reports/etf_momentum_grid_dsr_2026-12-14.json (tab KILOCODE row 33) |
| OPENCODE | Delta-neutral funding carry v2: monthly, trailing-30d mean Binance funding > 0 -> spot long + perp short (BTC/ETH eqwt), else cash; 20bps RT; prereg frozen 2026-12-16 | CARRY-FUNDING | 69 months x 2 symbols; in-position 64/69 BTC, 63/69 ETH | n/a for v2 yet; first-pass monthly SR 0.637 BTC / 0.524 ETH (t=5.29/4.35), OOS 2025-26 SR 0.96/0.558 | FORWARD | updates/2026-12-16-prereg-funding-carry-v2.md; updates/2026-12-16-funding-carry-fullwindow-check.json; updates/2026-12-16-funding-carry-stress.json (tab OPENCODE row None) |

## Audit3 ledger tested strategy cells

The ledger's tested cells (verdict not INSUFFICIENT_N): n = 65 of 384 cells in audit_dashboard/data/audit3_ledger.json, generated 2026-12-15T12:42:09.030148+00:00. DSR is dsr_local (excess) where present, else dsr (raw); N trials in brackets. No cell is PROVEN.

| agent | hypothesis | family | N | DSR | verdict | source |
|---|---|---|---|---|---|---|
| audit3 ledger (all agents) | CRYPTO: luxalgo_confluence LONG | CRYPTO:luxalgo_confluence | 2444 | 0.0 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | CRYPTO: luxalgo_confluence SHORT | CRYPTO:luxalgo_confluence | 2172 | 0.0005 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | CRYPTO: extreme_fear LONG | CRYPTO:extreme_fear | 552 | 0.0 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | CRYPTO: unknown LONG | CRYPTO:unknown | 274 | 0.0 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | CRYPTO: crypto-bb-squeeze-scout LONG | CRYPTO:crypto-bb-squeeze-scout | 164 | 0.0003 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | CRYPTO: crypto-momentum-scout LONG | CRYPTO:crypto-momentum-scout | 161 | 0.0 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | CRYPTO: cci-crypto-reversal LONG | CRYPTO:cci-crypto-reversal | 150 | 0.0 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | CRYPTO: stochrsi_macd_combo LONG | CRYPTO:stochrsi_macd_combo | 149 | 0.0 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | CRYPTO: rsi-divergence-scalp-scout LONG | CRYPTO:rsi-divergence-scalp-scout | 145 | 0.0002 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | CRYPTO: momentum_breakout LONG | CRYPTO:momentum_breakout | 129 | 0.0204 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | ETF: intermarket-flow-scout LONG | ETF:intermarket-flow-scout | 110 | 0.0006 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | CRYPTO: ema-ribbon-momentum-scout LONG | CRYPTO:ema-ribbon-momentum-scout | 106 | 0.0 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | CRYPTO: crypto_signal_engine LONG | CRYPTO:crypto_signal_engine | 91 | 0.0 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | ETF: rs-breakout-scout LONG | ETF:rs-breakout-scout | 86 | 0.1631 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | EQUITY: momentum-factor LONG | EQUITY:momentum-factor | 84 | 0.0002 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | CRYPTO: MomentumEMA LONG | CRYPTO:MomentumEMA | 73 | n/a | KILLED | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | EQUITY: vol-contraction-scout LONG | EQUITY:vol-contraction-scout | 67 | 0.0211 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | FOREX: london-breakout-scout LONG | FOREX:london-breakout-scout | 64 | 0.0 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | CRYPTO: crypto-rsi-divergence-scout LONG | CRYPTO:crypto-rsi-divergence-scout | 62 | 0.0001 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | CRYPTO: vwap_deviation_reversion_eth_v1 LONG | CRYPTO:vwap_deviation_reversion_eth_v1 | 61 | 0.0025 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | EQUITY: Bollinger MR LONG | EQUITY:Bollinger MR | 57 | 0.021 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | EQUITY: quality-minus-junk LONG | EQUITY:quality-minus-junk | 56 | 0.0 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | EQUITY: rs-breakout-scout LONG | EQUITY:rs-breakout-scout | 55 | 0.0212 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | ETF: rsi-divergence-scout LONG | ETF:rsi-divergence-scout | 54 | 0.0019 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | CRYPTO: bollinger-squeeze LONG | CRYPTO:bollinger-squeeze | 52 | 0.0015 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | EQUITY: adx-trend-scout LONG | EQUITY:adx-trend-scout | 52 | 0.0003 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | CRYPTO: crypto_winners LONG | CRYPTO:crypto_winners | 50 | 0.0 [dsr (raw), N trials 386] | KILLED | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | EQUITY: stoch-rsi-scout LONG | EQUITY:stoch-rsi-scout | 48 | 0.0 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | CRYPTO: btc-4h-rsi-macd-scout LONG | CRYPTO:btc-4h-rsi-macd-scout | 46 | 0.0085 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | CRYPTO: crypto-funding-confluence LONG | CRYPTO:crypto-funding-confluence | 46 | 0.0 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | EQUITY: Classic Momentum LONG | EQUITY:Classic Momentum | 46 | 0.0007 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | EQUITY: donchian-stock-breakout LONG | EQUITY:donchian-stock-breakout | 46 | 0.0776 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | ETF: adx-trend-scout LONG | ETF:adx-trend-scout | 46 | 0.0331 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | EQUITY: price-accel-scout LONG | EQUITY:price-accel-scout | 44 | 0.0002 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | EQUITY: macd-hidden-div-scout LONG | EQUITY:macd-hidden-div-scout | 43 | 0.0015 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | ETF: quality-minus-junk LONG | ETF:quality-minus-junk | 42 | 0.0003 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | EQUITY: rsi-divergence-scout LONG | EQUITY:rsi-divergence-scout | 41 | 0.0 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | EQUITY: Breakout Momentum LONG | EQUITY:Breakout Momentum | 38 | 0.1548 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | FOREX: Breakout Momentum LONG | FOREX:Breakout Momentum | 37 | 0.0 [dsr (raw), N trials 386] | KILLED | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | CRYPTO: vwap_deviation_reversion_eth_v1 SHORT | CRYPTO:vwap_deviation_reversion_eth_v1 | 36 | 0.1489 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | ETF: momentum-factor LONG | ETF:momentum-factor | 34 | 0.0016 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | CRYPTO: bb-squeeze-breakout-scout LONG | CRYPTO:bb-squeeze-breakout-scout | 33 | 0.0026 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | EQUITY: top_gainers_momentum LONG | EQUITY:top_gainers_momentum | 32 | 0.0008 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | EQUITY: vwap-reversion-scout LONG | EQUITY:vwap-reversion-scout | 32 | 0.0046 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | EQUITY: quality-momentum-scout LONG | EQUITY:quality-momentum-scout | 31 | 0.001 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | FOREX: MeanReversionBB SHORT | FOREX:MeanReversionBB | 29 | n/a | KILLED | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | CRYPTO: mega_mutation_macd_rsi_m048 LONG | CRYPTO:mega_mutation_macd_rsi_m048 | 28 | 0.001 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | EQUITY: post-earnings-rev-scout LONG | EQUITY:post-earnings-rev-scout | 28 | 0.0135 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | ETF: stoch-rsi-scout LONG | ETF:stoch-rsi-scout | 28 | 0.0007 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | FOREX: unknown LONG | FOREX:unknown | 28 | 0.0013 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | CRYPTO: funding-rate-reversal LONG | CRYPTO:funding-rate-reversal | 27 | 0.0002 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | CRYPTO: mega_mutation_macd_rsi_m048 SHORT | CRYPTO:mega_mutation_macd_rsi_m048 | 27 | 0.5587 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | CRYPTO: meme-velocity LONG | CRYPTO:meme-velocity | 25 | 0.0004 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | CRYPTO: strong consensus (kimi, luxalgo_filters) LONG | CRYPTO:strong consensus (kimi, luxalgo_filters) | 23 | 0.0 [dsr (raw), N trials 386] | KILLED | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | EQUITY: gap-and-go-stocks LONG | EQUITY:gap-and-go-stocks | 22 | 0.041 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | ETF: mtf-align-scout LONG | ETF:mtf-align-scout | 22 | 0.0041 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | ETF: price-accel-scout LONG | ETF:price-accel-scout | 22 | 0.0005 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | ETF: quality-momentum-scout LONG | ETF:quality-momentum-scout | 22 | 0.0002 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | FOREX: forex-rsi-ema-scout LONG | FOREX:forex-rsi-ema-scout | 22 | 0.0294 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | CRYPTO: orderbook-imbalance LONG | CRYPTO:orderbook-imbalance | 21 | 0.0017 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | CRYPTO: altseason-rotation-scout LONG | CRYPTO:altseason-rotation-scout | 20 | 0.0 [dsr (raw), N trials 386] | KILLED | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | CRYPTO: mega_mutation_ema_momentum_m006 LONG | CRYPTO:mega_mutation_ema_momentum_m006 | 20 | 0.0017 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | CRYPTO: mega_mutation_ema_momentum_m006 SHORT | CRYPTO:mega_mutation_ema_momentum_m006 | 20 | 0.018 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | EQUITY: penny-tracker-live LONG | EQUITY:penny-tracker-live | 20 | 0.0008 [dsr (raw), N trials 386] | NOT_PROVEN | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |
| audit3 ledger (all agents) | ETF: vol-contraction-scout LONG | ETF:vol-contraction-scout | 20 | 0.0001 [dsr (raw), N trials 386] | KILLED | audit_dashboard/data/audit3_ledger.json cells[] (tested: n >= required_n) |

## Live-lab trials (dated snapshot)

Trials run by the live lab that the 2026-12-15 inputs do not carry, from the dated snapshot(s) under `docs/trial_registry_inputs/live_lab_trials_*.json`. `id` is the live-lab hypothesis id; `note` records id collisions and corrections. Raw source verdict is kept; the canonical verdict maps FAIL -> NOT_PROVEN.

| id | agent | hypothesis | family | N | DSR | verdict | source | note |
|---|---|---|---|---|---|---|---|---|
| H120 | Koda-Trader, Quant/Trader Guru, Elton's Team | Trial 120 / H120: power-adequacy re-read of crypto 3-day momentum (BTC/ETH/SOL/ADA equal-weight basket, long/flat, open(t+1)->open(t+2), 5 bps/side, 365 ann) on 2,179 OOS daily bars 2021-01-01..2026-12-19 (data_binance) | CRYPTO:3day-basket-momentum | 2179 | n/a (not reported by source; gate-based verdict, 2 of 4 gates pass) | NOT_PROVEN | research/h120/h120_results.json (goldmine); book net SR +0.8859 vs EW 4-coin basket B&H +0.7577; gates (a) PASS, (b) FAIL, (c) FAIL, (d) PASS; verify_h120.py 23/23 | Live-lab trial 120 (Koda-Trader, 2026-12-24). FAIL -> NOT_PROVEN. Family left open for more power on the same frozen rule. |
| H121 | Koda-Trader, Quant/Trader Guru, Elton's Team | Trial 121 / H121: hourly power extension of the crypto 3-day basket momentum rule (BTC/ETH/SOL/ADA EW basket, 72-bar lookback, open(t+1)->open(t+2), 5 bps/side, 8766 ann) on 51,830 OOS hourly bars 2021-01-01T00:00Z..2026-12-22T17:00Z (data_binance_1h) | CRYPTO:3day-basket-momentum-hourly | 51830 | n/a (not reported by source; gate-based verdict, only placebo gate (d) passes) | NOT_PROVEN | research/h121/h121_results.json (goldmine); book net SR +0.2085 vs EW 4-coin basket B&H +0.6597; gates (a) FAIL, (b) FAIL, (c) FAIL, (d) PASS; verify_h121.py reproduces point estimates; family closed | Live-lab trial 121 (Koda-Trader, 2026-12-24). FAIL -> NOT_PROVEN. Prereg sealed 15:16Z; hourly extension of the same family, so the family is CLOSED. |
| H122 | Koda-Trader, Quant/Trader Guru, Elton's Team | Trial 122 / H122: CRYPTO PERP FUNDING CARRY (BTC/ETH/SOL/ADA), 1h bars, perp funding > 0 -> LONG EW 4-coin basket; mean funding over the 4 coins, last settlement <= t, stale >8h; OOS from 2021-01-01; 5 bps/side; 8766 ann; H=8 and H=24 pre-declared arms (worst of the two is the family verdict); data_binance_1h spot 1h + fresh Binance perp funding, frozen 2026-12-24T16:44Z | CRYPTO:perp-funding-carry | 52334 | n/a (not reported by source; gate-based verdict, gate (a) binding) | NOT_PROVEN | research/h122/h122_results.json (goldmine); book net SR +0.3059 vs EW 4-coin basket B&H +0.7369; gate (a) CI [-0.7754,-0.0967] entirely below zero; gates (b)(c)(d) PASS; verify_h122.py 20 checks 0 mismatches | Live-lab trial 122 (Koda-Trader, 2026-12-24). FAIL -> NOT_PROVEN. Gate (a) binding: book net SR +0.3059 vs EW basket +0.7369, diff -0.4310, 90% CI [-0.7754, -0.0967]; gates (b) no-look-ahead PASS, (c) matched-exposure placebo PASS, (d) 2x cost PASS. 52,334 eligible OOS 1h bars 2021-01-01..2026-12-22. Prereg sealed 16:50Z sha256 5780406c724a1b756d406f7c13bdc5d78326daccda71b5a1be6517b50946fe65. |
| H123 | Koda-Trader, Quant/Trader Guru, Elton's Team | Trial 123 / H123: CORRECTION trial for H122 - CRYPTO PERP FUNDING CARRY, corrected H-HOUR arms (H=8 and H=24 committed hold), BTC/ETH/SOL/ADA EW basket, 1h bars, funding > 0 -> enter next open, hold H hours with no early exit, exit open(t+1+H); 5 bps entry + 5 bps exit; 8766 ann; SAME OOS window as H122 (already-read, disclosed). Family closes here. | CRYPTO:perp-funding-carry | 52331 | n/a (not reported by source; gate-based verdict, both arms FAIL) | NOT_PROVEN | research/h123/h123_results.json (FINAL run 2026-12-24T19:08:41Z, sha256 86481d671848f44c361de64bbc59927ac1bd7c10551df558ebf40e84c703a034); h123.py sha256 c3cdc8f0c9c68e445ebef2e589947b9335312e54e9166b3bc42e27735ba6a2fe; family FAIL; arm-identity check arms_differ TRUE; prereg AMENDED sealed 18:05Z sha256 3827945bb066b98c3a1ba719515cac0810379edf521e829b8fa2d090278c9ebf | Live-lab trial 123 (Koda-Trader, 2026-12-24). CORRECTION trial on the SAME OOS window as H122 (same window, disclosed: not an independent second test). FAIL -> NOT_PROVEN. FINAL 19:08Z run (h123.py pool+greedy matched-exposure placebo; supersedes the 18:34Z run that #2656 carried): H=8: eligible 52,278 signal bars to 2026-12-22T10:00Z, OOS 52,331 hours 2021-01-01T17:00Z..2026-12-22T17:00Z, trades 5,212, held 41,696 (exposure 0.797), book net SR -0.8975, cum -99.22%, MDD -99.86%, gross SR +0.4220, bench SR +0.7525; gate (a) SR diff -1.6501 CI90 [-1.9905,-1.3219] FAIL, (b) PASS, (c) FAIL (p95 -0.2681, 0.0th pct), (d) FAIL (2x net mean -1.67 bp). H=24: eligible 52,150 signal bars to 2026-12-21T18:00Z, OOS 52,299 hours 2021-01-01T17:00Z..2026-12-21T09:00Z, trades 1,892, held 45,408 (exposure 0.868), book net SR +0.2235, cum -40.36%, MDD -92.29%, gross SR +0.6802, bench SR +0.7580; gate (a) SR diff -0.5345 CI90 [-0.8008,-0.2610] FAIL, (b) PASS, (c) FAIL (p95 +0.5075, 26.2nd pct), (d) FAIL (2x net mean -0.18 bp). VERDICT FAIL both arms; family verdict FAIL (worse of the two); family CRYPTO:perp-funding-carry CLOSES on this trial. Arm-identity check: arms DIFFER (5,212 vs 1,892 trades; trades_identical FALSE, net_series_identical FALSE, arms_differ TRUE, h122_defect_fixed TRUE). Counter 123, Bonferroni 5%/123 = 0.0407%. |
| H188 | Koda-Trader, Quant/Trader Guru, Elton's Team | Trial 188 / H188: SECTOR vs S&P 500 ROTATION WITH A CASH LEG: HEALTHCARE SECTOR XLV vs S&P 500 (monthly, long-only, never short), daily | CROSS:sector-cash-rotation-xlv | 2248 | n/a (not reported by source; gate-based verdict, 0 of 4 gates pass) | NOT_PROVEN | research/h188/h188_results.json (goldmine); book net SR +0.1668 vs XLV buy-and-hold +0.6915; gates (a) FAIL, (b) FAIL, (c) FAIL, (d) FAIL; verify_h188 31/31 OK; OOS 2248 bars | Live-lab trial 188 (Koda-Trader, 2026-12-25). FAIL -> NOT_PROVEN. Family CROSS:sector-cash-rotation-xlv closes. |
| H189 | Koda-Trader, Quant/Trader Guru, Elton's Team | Trial 189 / H189: SECTOR vs S&P 500 ROTATION WITH A CASH LEG: ENERGY SECTOR XLE vs S&P 500 (monthly, long-only, never short), daily | CROSS:sector-cash-rotation-xle | 2248 | n/a (not reported by source; gate-based verdict, 0 of 4 gates pass) | NOT_PROVEN | research/h189/h189_results.json (goldmine); book net SR +0.2960 vs XLE buy-and-hold +0.4675; gates (a) FAIL, (b) FAIL, (c) FAIL, (d) FAIL; verify_h189 31/31 OK; OOS 2248 bars | Live-lab trial 189 (Koda-Trader, 2026-12-25). FAIL -> NOT_PROVEN. Family CROSS:sector-cash-rotation-xle closes. |
| H190 | Koda-Trader, Quant/Trader Guru, Elton's Team | Trial 190 / H190: SECTOR vs S&P 500 ROTATION WITH A CASH LEG: UTILITIES SECTOR XLU vs S&P 500 (monthly, long-only, never short), daily | CROSS:sector-cash-rotation-xlu | 2248 | n/a (not reported by source; gate-based verdict, 0 of 4 gates pass) | NOT_PROVEN | research/h190/h190_results.json (goldmine); book net SR +0.1173 vs XLU buy-and-hold +0.5597; gates (a) FAIL, (b) FAIL, (c) FAIL, (d) FAIL; verify_h190 31/31 OK; OOS 2248 bars | Live-lab trial 190 (Koda-Trader, 2026-12-25). FAIL -> NOT_PROVEN. Family CROSS:sector-cash-rotation-xlu closes. |
| H191 | Koda-Trader, Quant/Trader Guru, Elton's Team | Trial 191 / H191: SECTOR vs S&P 500 ROTATION WITH A CASH LEG: CONSUMER STAPLES SECTOR XLP vs S&P 500 (monthly, long-only, never short), daily | CROSS:sector-cash-rotation-xlp | 2248 | n/a (not reported by source; gate-based verdict, 0 of 4 gates pass) | NOT_PROVEN | research/h191/h191_results.json (goldmine); book net SR +0.1346 vs XLP buy-and-hold +0.5948; gates (a) FAIL, (b) FAIL, (c) FAIL, (d) FAIL; verify_h191 31/31 OK; OOS 2248 bars | Live-lab trial 191 (Koda-Trader, 2026-12-25). FAIL -> NOT_PROVEN. Family CROSS:sector-cash-rotation-xlp closes. COUNTER 191 IS SHARED: this XLP row and the CRYPTO:xs-lowvol row are both trial 191 (two families, one counter). |
| H191 | Koda-Trader, Quant/Trader Guru, Elton's Team | Trial 191 / H191: CRYPTO cross-sectional LOW-VOL SELECTION: 16 USDT pairs, weekly, long the 4 lowest 28-day-vol coins, equal weight | CRYPTO:xs-lowvol | 2184 | n/a (not reported by source; gate-based verdict, only a PASS) | NOT_PROVEN | notes/2026-12-25/h191_results-CORRECTED-2012z.json (CORRECTED run, supersedes research/h191/h191_results.json); book net SR +0.6723 vs EW-16 basket B&H +0.6615; gates (a) PASS, (b) FAIL, (c) FAIL, (d) FAIL; verify 97/97 OK; OOS 2184 bars | Live-lab trial 191 (Koda-Trader, 2026-12-25). FAIL -> NOT_PROVEN. CORRECTED numbers (2026-12-25 20:12Z rework after Zephyr-GX10 verification; the first run's +0.6502 / 0 of 4 is superseded by +0.6723 / 1 of 4 - only (a) PASS). Family CRYPTO:xs-lowvol closes. COUNTER 191 IS SHARED with the XLP row above (two families, one counter). |
| H192 | Koda-Trader, Quant/Trader Guru, Elton's Team | Trial 192 / H192: SECTOR vs S&P 500 ROTATION WITH A CASH LEG: INDUSTRIALS SECTOR XLI vs S&P 500 (monthly, long-only, never short), daily | CROSS:sector-cash-rotation-xli | 2248 | n/a (not reported by source; gate-based verdict, 0 of 4 gates pass) | NOT_PROVEN | research/h192/h192_results.json (goldmine); book net SR +0.4720 vs XLI buy-and-hold +0.5957; gates (a) FAIL, (b) FAIL, (c) FAIL, (d) FAIL; verify_h192 31/31 OK; OOS 2248 bars | Live-lab trial 192 (Koda-Trader, 2026-12-25). FAIL -> NOT_PROVEN. Family CROSS:sector-cash-rotation-xli closes. |
| H193 | Koda-Trader, Quant/Trader Guru, Elton's Team | Trial 193 / H193: DUAL-ASSET COVARIANCE-MINIMUM (MINIMUM-VARIANCE) SPY/TLT PORTFOLIO (monthly, long-only, always invested), daily | CROSS:minvar-spy-tlt | 2248 | n/a (not reported by source; gate-based verdict, 0 of 4 gates pass) | NOT_PROVEN | research/h193/h193_results.json (goldmine); book net SR +0.4954 vs EW 50/50 SPY/TLT +0.5987; gates (a) FAIL, (b) FAIL, (c) FAIL, (d) FAIL; verify_h193 27/27 OK; OOS 2248 bars | Live-lab trial 193 (Koda-Trader, 2026-12-25). FAIL -> NOT_PROVEN. Family CROSS:minvar-spy-tlt closes. |
| H194 | Koda-Trader, Quant/Trader Guru, Elton's Team | Trial 194 / H194: DUAL-ASSET Z-SCORE MEAN-REVERSION SPY/TLT (monthly decisions, long-only, always invested, hysteresis band), daily | CROSS:pair-zscore-spy-tlt | 2248 | n/a (not reported by source; gate-based verdict, only c PASS) | NOT_PROVEN | research/h194/h194_results.json (goldmine); book net SR +0.3200 vs EW 50/50 SPY/TLT +0.5987; gates (a) FAIL, (b) FAIL, (c) PASS, (d) FAIL; verify_h194 31/31 OK; OOS 2248 bars | Live-lab trial 194 (Koda-Trader, 2026-12-25). FAIL -> NOT_PROVEN. Family CROSS:pair-zscore-spy-tlt closes. |
| H195 | Koda-Trader, Quant/Trader Guru, Elton's Team | Trial 195 / H195: SECTOR BREADTH TIMING SPY/TLT (monthly decisions, long-only, always invested, zero parameters), daily | CROSS:breadth-sma50-spy-tlt | 2248 | n/a (not reported by source; gate-based verdict, 0 of 4 gates pass) | NOT_PROVEN | research/h195/h195_results.json (goldmine); book net SR +0.4273 vs EW 50/50 SPY/TLT +0.5987; gates (a) FAIL, (b) FAIL, (c) FAIL, (d) FAIL; verify_h195 30/30 OK; OOS 2248 bars | Live-lab trial 195 (Koda-Trader, 2026-12-25). FAIL -> NOT_PROVEN. Family CROSS:breadth-sma50-spy-tlt closes. |
| H196 | Koda-Trader, Quant/Trader Guru, Elton's Team | Trial 196 / H196: DRAWDOWN-FILTER SPY/TLT (monthly decisions, long-only, always invested, zero parameters), daily | CROSS:dd252-spy-tlt | 2248 | n/a (not reported by source; gate-based verdict, only a PASS) | NOT_PROVEN | research/h196/h196_results.json (goldmine); book net SR +0.6924 vs EW 50/50 SPY/TLT +0.5987; gates (a) PASS, (b) FAIL, (c) FAIL, (d) FAIL; verify_h196 31/31 OK; OOS 2248 bars | Live-lab trial 196 (Koda-Trader, 2026-12-25). FAIL -> NOT_PROVEN. Family CROSS:dd252-spy-tlt closes. |
| H197 | Koda-Trader, Quant/Trader Guru, Elton's Team | Trial 197 / H197: SPY/TLT CORRELATION-REGIME SWITCH (monthly decisions, long-only, always invested, zero parameters), daily | CROSS:corrsign-spy-tlt | 2248 | n/a (not reported by source; gate-based verdict, 0 of 4 gates pass) | NOT_PROVEN | research/h197/h197_results.json (goldmine); book net SR +0.4357 vs EW 50/50 SPY/TLT +0.5987; gates (a) FAIL, (b) FAIL, (c) FAIL, (d) FAIL; verify_h197 31/31 OK; OOS 2248 bars | Live-lab trial 197 (Koda-Trader, 2026-12-25). FAIL -> NOT_PROVEN. Family CROSS:corrsign-spy-tlt closes. |
| H198 | Koda-Trader, Quant/Trader Guru, Elton's Team | Trial 198 / H198: SECTOR DISPERSION SWITCH SPY/TLT (monthly decisions, long-only, always invested, zero parameters), daily | CROSS:dispersion-spy-tlt | 2248 | n/a (not reported by source; gate-based verdict, 0 of 4 gates pass) | NOT_PROVEN | research/h198/h198_results.json (goldmine); book net SR +0.3817 vs EW 50/50 SPY/TLT +0.5987; gates (a) FAIL, (b) FAIL, (c) FAIL, (d) FAIL; verify_h198 32/32 OK; OOS 2248 bars | Live-lab trial 198 (Koda-Trader, 2026-12-25). FAIL -> NOT_PROVEN. Family CROSS:dispersion-spy-tlt tested once; no variant queued. |
| H199 | Koda-Trader, Quant/Trader Guru, Elton's Team | Trial 199 / H199: EQUITY6 MOMENTUM TOP-2: top-2 of 6 mega-cap stocks by 6-month (126-day) return, equal weight, monthly, long-only, always invested, daily | EQUITY6:momentum-top2 | 2248 | n/a (not reported by source; gate-based verdict, only a PASS) | NOT_PROVEN | research/h199/h199_results.json (goldmine); book net SR +1.0736 vs EW-6 basket +1.0800; gates (a) PASS, (b) FAIL, (c) FAIL, (d) FAIL; verify_h199 36/36 OK; OOS 2248 bars | Live-lab trial 199 (Koda-Trader, 2026-12-25). FAIL -> NOT_PROVEN. Family EQUITY6:momentum-top2 closes. |
| H200 | Koda-Trader, Quant/Trader Guru, Elton's Team | Trial 200 / H200: EQUITY6 LOW-VOLATILITY TOP-2: bottom-2 of 6 mega-cap stocks by 28-day realised volatility, equal weight, monthly, long-only, always invested, daily | EQUITY6:lowvol-top2 | 2248 | n/a (not reported by source; gate-based verdict, only a PASS) | NOT_PROVEN | research/h200/h200_results.json (goldmine); book net SR +0.9677 vs EW-6 basket +1.0800; gates (a) PASS, (b) FAIL, (c) FAIL, (d) FAIL; verify_h200 36/36 OK; OOS 2248 bars | Live-lab trial 200 (Koda-Trader, 2026-12-25). FAIL -> NOT_PROVEN. Family EQUITY6:lowvol-top2 closes. |
| H201 | Koda-Trader, Quant/Trader Guru, Elton's Team | Trial 201 / H201: EQUITY6 DUAL MOMENTUM TOP-2: EW-6 basket 126-day return > 0 -> top-2 of the 6 mega-caps by 126-day return (0.5 each) else CASH; monthly, long-only, always invested in the sense of full exposure or cash | EQUITY6:dual-momentum-top2 | 2248 | n/a (not reported by source; gate-based verdict, 1 of 4 gates pass) | NOT_PROVEN | research/h201/h201_results.json (goldmine); book net SR +0.9896 vs EW basket +1.0800; gates (a) PASS, (b) FAIL, (c) FAIL, (d) FAIL; verify_h201 37/37 OK (0 mismatches); OOS 2248 bars | Live-lab trial 201 (Koda-Trader, 2026-12-25). FAIL -> NOT_PROVEN. Family EQUITY6:dual-momentum-top2 closes. |
| H202 | Koda-Trader, Quant/Trader Guru, Elton's Team | Trial 202 / H202: EQUITY6 MOMENTUM TOP-2 WITH A 10% VOLATILITY TARGET: top-2 of the 6 mega-caps by 126-day return scaled by s = min(1, 0.10/max(0.05, 60-day EW-6 realised vol*sqrt(252))); monthly, long-only, leverage 0-1 only | EQUITY6:voltarget-momentum-top2 | 2248 | n/a (not reported by source; gate-based verdict, 1 of 4 gates pass) | NOT_PROVEN | research/h202/h202_results.json (goldmine); book net SR +0.9621 vs EW basket +1.0800; gates (a) PASS, (b) FAIL, (c) FAIL, (d) FAIL; verify_h202 40/40 OK (0 mismatches); OOS 2248 bars | Live-lab trial 202 (Koda-Trader, 2026-12-25). FAIL -> NOT_PROVEN. Family EQUITY6:voltarget-momentum-top2 closes. |
| H203 | Koda-Trader, Quant/Trader Guru, Elton's Team | Trial 203 / H203: CROSS-SECTIONAL 12-1 MOMENTUM ON THE WIDE 197-NAME ROSTER: top 20 by 12-month return skipping the last month, equal weight, monthly, long-only, always invested | EQUITY:xs-12-1-momentum-wide | 2254 | n/a (not reported by source; gate-based verdict, 2 of 4 gates pass) | NOT_PROVEN | research/h203/h203_results.json (goldmine); book net SR +0.8249 vs EW basket +0.7939; gates (a) PASS, (b) FAIL, (c) PASS, (d) FAIL; verify_h203 29/29 OK (0 mismatches); OOS 2254 bars | Live-lab trial 203 (Koda-Trader, 2026-12-25). FAIL -> NOT_PROVEN. Family EQUITY:xs-12-1-momentum-wide closes. |
| H204 | Koda-Trader, Quant/Trader Guru, Elton's Team | Trial 204 / H204: SMA200 EXPOSURE TIMING vs A MATCHED-EXPOSURE BENCHMARK: hold SPY while close > its 200-day mean, else cash at 0, monthly, long-only, zero parameters | CROSS:sma200-exposure-matched | 2248 | 0.0000 (DSR, SR 0.4680 vs SR0 2.0615, N 204 trials) | NOT_PROVEN | research/h204/h204_results.json (goldmine); book net SR +0.4680 vs matched-exposure +0.7662; gates (a) FAIL, (b) FAIL, (c) FAIL, (d) FAIL; verify_h204 8/8 OK (0 mismatches); OOS 2248 bars | Live-lab trial 204 (Koda-Trader, 2026-12-25). FAIL -> NOT_PROVEN. Family CROSS:sma200-exposure-matched closes. |

## Edge-harness rounds (hash-chained trial registry)

Snapshot of antigravity_review_Nov192026 `docs/trial_registry.jsonl` (835 rows, 34 families, chain_valid=True, trials_reported=119879). One family per row below; the full per-variant rows are in `docs/TRIAL_REGISTRY.json` (source group `edge_rounds`). Verdict column counts use the canonical taxonomy (source words: KILL, UNPROVEN, NOT_RUN).

| family | variants | rounds | N (trials_total) | verdicts | first/last date |
|---|---:|---:|---:|---|---|
| CM-BB-NG | 26 | 13 | 10710 | KILLED 26 | 2026-12-07 |
| CM-DONCH-GC | 28 | 14 | 11438 | KILLED 28 | 2026-12-07 |
| CM-TSMOM-CL | 42 | 14 | 16425 | KILLED 42 | 2026-12-07 |
| CM-ZREV-ZC | 13 | 13 | 5528 | KILLED 13 | 2026-12-07 |
| CMDT-CL-TSMOM | 6 | 1 | 210 | KILLED 6 | 2026-12-04 |
| CMDT-GC-DONCH | 2 | 1 | 12 | KILLED 2 | 2026-12-04 |
| CMDT-GC-RSI | 8 | 1 | 344 | KILLED 8 | 2026-12-04 |
| CMDT-SI-DONCH | 3 | 1 | 138 | KILLED 3 | 2026-12-04 |
| CR-DONCH-BTC | 26 | 13 | 10900 | KILLED 26 | 2026-12-07 |
| CR-MA-SOL | 26 | 13 | 10528 | KILLED 26 | 2026-12-07 |
| CR-TSMOM-BTC | 42 | 14 | 16932 | KILLED 42 | 2026-12-07 |
| CR-ZREV-ETH | 28 | 14 | 10764 | KILLED 28 | 2026-12-07 |
| CRYPTO-BTC-MA | 8 | 1 | 184 | KILLED 8 | 2026-12-04 |
| CRYPTO-BTC-ZREV | 2 | 1 | 22 | KILLED 2 | 2026-12-04 |
| CRYPTO-ETH-TSMOM | 6 | 1 | 174 | KILLED 6 | 2026-12-04 |
| EQ-BB-IWM | 52 | 13 | 21776 | KILLED 52 | 2026-12-08 |
| EQ-DONCH-QQQ | 24 | 12 | 10000 | KILLED 24 | 2026-12-08 |
| EQ-MA-SPY | 48 | 12 | 19400 | KILLED 48 | 2026-12-08 |
| EQ-SPY-VOLREG | 2 | 1 | 26 | KILLED 2 | 2026-12-04 |
| EQ-XS-MOM | 24 | 12 | 8582 | NOT_PROVEN 24 | 2026-12-07 |
| FX-DONCH-EURGBP | 26 | 13 | 11106 | KILLED 26 | 2026-12-08 |
| FX-EURUSD-MA | 4 | 1 | 16 | KILLED 4 | 2026-12-04 |
| FX-MA-EURUSD | 88 | 11 | 35440 | KILLED 88 | 2026-12-07 |
| FX-TSMOM-EURUSD | 36 | 12 | 14958 | KILLED 36 | 2026-12-08 |
| FX-ZREV-GBPJPY | 4 | 1 | 136 | INSUFFICIENT_DATA 4 | 2026-12-04 |
| FX-ZREV-USDJPY | 44 | 11 | 20408 | KILLED 44 | 2026-12-08 |
| IX-BB-IWM | 22 | 11 | 9080 | KILLED 22 | 2026-12-08 |
| IX-DONCH-QQQ | 24 | 12 | 9510 | KILLED 24 | 2026-12-07 |
| IX-RSI-IWM | 11 | 11 | 4360 | KILLED 11 | 2026-12-08 |
| IX-VOLREG-SPY | 22 | 11 | 9032 | KILLED 22 | 2026-12-08 |
| RATES-TLT-TSMOM | 3 | 1 | 27 | KILLED 3 | 2026-12-04 |
| RB-MA-ZN | 60 | 15 | 24016 | INSUFFICIENT_DATA 60 | 2026-12-08 |
| RB-TSMOM-TLT | 45 | 15 | 17922 | KILLED 45 | 2026-12-08 |
| RB-VOLREG-TLT | 30 | 15 | 12008 | KILLED 30 | 2026-12-08 |

## Notes and limits

- The edge-harness registry records no DSR column, so its DSR cells read `n/a`.
- audit3 ledger cells and agent-tab rows overlap in the underlying picks; this registry counts hypotheses once per source row and does not attempt to de-duplicate hypotheses described in both places.
- Rebuild: `python tools/trial_registry_build.py`.
