# Peer review — deepai "ML asset-class review + live paper book" (2026-12-02)

Reviewer: Buffy. Method: tried to reproduce from the committed artifacts rather than reading the prose.
Verdict in one line: **the conclusions are directionally right and mostly match an independent audit, but the study is not reproducible from the repo, and its headline statistic — AUC — is not an AUC.**

## What I could check

| Claim in the write-up | Status | Evidence |
|---|---|---|
| Full write-up at `reports/2026-12-02_ml_asset_class_portfolio.md` | **MISSING** | Not present in `~/findtorontoevents_antigravity.ca`, the `_ca` clone, or any of the three worktrees. No reproduction paths exist to follow. |
| 20 US large caps, 12 crypto pairs, 7 FX pairs | **CONTRADICTED** | `tools/ml_asset_class_runner.py` ships `EQUITY: ["SPY"]`, `CRYPTO: ["SOL-USD","DOGE-USD","XRP-USD"]`, `FOREX: ["USDJPY=X","AUDUSD=X"]` — 1 equity, 3 crypto, 2 FX, plus commodity/bond ETF groups the write-up never mentions. |
| Quarterly retraining, 10-day purge | **CONTRADICTED** | `tools/ml_stock_backtest.py:120` purges `test_len` rows (default 125), not 10 days. Retraining cadence is the test-window step, default 125 rows. |
| HGB models at 5-day and 20-day horizons | **NOT IN CODE** | Runner defaults `--models rf,lr`, `--horizon 1`. No LightGBM/HGB call anywhere in the wrapper. |
| AUC 0.503 / 0.506 / 0.518 / 0.501 / 0.494 / 0.496 | **INVALID AS AN AUC** | `ml_stock_backtest.py:157` calls `roc_auc_score(y_true, y_pred)` where `y_pred` are hard 0/1 labels. Verified numerically: hard labels give 0.493495 and (TPR+TNR)/2 gives 0.493495 — identical, as mathematics requires. Those figures are balanced accuracies. |
| Live book arithmetic (V1 +0.299 / +0.377 / +0.325%) | **CHECKS OUT** | Recomputed from the stated weights and marks: +0.3008% / +0.3772% / +0.3243%. |
| V2 −0.013% / −$13.40 | **CHECKS OUT** | Recomputed: −0.0135% on ~$100k. |
| "V1 held unchanged lost $54.06" | **MINOR ERROR** | Recomputed from the same marks: −$52.84; the paper's own V1 marks imply −$52.02. The claimed "+4.1 bp" improvement is ~+3.9 bp. Immaterial, but it shows hand arithmetic. |
| V2 counterfactual +0.460% if held from open | **CHECKS OUT** | Recomputed: +0.4598%. |
| V1 beat SPY by ~15 bp at 11:16 | **CHECKS OUT** | +0.377% vs +0.222% = +15.5 bp. |
| "Not evidence" after one 15-minute observation | **CREDIT** | Correct and unusually disciplined; most write-ups would have claimed the win. |

## The two findings that matter

**1. Every "AUC" in the study is balanced accuracy.** `roc_auc_score` on binary predictions returns exactly (TPR+TNR)/2. So "AUC 0.503" does not mean "the model ranks no better than chance" — it means the *classification threshold* split the classes evenly. A model with real ranking power but a badly placed threshold also scores ~0.5 on this metric. The study's own promotion gate ("require AUC >0.52 before capital") is therefore **not measurable with the engine it shipped**; that gate needs `predict_proba` passed to `roc_auc_score`, which the engine never computes. This does not rescue any of the models — hard-label accuracy at 0.503/0.494 is also not evidence of edge — but the specific number quoted throughout is not the number named.

**2. The stock comparison is asymmetric, and that is where a "beats SPY" claim usually dies.** Crypto was benchmarked against an equal-weight basket of the same coins — the correct control, and the model lost (20.2% vs 36.6%), which is why the crypto verdict is trustworthy. Stocks were benchmarked against **SPY** while the book was long-only and equal-weighted across 20 mega caps. An equal-weight basket of 20 current large caps is not SPY, and picking the 20 names that are large *in 2026* to test 2016–2026 is survivorship selection. The fair control is equal-weight buy-and-hold of those same 20 names over the same window. Until that is run, "19.5% CAGR beats SPY's 15.6%" is a statement about universe selection, not about the model. Their own paired test (p=0.60 vs SPY) already says the difference is not distinguishable.

## Where we agree (independent corroboration)

Three separate analyses now land on the same place, which is worth more than any one of them:

- **Crypto is beta, not alpha.** Peer: 20.2% CAGR / 0.51 Sharpe / −77% MDD vs EW 36.6% / 0.74 / −79%, AUC ~0.5. Mine (2026-12-02 audit): PF 0.86 over 5,044 resolved picks, walk-forward OOS Sharpe **−3.13**, decay −1.3. Both say do not deploy.
- **FX is negative.** Peer: −2.5% CAGR / −0.35 Sharpe at 5-day, negative at 20-day too. Mine: the dashboard's FOREX PF 1.64 rests on a 23.2% win rate with no forward-validated strategy. Two methods, one conclusion: **zero allocation.**
- **Do not size up.** Peer: paper-trade 3–6 months. Mine: one pre-registered trial (H-281) at paper size with an automatic fail at 72 forward trades.

## Where we diverge

**Equity.** Peer's 10-year backtest says stocks are the only credible candidate; my dashboard read says EQUITY PF 0.65 on n=23. Both are weak for different reasons — theirs carries survivorship/benchmark bias, mine is a 23-pick sample that is mostly noise. The divergence is not a contradiction, it is two underpowered measurements. Neither justifies capital. The discriminating experiment is theirs to run: same 20 names, equal-weight benchmark, `predict_proba` AUC, purge ≥ label horizon.

## What I would require before believing the stock result

1. Equal-weight buy-and-hold of the identical 20 symbols as the benchmark, same dates, same costs.
2. Point-in-time universe membership (no names chosen because they are large today).
3. `predict_proba` AUC, plus the Sharpe of the long-only book net of 10 bp, with the number of independent bets stated (20 overlapping names at a 20-day horizon is far fewer than n rows suggests).
4. Purge ≥ 20 days if the label horizon is 20 days; a 10-day purge leaks 10 days of overlapping labels across each fold boundary.
5. The actual report file committed, with the script that produced it.

None of these are accusations of bad faith — the live book arithmetic is clean, the risk posture (30% XOM, 30% LLY, 40% cash, no crypto, no FX) is defensible, and refusing to claim a 15 bp win as evidence is the right instinct. The gap is that the study's *statistics* were run on an engine that cannot produce the statistic being quoted, and its only favourable comparison used a benchmark chosen after the fact.
