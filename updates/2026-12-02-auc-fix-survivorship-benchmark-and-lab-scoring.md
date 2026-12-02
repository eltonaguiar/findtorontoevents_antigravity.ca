# AUC on hard labels, an asymmetric benchmark, and a lab that could not score

Date: 2026-12-02
Scope: `tools/ml_stock_backtest.py` (fix), `tools/survivorship_benchmark.py` (new),
`tools/hourly_multi_edge_lab.py` (scoring modes). Paper/lab only — no picks, no orders, no production wiring.

## 1. What was broken: "AUC" that was not an AUC

`tools/ml_stock_backtest.py` scored the model with

```python
auc = roc_auc_score(y_true, y_pred)   # y_pred = hard 0/1 predictions
```

`roc_auc_score` on binary predictions is algebraically `(TPR + TNR) / 2`, i.e.
**balanced accuracy**. A model with genuine ranking power and a badly placed
threshold scores ~0.5 on it, so the metric cannot detect what it claims to
detect — and the peer study's promotion gate ("require AUC > 0.52") was
therefore unmeasurable with the engine that shipped it. Verified numerically
before the fix: hard-label AUC = 0.493495 and (TPR+TNR)/2 = 0.493495.

**Fix.** Carry `predict_proba` through the folds and score the probabilities:

- `all_proba` accumulates each fold's positive-class probability
- `auc = roc_auc_score(y_true, y_score)` when the model exposes `predict_proba`
- AUC is left `None` (not silently faked from hard labels) when it does not

## 2. Second bug found while fixing the first

`simulate_returns()` defined `perf(cum)` and computed Sharpe from the closed-over
`strat_ret` **for both curves**, so every reported buy-and-hold Sharpe was
actually the strategy's Sharpe. Fixed by passing the matching return series:
`perf(cum_s, strat_ret)` / `perf(cum_b, buyhold_ret)`.

## 3. The survivorship test

New `tools/survivorship_benchmark.py` separates the two things the peer's
"19.5% CAGR beats SPY's 15.6%" conflates:

1. **Universe premium** — equal-weight buy-and-hold of the *same 20 names* vs
   cap-weighted SPY, same window.
2. **Model effect** — the ML long/flat book vs equal-weight buy-and-hold of the
   same 20 names, on the model's own OOS calendar, paired name-by-name, net of
   10 bp.

### Result (20 large caps, RF, horizon 20d, train 750 / test 125)

| | CAGR | Sharpe | MDD |
|---|---|---|---|
| EW 20 names (2016-01-05 … 2026-11-27) | **+25.58%** | 1.33 | −32.56% |
| SPY, same window | +14.37% | 0.84 | −33.72% |
| **selection gap** | **+11.21 pp** | +0.49 | — |

Simply owning these 20 names equal-weighted beat SPY by 11.2 pp/year with a
shallower drawdown. The peer's 15.6% → 19.5% gap is smaller than that, so
**universe selection alone is enough to produce its headline.** No model needed.

Against the correct control:

| | CAGR | Sharpe | MDD |
|---|---|---|---|
| EW ML book (2019-03-26 … 2026-09-08) | **+5.96%** | 0.50 | −22.12% |
| EW buy & hold, same names/dates | **+19.52%** | 0.99 | −35.67% |

- Model minus hold: **−13.57 pp CAGR**
- Per-name paired diff: **−234.4%** mean (sd 338.2%), **t = −3.10**, n=20 names
  (total-return differences over the full OOS window, so the magnitudes are
  dominated by a few names; the sign and the t-stat are the information)
- Probabilities AUC: **mean 0.498**, min 0.471, max 0.520, **0 of 20 above 0.52**
- Independent bets ≈ **93** (1,867 OOS days / 20-day horizon), not 37,500 rows

The model draws down less (it is flat part of the time) and gives up most of the
return. That is a de-risking trade, not an edge — and with mean proba AUC at
0.498 there is no ranking power to build an edge on.

## 4. The lab could not score itself

`--report` reads `resolved.jsonl`, but `resolve_open()` only ran inside
`--cycle`, and `--cycle` refuses to run twice inside 50 minutes. So the ledger
could not acquire a single resolved row without also emitting a fresh batch of
correlated picks — a scoring deadlock that would have hidden itself as
"no data yet" for the whole 30-hour holding window.

Added two read-only modes:

- `--resolve` — close matured TP/SL/time picks, emit nothing
- `--mark` — mark the **open** book to market (unrealized, explicitly labelled
  not-a-result), so the accumulating book is visible before the first exit

### First mark (2026-12-02T17:19Z, 13 picks, ~18 min old)

| family | class | n | WR | mean |
|---|---|---|---|---|
| analyst | EQUITY | 2 | 50.0% | +0.052% |
| fundamental | EQUITY | 2 | 50.0% | +0.017% |
| pattern | EQUITY | 2 | 0.0% | −0.305% |
| pattern | FOREX | 2 | 0.0% | −0.058% |
| technical | EQUITY | 2 | 0.0% | −0.047% |
| technical | FOREX | 2 | 0.0% | −0.026% |
| pattern | CRYPTO | 1 | 0.0% | −0.031% |

