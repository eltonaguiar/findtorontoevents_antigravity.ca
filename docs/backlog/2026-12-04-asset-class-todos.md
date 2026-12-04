# Asset-class TODO backlog — 2026-12-04

**PAPER ONLY.** Nothing here is money-ready, and no item below is a trade recommendation.

## Evidence base

| Source | What it is |
|---|---|
| `research/theory_lab/registry_daily_ledger.json` | 43 rules measured by `tools/registry_measure.py`, tier **BACKTEST**, generated 2026-12-04T16:00Z on the cached daily panel. **Untracked** — see QOL-4. |
| `docs/strategy_hub/strategies_hub.json` | 184 rows / 13 agents; status mix `ELIMINATED 34, ACCUMULATING 38, BLOCKED_ON_DATA 50, CANDIDATE 34, OBSERVE 20, GATE 4, RETIRED 4`. |
| `reports/fx_19pair_battery_2026-12-04.json` | H-305: FOREX widened to 19 pairs, 21 cells, **0 survivors**, 18 negative. |
| `reports/hypothesis_registry.json` | 217 pre-registrations, now collision-free (see `updates/2026-12-04-registry-id-collision-resolved.md`). |

Every measured number below is a **bar replay with named proxies**, not forward paper.
`t` on overlapping trades is not an independent-observation t — see QOL-7.

---

## CRYPTO

| Rule | n | mean net % | t | PF | Read |
|---|---|---|---|---|---|
| CR-12 alt_season_breadth | 600 | +3.44 | 3.69 | 1.86 | largest CRYPTO sample, **overlapping 7d holds**, falsifier (excess vs BTC) unevaluable |
| CR-09 memecoin_lead_lag | 147 | +2.32 | 2.63 | 1.95 | one signal symbol (SOL), no SOL-buyhold baseline |
| CR-06 eta_squeeze_breakout | 85 | +1.10 | 1.45 | 1.54 | below the n bar |
| CR-07 rsi2_extreme_above_200d | 81 | +0.13 | 0.21 | 1.06 | noise |
| CR-02 liquidation_wick_reclaim | 13 | +3.70 | 0.87 | 2.14 | too few trades to read |
| CR-04 weekend_gap_fade | 0 | — | — | — | 2-ATR daily gap never fires on 24/7 crypto: **the rule as written is not measurable on daily bars** |

- [ ] **CRYPTO-1** Re-measure CR-12 non-overlapping (one entry per 7d bucket) and print the BTC-excess version. Done when the ledger carries `n_non_overlapping` + `excess_vs_BTC_t` for CR-12.
- [ ] **CRYPTO-2** Attach a SOL buy-and-hold baseline to CR-09: its falsifier is "excess vs SOL ≤ 0", currently unevaluable. Done when the row has a benchmark.
- [ ] **CRYPTO-3** Check CR-09 for single-symbol dominance (share of PnL from SOL, and whether the DOGE-volume trigger adds anything to buying SOL outright).
- [ ] **CRYPTO-4** Close CR-07 as ELIMINATED (n=81, mean ≈ 0) and CR-06 as ACCUMULATING, not CANDIDATE, at n=85 < 100.
- [ ] **CRYPTO-5** Rewrite or retire CR-04: the falsifier presumes a weekend gap, crypto trades 24/7. Either define it on 1h bars around the Friday 21:00 UTC CME close, or retire it.
- [ ] **CRYPTO-6** Wire Binance public funding history (free) to unlock CR-01 `funding_extreme_fade` and CR-08 `basis_carry` — the two blocked CRYPTO rows with a real economic mechanism.
- [ ] **CRYPTO-7** Stablecoin supply (CR-05) and exchange netflow (CR-11) remain unmeasurable without paid feeds; keep BLOCKED and stop re-listing them as OBSERVE.
- [ ] **CRYPTO-8** `IH-01` (funding_rate_arb) and `IH-05` (flash_crash_reversal) are pre-registered with no rule in `registry_measure.py`; CRYPTO-6 covers IH-01, and IH-05 can ride the CR-02 harness once the drop threshold is relaxed from 20% to 8%.

## EQUITY

| Rule | n | mean net % | t | PF | Read |
|---|---|---|---|---|---|
| EQ-05 sector_relative_strength | 405 | +0.98 | 3.76 | 1.65 | **proxy**: QQQ vs SPY, not SPDR sectors |
| EQ-04 52w_high_breakout | 218 | +1.39 | 2.58 | 1.58 | needs the SPY-excess half of its falsifier |
| EQ-08 turn_of_month | 406 | +0.30 | 2.34 | 1.37 | small edge, 5d holds adjacent → overlapping |
| EQ-01 gap_up_continuation | 211 | −0.03 | −0.18 | 0.97 | flat-to-negative, powered |
| EQ-02 gap_down_reversal | 169 | −0.83 | −2.63 | 0.56 | **negative and powered** |

