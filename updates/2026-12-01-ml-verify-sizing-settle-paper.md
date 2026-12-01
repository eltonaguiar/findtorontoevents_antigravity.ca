# Verifying the ML claim, sizing the swap, scheduling settlement, opening the paper ledger

**Date:** 2026-12-01

Five deliverables in one pass. Each one changed a claim rather than restating it.

## 1. The gatekeeper's 0.672 — verified, then downgraded

`research/ML_INVENTORY_2026-11-30.md` records `ml_gatekeeper` as "3,500 picks, 32 feats, CV AUC 0.672",
and I had been quoting that as the strongest ML result in the repo.

**What was broken:** the saved bundle does not load. `joblib.load` raises
`ModuleNotFoundError: No module named 'sklearn.ensemble._gb_losses'` — it was pickled against an older
scikit-learn and the installed version is 1.9.1. So the artifact cannot be re-scored, only retrained.

**What was done:** installed `lightgbm` 4.7.0 from a local wheel (`--no-deps`), then wrote
`tools/research/verify_gatekeeper_cv.py`, which loads the same training data the pipeline uses (live
MySQL, read-only: 3,500 picks, 32 features, 39.6% win rate) and re-measures the AUC with my own folds.

**Result:**

| measurement | AUC |
|---|---|
| claimed pooled | 0.672 |
| reproduced, stratified 5-fold, HistGB | **0.6785** (95% CI 0.660–0.696) |
| reproduced, logistic regression, same folds | **0.6801** |
| time-ordered 70/30 split | **0.6268** |
| per-class gates (what actually filters picks) | **0.5619–0.6299** |

Three corrections follow. (a) The claim reproduces, so it is not fabricated. (b) A logistic regression
matches it, so it is **not evidence for gradient boosting** — my "best ML algorithm = GBM gatekeeper"
ranking was wrong on the mechanism. (c) The number that gates production picks is 0.56–0.63, not 0.672,
and `per_class_gates.json` shows BOND `insufficient_data` (n=12) and FUTURES with a null AUC, with
`leakage_dropped: false`.

## 2. Sizing the swap — the drawdown failure was the prereg's, not the premium's

New: `tools/research/varswap_size_to_tail.py` → `research/VAR_SWAP_SIZING_2026-12-01.md`.

Constant scaling cannot change Sharpe, so it is a pure return-for-tail trade. The useful comparison is
at equal drawdown:

| structure | annual return at -50% additive MDD | Sharpe |
|---|---|---|
| variance swap | **8.86%** | 0.586 |
| put spread, modelled credit | 18.81% | 1.179 |
| put spread, single-day credit | 6.44% | 0.513 |
| put spread, 168-chain median credit | **2.06%** | 0.204 |

At the only measured credit the swap pays 4.3x the spread at the same survivable drawdown. Against
modelled credit the spread still wins — which is why the ordering depends entirely on which credit
number is real, and the measured ones put the swap ahead.

Walk-forward sizing: a fraction of 0.1365 fitted on 2007–2019 gives 9.28%/yr, Sharpe 0.685, MDD
−21.08% out of sample. Vol targeting adds +0.045 Sharpe OOS, which is noise.

## 3. Settlement is scheduled

New workflow `.github/workflows/varswap-ledger-settle.yml`: cron `20 3 1-8 1 *` (Jan 1–8 2027) plus
`workflow_dispatch`, runs `varswap_ledger_resolve.py --refresh --asof 2026-12-31`, commits the ledgers
with `[skip ci]`, and exits without committing if the rows are not yet resolvable. Early runs on Jan 1
are expected no-ops because the December close does not exist yet; the job does not fabricate a mark.

## 4. A paper ledger that is honest by being empty

New: `tools/research/varswap_paper_trade.py` + `research/paper_trades_varswap.jsonl`.

The ledger holds one record: the rules, registered at `2026-12-01T03:00:00Z` before any ticket exists.
Entry only when the sealed gate fires (it is **off**: vrp_pct 0.004, VIX 22.08, RV20 32.08), size
13.65% of paper capital, TP +50%, SL −50%, marked on expected settlement, kill switch after two
consecutive losses. `--check` currently reports `gate_on: false` and opens nothing.

This matters because it is the difference between a ledger and a narrative: there are zero tickets and
zero outcomes, and the file says so.

## 5. Peer review, and the two tests it was right about

Five models ranked the M-108 cross-asset programme against this one: **5 of 5 preferred this approach**,
all naming R²=0.87 on a volatility level as persistence tautology and IC 0.971 as implausible outside a
persistence target. Full record and the dispatch failures (every frontier CLI was out of credit or
expired) in `research/SUBAGENT_REVIEW_2026-12-01.md`.

I adopted their two concrete suggestions rather than filing them: `tools/research/varswap_robustness.py`

| test | result |
|---|---|
| block permutation of the gate (2,000 draws, 6-month blocks) | **p = 0.2449** — the gate's month selection is not distinguishable from random |
| deflated Sharpe, 14 variants in the family | **0.8452** — 84.5% probability the true Sharpe exceeds zero |

The first is a downgrade: the sealed gate has no demonstrable selection value. The second is a
tightening: the premium survives deflation, at 84.5% rather than the certainty a raw Sharpe implies.

## Verification

- `py_compile` clean on all four new scripts; every script run to exit 0.
- `verify_gatekeeper_cv.py` prints the live data load ("Loaded 3500 real closed picks (1385 wins, 2115
  losses, 39.6% WR)"), which is what makes the reproduction checkable rather than asserted.
- Sizing table is monotonic in the credit multiplier and in the target MDD — the sanity condition a
  haircut must satisfy.
- Workflow YAML parses (`yaml.safe_load`), triggers `['schedule', 'workflow_dispatch']`.
- `varswap_paper_trade.py --status` reports `open 0 closed 0` and states there is no forward evidence;
  `--check` reports the gate off and opens nothing.
- Permutation and deflated-Sharpe numbers are seed-fixed (11) and recomputable.

## Limitations, stated plainly

- **No forward test exists yet.** Everything above is backtest or verification of a backtest. The only
  prospective artefacts are the two 2026-11-30 ledger rows (settle 2026-12-31, 0 of 21 trading days
  elapsed at last check) and an empty paper ledger.
- The chain calibration window is nine months, so the credit column is a bound, not a backtest.
- The five-model panel is small open models with no access to the data; its agreement is not evidence.
- `lightgbm` was installed into the venv (additive, `--no-deps`); `catboost` is still absent.
