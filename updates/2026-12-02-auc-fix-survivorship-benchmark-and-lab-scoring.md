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

## 5. Reproducibility note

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