- [ ] **EQUITY-1** Eliminate EQ-02 (n=169, mean −0.83%, t=−2.63) and EQ-01 (mean ≤ 0 at n=211): both fail their own `mean net ≤ 0` falsifier. Done when the registry verdicts say ELIMINATED with these numbers.
- [ ] **EQUITY-2** Re-run EQ-05 with real sector ETFs (XLK/XLV/XLF/XLE/XLU/XLP/XLY/XLI/XLB, free on the panel) instead of the QQQ proxy — the current number is evidence about **large-cap growth**, not about sector rotation.
- [ ] **EQUITY-3** Attach a SPY baseline so EQ-04 and EQ-08 report excess-vs-SPY rather than absolute return. Without it a long-only equity rule in a bull sample always "wins".
- [ ] **EQUITY-4** The panel holds 4 equities (AAPL/MSFT/NVDA + SPY). Any cross-sectional rule (EQ-09 low-vol quintiles, EQ-03 PEAD, EQ-10 revisions) is unimplementable — widen the panel to ≥100 names before re-opening them.
- [ ] **EQUITY-5** EQ-06 breadth_thrust needs a NYSE advance/decline series; EQ-07 vix_term_structure needs VIX/VIX3M joined to SPY entries (OP-07 already fetched VIX/VIX3M — reuse that loader).
- [ ] **EQUITY-6** `IH-03` (betting_against_beta) needs cross-sectional betas: blocked until EQUITY-4 lands.
- [ ] **EQUITY-7** `IH-04` (quality_minus_junk) is same-family as the measured HML KILL (`reports/hml_result.json`: gross +0.11%/yr, net +0.02%/yr vs 4.32% hurdle). Record that prior on the row so nobody re-runs it expecting a different answer.

## ETF

| Rule | n | mean net % | t | PF | Read |
|---|---|---|---|---|---|
| ET-06 hyg_lqd_carry | 405 | +1.00 | **7.73** | 2.69 | an implausibly high t — investigate before believing |
| ET-10 gold_silver_ratio | 170 | +1.91 | 3.46 | 1.97 | strongest non-degenerate commodity-linked rule |
| ET-04 three_down_days | 273 | +0.37 | 3.36 | 1.67 | small, stable |
| ET-05 vol_targeting | 406 | +0.42 | 2.96 | 1.43 | monthly buckets, not trades |
| ET-07 rsp_spy_rotation | 405 | +0.67 | 2.72 | 1.43 | **proxy**: IWM/SPY, RSP not in panel |
| ET-03 trend_filter_200d | 113 | +2.27 | 2.34 | 3.00 | few, long trades |
| ET-08 gold_real_yield | 149 | +0.89 | 2.20 | 1.63 | **proxy**: IEF 20d, not real yields |
| ET-09 duration_rotation | 405 | +0.09 | 0.65 | 1.14 | flat |
| ET-11 inside_bar_continuation | 401 | −0.06 | −0.37 | 0.95 | flat |
| ET-12 gap_down_reclaim | 1105 | −0.03 | −0.54 | 0.96 | flat |

- [ ] **ETF-1** Audit ET-06 first: t=7.73 over 405 monthly observations is the single largest t in the estate. Check for look-ahead in the HYG/LQD ratio, autocorrelated overlapping months, and whether the 8bps cost is realistic for HYG. Suspect a bug before suspecting alpha.
- [ ] **ETF-2** Verify ET-10's gold/silver ratio is not just long-gold beta in a gold bull sample: subtract a GLD buy-and-hold benchmark.
- [ ] **ETF-3** Eliminate ET-11 and ET-12 (both flat/negative at n>400).
- [ ] **ETF-4** Add RSP to the panel so ET-07 stops being an IWM proxy, and add the 10y real-yield series (FRED, free) to retire ET-08/BD-02/BD-04 proxies.
- [ ] **ETF-5** ET-03's 113 trades over 20+ years is an n-starved rule; do not promote it on n=113 without a sub-period stability check.

## FOREX — park the class

`FX-02` −0.06 (t=−0.61), `FX-06` −0.13 (t=−1.25), `FX-09` −0.02 (t=−1.18), `FX-10` −0.04 (t=−1.70), and H-305's 19-pair battery returned **0 survivors out of 21 cells, 18 negative**, with the bar at |t|≈3.04 for 21 tests.

