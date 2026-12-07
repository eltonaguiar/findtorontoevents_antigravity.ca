# Survivor-list overlap audit

Generated 2026-12-07T18:38:48+00:00 UTC by `tools/audit_survivor_overlap.py`.

Re-scores every survivor list that stores per-trade rows under the
entry-month clustering rule (`_clustered_t` in
`tools/strategy_frontier_loop.py`). A list with no per-trade rows is
reported as unverifiable, not as clean.

## TA candle sweep (153 cells, 25 survivors)

`reports/ta_sweep/results.json` — AUDITED

Bar: IS t>=2, OOS t>=2, OOS n>=20, pooled n>=40 (tools/ta_candle_sweep.py)

| survivors audited | still clear clustered bar | die on clustering |
|---|---|---|
| 25 | **9** | 16 |

| rule | class | n | OOS n | stored t | pooled t_cl | OOS t_cl | clusters (OOS) | clears |
|---|---|---|---|---|---|---|---|---|
| `vcp_break_h10` | EQUITY | 110 | 33 | 4.09 | 2.99 | 5.28 | 20 | no |
| `keltner_up_h10` | CRYPTO | 289 | 226 | 4.84 | 2.42 | 1.94 | 71 | no |
| `macd_cross_h10` | ETF | 1658 | 279 | 4.13 | 4.32 | 2.82 | 79 | YES |
| `mom_12_1_h20` | EQUITY | 1191 | 288 | 6.65 | 7.3 | 4.47 | 92 | YES |
| `donchian20_h10` | CRYPTO | 273 | 222 | 4.66 | 2.5 | 1.54 | 74 | no |
| `rsi2_lt10_h5` | EQUITY | 3331 | 663 | 5.18 | 6.24 | 3.31 | 95 | YES |
| `rsi2_lt10_h5` | ETF | 5447 | 888 | 4.7 | 7.84 | 3.56 | 95 | YES |
| `bb_break_up_h10` | CRYPTO | 246 | 200 | 4.7 | 2.85 | 1.87 | 75 | no |
| `donchian55_h20` | EQUITY | 483 | 115 | 5.35 | 4.31 | 2.34 | 62 | YES |
| `keltner_up_h10` | ETF | 1595 | 301 | 5.03 | 0.68 | 0.39 | 74 | no |
| `mom_12_1_h20` | ETF | 2009 | 371 | 6.51 | 7.97 | 3.38 | 84 | YES |
| `range_break_h10` | CRYPTO | 214 | 176 | 4.5 | 2.85 | 1.72 | 68 | no |
| `vol_break_h10` | CRYPTO | 157 | 126 | 4.12 | 3.0 | 2.31 | 59 | no |
| `donchian20_h10` | ETF | 1680 | 319 | 4.13 | 1.26 | 1.57 | 75 | no |
| `mom_12_1_h20` | CRYPTO | 361 | 302 | 3.69 | 3.38 | 2.64 | 73 | YES |
| `donchian20_h10` | EQUITY | 908 | 216 | 5.78 | 3.02 | 1.11 | 76 | no |
| `keltner_up_h10` | EQUITY | 935 | 219 | 5.39 | 1.86 | 0.68 | 79 | no |
| `macd_cross_h10` | EQUITY | 992 | 204 | 3.2 | 2.63 | 2.05 | 86 | YES |
| `bb_break_up_h10` | EQUITY | 713 | 155 | 4.23 | 2.6 | 0.94 | 75 | no |
| `vcp_break_h10` | CRYPTO | 75 | 54 | 3.42 | 2.03 | 1.19 | 33 | no |
| `trend_template_h20` | EQUITY | 714 | 180 | 4.91 | 5.1 | 1.85 | 78 | no |
| `rsi2_lt5_h3` | EQUITY | 3899 | 746 | 4.45 | 6.11 | 2.6 | 95 | YES |
| `range_break_h10` | EQUITY | 521 | 116 | 4.99 | 3.55 | 0.81 | 62 | no |
| `range_break_h10` | ETF | 631 | 86 | 3.52 | 2.63 | 1.56 | 41 | no |
| `rsi14_lt30_above200_h10` | ETF | 384 | 75 | 2.94 | 2.58 | 1.1 | 30 | no |

## Strategy challenge 2026-12-05 (all_trades)

`.bench_scratch/challenge_20261205/data/all_trades.json` — AUDITED

Bar: strategy-level ranking; clustered t reported against t>=2

| strategies | die on clustering | survive both |
|---|---|---|
| 186 | 8 | 43 |

Dropped below t=2 once entry months are the unit:

- `CR-05` n=488 raw t=2.64 clustered t=1.85 (70 clusters, design effect 2.04)
- `CR-09` n=147 raw t=2.53 clustered t=1.12 (57 clusters, design effect 5.05)
- `CR_BTC_DOMINANCE_ROTATION` n=335 raw t=2.19 clustered t=1.56 (105 clusters, design effect 1.96)
- `EQ-03` n=211 raw t=3.14 clustered t=1.18 (50 clusters, design effect 7.09)
- `ET-06` n=405 raw t=7.73 clustered t=-1.41 (274 clusters, design effect 30.23)
- `HERMES-08` n=15 raw t=2.69 clustered t=0.73 (7 clusters, design effect 13.57)
- `HERMES-ETF-MOM63-T3` n=297 raw t=2.47 clustered t=1.72 (99 clusters, design effect 2.05)
- `OPTIONS_VXX_CONTANGO_TREND` n=136 raw t=2.11 clustered t=0.93 (81 clusters, design effect 5.14)

## Hermes edge lab final stats

`research/hermes_edge_lab/lab_final_stats.json` — AUDITED

Bar: already reports t_iid and t_clustered

6 rows report both t_iid and t_clustered; **0** would fall below t=2 under the clustered statistic.

| id | n | t_iid | t_clustered | clusters | design effect |
|---|---|---|---|---|---|
| `N01` | 841 | 5.65 | 5.4 | 750 | 1.12 |
| `N02` | 386 | 4.93 | 4.97 | 351 | 1.1 |
| `N03` | 637 | 3.69 | 3.59 | 560 | 1.14 |
| `N04` | 625 | 3.26 | 2.94 | 579 | 1.08 |
| `N05` | 124 | 2.21 | 2.21 | 124 | 1.0 |
| `N06` | 194 | 1.11 | 1.11 | 194 | 1.0 |

## Strategy hub submissions (all agents)

`docs/strategy_hub/submissions` — AUDITED

Bar: per-record evidence.t, no per-trade ledger in most records

148 strategy records carry an `evidence.t`; **21 have no per-trade ledger**, so their t cannot be clustered or re-checked. 4 of those carry a status a reader could mistake for evidence.

## stabilization/validated_winners.json (10 winners)

`stabilization/validated_winners.json` — AUDITED

Bar: binomial p-value on trade count; no per-trade rows stored

UNVERIFIABLE: no per-trade rows stored, so no clustered t can be computed; the p-value is binomial over trades and inherits the same overlap assumption

10 listed survivors, none with stored trades.