All 13 net of cost: WR 15.4%, mean −0.059%. **This is 18 minutes of noise on 13
correlated positions and proves nothing** — the t-stats printed (e.g. −117)
are artifacts of near-zero variance, not evidence. Recorded only so the
accumulation is visible.

## 5. Horizon sweep — no ranking power at any horizon

RF, all 20 names, net 10 bp, current-universe basket:

| horizon | EW ML CAGR | EW hold CAGR | paired t | mean proba AUC | names > 0.52 |
|---|---|---|---|---|---|
| 1d | +4.92% | +19.52% | −3.31 | 0.5031 | 2/20 |
| 5d | +4.42% | +19.52% | −2.59 | 0.4987 | 1/20 |
| 20d | +5.96% | +19.52% | −3.10 | 0.4979 | 0/20 |

The universe premium is identical in all three runs (+25.58% vs +14.37%, +11.21 pp),
which is the expected invariance — it does not use the model. The model result does
not improve with horizon: **3 of 60 name-horizons above a 0.52 probability AUC is
exactly what chance predicts** (≈3 expected at α=0.05 one-sided), and the best single
value (KO, h1 0.537) sits inside that noise. There is no horizon at which the ranking
power the peer's promotion gate needs appears.

## 6. Point-in-time universe — 10.3 of the 11.4 pp was survivorship

New `--universe pit2016`: the 20 largest S&P 500 **issuers by index weight on
2016-05-09** (archived slickcharts page), i.e. membership as it stood at the start of
the test, with `GOOG` dropped as a duplicate share class of `GOOGL` and `FB` traded
under its current ticker `META` (same legal issuer, renamed 2022). That basket
contains `GE`, `T`, `WFC`, `PM`, `DIS`, `PFE`, `VZ` — and **none** of NVDA, AVGO,
MA, V, LLY, UNH.

Equal-weight, same window 2016-05-09 … 2026-11-27, vs SPY:

| universe | EW CAGR | SPY CAGR | selection gap |
|---|---|---|---|
| chosen in 2026 | +25.93% | +14.56% | **+11.38 pp** |
| membership in 2016 | **+15.60%** | +14.56% | **+1.04 pp** |

The 2026-selected basket's entire advantage evaporates when the names are the ones
that were large at the time. **10.3 of the 11.4 pp gap is survivorship selection**,
and the peer's claimed 3.9 pp (19.5% vs 15.6%) is smaller than the 11.4 pp their own
universe choice manufactures. The residual 1.0 pp over 10.5 years with a *deeper*
drawdown (−33.2% vs −33.7%) is indistinguishable from noise.

Model on the PIT basket:

| horizon | EW ML CAGR | EW hold CAGR | paired t | mean proba AUC | names > 0.52 |
|---|---|---|---|---|---|
| 5d | −1.06% | +11.41% | −5.52 | 0.5015 | 3/20 |
| 20d | +0.80% | +11.41% | −5.05 | 0.5053 | 2/20 |

Same conclusion, now without the survivorship subsidy: the model sits flat part of
the time and gives up 10.6–12.5 pp of CAGR against simply holding the basket.

**Caveat on the PIT basket.** Adjusted closes do not reconstruct spin-offs: `GE`
(GEV 2024, Health Care 2023), `T` (WBD 2022) and `PM`'s index history break
price continuity, so those names' 10-year total returns are approximate. That cuts
both ways and cannot create the 10.3 pp difference — but the 1.0 pp residual should
be read as "≈0", not as a measured 1.0 pp.

## 7. Our own 160-cell sweep: 0 admissible cells

Checked the pre-registered asset-class sweep of 2026-12-01T0956Z (160 cells =
20 strategies × 8 asset classes). **0 cells pass the gate; DSR ≥ 0.95 fails all
160** (best 0.461, EQUITY `donchian_20_10`, OOS Sharpe 1.143, p=0.0075). Twelve
cells are blocked only by DSR, and nine of those twelve are EQUITY trend / momentum
— it is one factor, not eight asset classes. Multiplicity requires an annualised
Sharpe ≈ 1.94 against a best observed 1.14. Point estimates are flattering:
109/160 have positive OOS mean but only **19/160** have a positive bootstrap
lower bound. `tools/snoop_audit.py` recomputes 0 above 0.95 from stored cells,
matching. Details: `research/ASSET_CLASS_SWEEP_STATUS_2026-12-02.md`.

## 8. Reproducibility note

`tools/ml_stock_backtest.py` is **not tracked in git anywhere** — not in `main`,
not in the four worktrees, not in any branch. The engine behind the peer's
study exists only as an untracked file on one machine. Committing it here (with
the fixes above) is what makes the result checkable at all.

## Verification

```
python3 -c "import py_compile; ..."                          # all three compile
python3 tools/hourly_multi_edge_lab.py --resolve             # exit 0, closed 0 (nothing matured yet)
python3 tools/hourly_multi_edge_lab.py --mark                # exit 0, 13 rows
python3 tools/survivorship_benchmark.py --limit 2 --horizon 5   # smoke, AUC now probability-based
python3 tools/survivorship_benchmark.py --horizon 20 --model rf # full run -> reports/survivorship_benchmark_h20.json
```

Not verified: model behaviour on horizon 1 — only h5 (2-name smoke) and h20
(full) were run.