- [ ] **FX-1** Stop queuing new daily-bar FX variants. 4 rules + 21 battery cells, all ≤ 0, is a settled negative result on this feed.
- [ ] **FX-2** Park FX-03/FX-04/FX-12 (session/intraday rules) until intraday FX bars exist — they are the only FX ideas the daily panel cannot test.
- [ ] **FX-3** FX-01/FX-07 need rate differentials; if a free 2y-yield series is wired for ETF-4, revisit these two rather than the technical rules.
- [ ] **FX-4** Record H-305's verdict (REJECTED) on every FX row so the hub does not present each as an independent fresh idea.

## COMMODITY

| Rule | n | mean net % | t | PF | Read |
|---|---|---|---|---|---|
| CM-03 ng_seasonality | 27 | +16.33 | 2.99 | 3.81 | 27 trades, one seasonal window/year |
| CM-05 gold_silver_ratio | 170 | +1.87 | 3.39 | 1.94 | shares logic with ET-10 |
| CM-07 copper_gold_growth | 83 | +0.94 | 1.09 | 1.41 | weak |
| CM-09 usd_inverse | 166 | +1.22 | 0.75 | 1.37 | weak, proxy (EURUSD for DXY) |
| CM-12 three_black_crows | 600 | −0.55 | −1.10 | 0.67 | negative, largest sample |

- [ ] **COMMODITY-1** CM-03 is the highest mean in the estate and the least trustworthy: 27 trades is ~1.5 trades/year. Require ≥15 independent seasons and a split-half before it leaves ACCUMULATING.
- [ ] **COMMODITY-2** De-duplicate CM-05 against ET-10 — they are the same gold/silver ratio rule with different cost assumptions; the hub should show one relationship, not two independent "edges".
- [ ] **COMMODITY-3** Eliminate CM-12 (n=600, negative mean, PF 0.67).
- [ ] **COMMODITY-4** Term-structure rules (CM-01) and inventory rules (CM-08) stay blocked; the panel carries only continuous `=F` prices, which cannot express a curve.

## BOND — no edge on free data

`BD-01` −0.10, `BD-03` −0.34, `BD-05` −0.83, `BD-06` −0.08, `BD-09` −0.26, `BD-07` +0.014 (t=0.10). Nothing positive and powered.

- [ ] **BOND-1** Eliminate BD-01, BD-03, BD-05, BD-06, BD-09 on their own falsifiers; keep BD-07 as noise-only.
- [ ] **BOND-2** Treat duration timing as a benchmark/reference sleeve, not an alpha source, until the curve data (2y/10y, breakevens) is in.
- [ ] **BOND-3** BD-02/BD-04/BD-08/BD-10 are curve rules and stay BLOCKED; do not invent single-series proxies for a curve.

## FUTURES

| Rule | n | mean net % | t | PF | Read |
|---|---|---|---|---|---|
| FU-01 overnight_intraday_split | **15,166** | −0.07 | **−3.89** | 0.91 | largest sample anywhere, decisively negative |
| FU-05 gap_fill | 6,487 | +0.08 | 1.48 | 1.11 | below bar at huge n |
| FU-06 trend_vol_filter | 1,818 | +0.21 | 1.97 | 1.14 | borderline |

- [ ] **FUTURES-1** Eliminate FU-01: −0.0675% per trade at n=15,166 with t=−3.89 is the most statistically settled result in the estate — after 20bps cost the overnight/intraday split does not exist.
- [ ] **FUTURES-2** Eliminate or park FU-05: +0.08% at n=6,487 (t=1.48) is inside the cost model's own error bar.
- [ ] **FUTURES-3** FU-06 (t=1.97, n=1,818) needs the deflation correction before any promotion — at this many parameter combinations the bar is not 2.
- [ ] **FUTURES-4** The hub marks the whole FUTURES class BLOCKED ("option-chain/intraday (missing)") while three FUTURES rules are measurable on daily `=F` bars. Make BLOCKED per-row, not per-class (see QOL-2).

## MEMECOIN

`MC-08` n=162, +0.86, t=0.94. `MC-09` n=**1** — the rule as written (`+30% day that fails to hold the high`) produced a single trade in 8 years of DOGE/SOL.

- [ ] **MEMECOIN-1** Fix MC-09's trigger: a 30% daily move is not a meme-scale pump on a daily bar. Re-specify at 15% with a same-bar failure test and re-measure; a n=1 row should never reach the hub.
- [ ] **MEMECOIN-2** MC-08 at t=0.94 is the class's only measurable rule; keep ACCUMULATING.
- [ ] **MEMECOIN-3** MC-01..MC-07, MC-10 need token-level, wallet-level or listing data; keep BLOCKED and say which feed is missing on the row.

## PENNY — unmeasurable class, decide its fate

All 12 PENNY rules are blocked: no sub-$5 universe in the panel.

- [ ] **PENNY-1** Decide: add a cheap-stock universe (screener export or a sub-$5 symbol list) or retire the class from the hub. Twelve permanently-blocked rows are noise in the status counts.
- [ ] **PENNY-2** The two gates (PC-03 `dollar_volume_floor`, PC-12 `spread_gate`) are not strategies and never will produce trades — render them as GATE, not BLOCKED_ON_DATA.

## OPTIONS

`OP-07` (VIX>VIX3M → long VXX) n=57, mean −1.46%, t=−0.62. Everything else needs chains.

- [ ] **OPTIONS-1** Eliminate OP-07 — negative and unpowered, and VXX is a decay instrument that a 5-day hold cannot rescue.
- [ ] **OPTIONS-2** Keep OP-01..OP-06, OP-08, OP-09 BLOCKED until a historical option-chain feed exists; no proxy is acceptable for vega/IV rules.

## PREDICTION

No PREDICTION row appears in this ladder.

- [ ] **PREDICTION-1** Either wire the prediction-market signals (`alpha_engine/kalshi_signals.py`, `polymarket_signals.py`) into the hub as their own class, or state in the hub that the class is out of scope. Silence reads as "no edge" when it may be "not wired".

---

## Cross-class quality-of-life

- [ ] **QOL-1** Hub: show a per-row *evidence age* and a `stale` badge. The generator already prints "flagged 1 ledger(s) over a year old" — surface it instead of only logging it.
- [ ] **QOL-2** Make `BLOCKED` per-row, not per-class. `BLOCKED = {"OPTIONS", "FUTURES"}` in `tools/strategy_hub.py` hides three measurable FUTURES rules behind a class-level verdict.
- [ ] **QOL-3** *(done 2026-12-04)* `registry_measure.py` records a raised rule under `errors` instead of dropping it silently — a crashed rule used to look identical to a rule with no trades.
- [ ] **QOL-4** `research/theory_lab/registry_daily_ledger.json` is **11.7 MB and untracked**, yet it is the evidence behind 43 hub rows. A fresh clone cannot reproduce a single one. Commit a slimmed ledger (stats + capped trade sample) or commit the whole file.
- [ ] **QOL-5** Two files define the same cost table (`tools/strategy_hub.py` and `tools/registry_measure.py`). Pull `COST` into one module so an edit cannot desynchronise headline and measurement.
- [ ] **QOL-6** `research/bond_forex_challenge/snapshot/strategies_hub.json` duplicates the entire hub payload (18 MB+). Store a digest (ids + status + counts) instead.
- [ ] **QOL-7** Add `non_overlapping_n` and a per-rule `overlap_ratio` to `stats()`. Every t in this document comes from trades that overlap in time (7d holds, monthly buckets); reading them as independent observations is the estate's most repeated statistical error.
- [ ] **QOL-8** Add a `benchmark` column requirement: any row at CANDIDATE or above must carry a non-null benchmark, because most falsifiers are written as "excess vs X" and unbenchmarked long-only rules win in bull samples by construction.
- [ ] **QOL-9** The dedupe in `ingest()` ranks duplicate ids by `len(evidence.trades)`. When both copies are summary-only this ties at 0 and the *first* file wins — a hand-written `n=0` row can outrank a summary with `n=600`. Tie-break on `evidence.n`.
- [ ] **QOL-10** `H-306` is the next free numeric id; any new pre-registration must allocate from there, and any bridge script must check the registry before minting (see `updates/2026-12-04-registry-id-collision-resolved.md`).
- [ ] **QOL-11** 20 rows sit at OBSERVE with `falsifier_state: "unparsed - the page cannot evaluate this falsifier"`. Teach the page to parse `mean net <= 0 at n>=N` and `PF < x at n>=N` — that alone moves most of the 20 out of limbo.
- [ ] **QOL-12** `reports/hypothesis_registry.json` now has an empty `KNOWN_COLLISIONS` allowlist; keep it empty. Any duplicate id fails `hypothesis-registry-guard.yml`.

## Suggested order

1. **ETF-1** (audit the t=7.73) — the estate's biggest claim is also its biggest suspicious number.
2. **FUTURES-1**, **EQUITY-1**, **COMMODITY-3**, **BOND-1**, **OPTIONS-1** — cheap, settled eliminations that shrink the OBSERVE/ACCUMULATING pile with evidence already in hand.
3. **QOL-7 + QOL-8 + QOL-9** — fix how the hub reports before adding more rows to it.
4. **CRYPTO-1/2** and **EQUITY-2/3** — turn the surviving proxies into real measured edges or fail them.
