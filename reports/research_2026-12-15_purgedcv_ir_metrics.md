# Research: (A) Purged/Blocked Cross-Validation, (B) Information Ratio Gates
Date: 2026-12-15 · Scope: retail quant program (1859 daily entries, 21-day hold, 106-trial registry, forward ledgers)

**Verification note:** websearch was unavailable this session (HTTP 402 quota), so formulas were verified against primary sources fetched directly: the mlfinlab implementation of AFML Ch. 7 (Snippet 7.1, p.106), Wikipedia's Information Ratio and Sharpe Ratio articles, and the Newey–West article. Sources are cited inline as URLs.

---

## TOPIC A — Purged and blocked cross-validation

### Definitions
- **Purged K-fold CV:** before scoring a test fold, remove from the *training* set every sample whose **label interval overlaps any test label interval**. Each sample carries an information range `[t0, t1]` (entry → exit). mlfinlab's `PurgedKFold` (AFML Snippet 7.1): "The train is purged of observations overlapping test-label intervals. Test set is assumed contiguous (shuffle=False)" — https://github.com/hudson-and-thames/mlfinlab/blob/master/mlfinlab/cross_validation/cross_validation.py
- **Embargo:** after purging, drop an additional `pct_embargo` fraction of samples from training *adjacent to* the test block (both sides), to absorb **serial correlation** in features/labels that purging alone doesn't catch. AFML's default rule of thumb is **1% of the sample** (raise it when labels/features are strongly autocorrelated, e.g. daily financial data).
- **Blocked / rolling (combinatorial) CV:** folds are contiguous calendar blocks, never shuffled; expanding or sliding train windows. Leak-free by construction *provided* a purge gap is still placed at the boundary when train labels can reach into the test window.

### Why standard K-fold leaks
With shuffled folds, training sample at day `t` has label computed over `[t, t+21]` and test sample at day `t+1` has label over `[t+1, t+22]`: **20 of 21 return days are identical**. The model is trained on ~95% of the test label's outcome → OOS scores are circular. Leakage size grows linearly with hold length.

### Formulas
- Purge length: `P >= max_label_span = L` (the holding period) on **each** side of every train/test boundary — formally drop train samples with `t0 ∈ [test_start − L, test_end + L]`.
- Embargo: `E = max(0.01 × N, L)` when labels are serially correlated; `0.01 × N` suffices for weakly correlated data.
- Design effect for overlapping holds: `DE ≈ sqrt(L)` (their measurement) → `n_eff = n / DE`-ish; t-stats computed naively are inflated by `sqrt(n/n_eff)`.

### Worked example — 21-day hold, daily entries (this program)
- **Purge = 21 trading days** of training samples before each test block, and **21 trading days** of test samples before training resumes (expanding windows).
- **Embargo:** `0.01 × 1859 ≈ 19 trading days ≈ 21 days`. Conveniently, the 1% rule and the label span coincide here → **adopt embargo = 21 trading days** (also covers the strong autocorrelation of daily crypto/equity labels).
- **Cost:** 10-fold purged CV discards ≈ `2 × 21 × 10 = 420` entries ≈ **23% of 1859**. Blocked/rolling with 2 boundaries discards only ~42–84 entries (2–4%).
- **Effective sample size is unchanged by purging:** nominal 1859 → **n_eff ≈ 127** (program's own measurement, DE ≈ sqrt(21)); naive t-stats are overstated by `sqrt(1859/127) ≈ 3.8×`. A 10-fold test fold of ~186 entries has **n_eff ≈ 13** → per-fold Sharpe/WR estimates are nearly noise; prefer fewer, larger blocked folds (or CSCV for PBO) over 10-fold purged K-fold.
- **Entry-date clustering fix:** group split by entry date — all entries opened on the same day must land in the same fold (purge then applied on date boundaries).

### Mapping to existing tools (read-only audit)
1. **`alpha_engine/walkforward_validator.py`** — `walk_forward_validate()` is contiguous rolling (train=20, test=10, step=5) but **does NOT purge**: train abuts test at index `i+train_size` (line 102–103), and with daily entries the last 21 train trades' labels overlap the test window. Also `step=5 < test_size=10` → **test windows overlap 50% between folds**, so fold metrics are correlated. No `purge`/`embargo` string exists anywhere in the file.
2. **`alpha_engine/rigorous_backtest_harness.py` & `strategy_verification_engine.py`** — have `purged_walkforward` but purge is `purge_pct=0.05` **of fold size**, not of label span: with n_splits=8, fold ≈ 232 → purge ≈ 11 days < 21-day hold → **still leaks**. Embargo 2% ≈ 5 days < 21.
3. **`alpha_engine/ml_engine_v2.py`** — `TimeSeriesEmbargoSplit(embargo_days=7)` < 21-day hold → leaks.
4. **`alpha_engine/anti_overfit_validator.py` → `cpcv_pbo`** (used by `tools/copy_trading_validation_gate.py`) is already combinatorial purged CV — verify it purges against `t1` label spans, not fixed percentages.
5. **M-107 registry:** purge/embargo parameters belong in the pre-registration so a validation run is reproducible.

### Pitfalls
- **Purging is not a multiplicity cure.** 106 unique hypotheses still require DSR/PBO (already in `copy_trading_validation_gate.py`); purging fixes *leakage*, DSR fixes *selection bias*.
- **Over-purging under-powers folds** — a purge of L=21 on both sides of 8+ splits of a short ledger can delete >25% of samples; if `L` is large relative to the ledger, reduce K (use 3–5 blocked folds).
- **Prefer blocked/rolling CV** when the ledger is long enough to give big contiguous test blocks (this program: 1859 entries → blocked is better); purged K-fold matters most when data are scarce and you need every test sample.

### Adoption checklist
1. In `alpha_engine/walkforward_validator.py`: purge the last **21 entries** (trade-index units, daily) of `train_pnls` before scoring `test_pnls`; set `step >= test_size` (or report fold correlations) to kill 50% test-window overlap.
2. In `rigorous_backtest_harness.py` / `strategy_verification_engine.py`: change `purge = max(purge_pct * fold_size, label_span)` and `embargo = max(embargo_pct * fold, 0.01*N)` — i.e. **floor both at 21 days**.
3. In `ml_engine_v2.py`: raise `EMBARGO_DAYS` from 7 to **21**.
4. In `anti_overfit_validator.py`: assert purge uses each sample's `t1 − t0` span (add a unit test: synthetic labels with span 21 must lose all overlapping train rows).
5. In the M-107 registry schema: record `purge_days`, `embargo_days`, `fold_type` (blocked/purged/CSCV) per harness run.
6. Report **n_eff alongside n** (n/DE) in every gate output so 1859 is never read as 1859 independent trials.

---

## TOPIC B — Information Ratio metrics

### Definitions
- `IR = E[Rp − Rb] / σ(Rp − Rb)` = active return / tracking error (ex-post uses realized means) — https://en.wikipedia.org/wiki/Information_ratio . Ex-ante (expected) IR uses forecasted active return and TE; always label which one you report.
- **Annualization:** `IR_ann = IR_period × sqrt(252)` (daily) or `× sqrt(12)` (monthly) — the ratio of annualized terms; the numerator's arithmetic annualization is an approximation (Wikipedia, citing Bacon/Mirabelli).
- **t-stat:** for N independent periods at the measurement frequency, `t ≈ IR × sqrt(N)`; equivalently `t ≈ IR_ann × sqrt(years)` — the same relation Wikipedia states for the Sharpe ratio ("the t-statistic will equal the Sharpe Ratio times the square root of T"), which the IR inherits as its risky-benchmark generalization (https://en.wikipedia.org/wiki/Sharpe_ratio).
- **Standard error:** `SE(IR_ann) ≈ sqrt((1 + IR²/2) / T_years)` (Lo 2002 form for the Sharpe ratio, applied to excess returns; https://doi.org/10.2469/faj.v58.n4.2453).
- **PSR/mPE:** the Probabilistic Sharpe Ratio replaces the normal SE with a skew/kurtosis-adjusted one — same machinery on excess returns gives Probabilistic IR; the **DSR** (deflated, Bailey–López de Prado) adds the trials penalty. Their excess-DSR for ETF slot 4 is the multiplicity-aware sibling of the IR t-stat — report both, they answer different questions.

### Why IR is the right gate for the ETF row — and why n≥36 is nowhere near enough
Gate: "IR ≥ 0.5 vs SPY at n ≥ 36 monthly closes."

- **Power (80%, two-sided α=0.05):** `n ≥ 12 × ((1.960+0.842)/0.5)² = 12 × 31.4 = 377 months ≈ 31 years` (known TE); with the `(1+IR²/2)` variance term: **≈ 424 months ≈ 35 years**. Monthly IR = 0.5/sqrt(12) = 0.144 per month — a genuinely tiny signal.
- **At n = 36:** `t = 0.5 × sqrt(36/12) = 0.87` → **power ≈ 14%**. 95% CI half-width = `1.96 × sqrt(12/36) × sqrt(1+0.5²/2) ≈ 1.17` → observed IR 0.5 ⇒ CI **[−0.67, +1.67]**. The gate can only kill catastrophic failures (observed IR < −0.67), not distinguish 0.5 from 0.
- Break-even (CI excludes 0 when the estimate is exactly 0.5): **n ≈ 185–206 months**. CI half-widths: n=36 → ±1.17; n=100 → ±0.69; n=200 → ±0.49; n=377 → ±0.36.
- Practical implication: **n≥36 stays as a "reporting floor", not a pass bar** — and a 36-month gate should be worded as a screen, never "validated".

### Failure modes
1. **Small-TE inflation:** IR is a ratio with estimated denominator; `E[1/TE_hat] > 1/TE` (Jensen) → low-TE strategies look better than they are. Report TE itself and its CI.
2. **Non-normal returns:** fat tails understate SE → use PSR-style adjustment or block bootstrap.
3. **Benchmark choice:** IR vs SPY, vs T-bill, vs sector ETF can disagree sign; name the benchmark per row and never mix.
4. **Beta-1 disagreement:** for `Rp = β·Rm + α`, excess return = `α + (β−1)Rm`; at β≈1, **IR = mean(α)/sd(α)** — pure alpha-volatility ratio. A buy-and-hold SPY clone has Sharpe ≈ 0.5 but IR ≈ 0; a levered market portfolio has high Sharpe, IR ≈ 0 (or negative costs). Always report Sharpe and IR together with beta.
5. **Overlapping marks:** a 21-day hold marked monthly means adjacent monthly excess returns share nearly all holdings → autocorrelated errors → naive SE too small. Use **Newey–West HAC SEs** (Bartlett kernel, lag `L`; `L ≈ T^{1/4}` ≈ 2 at n=36, minimum lag 1) — https://en.wikipedia.org/wiki/Newey%E2%80%93West_estimator .

### Recommended IR reporting spec (forward slots, `reports/forward_observations.jsonl`)
Per slot, monthly: named benchmark (SPY / BTC-USD / etc.) → excess series → `IR_ann`, **NW-lagged SE (lag 1–2)**, 95% CI, NW t, n, beta, TE, plus the existing excess-DSR.

**Kill rule (exact wording):** *"At n ≥ 36 monthly closes: KILL if the upper bound of the 95% Newey–West CI of annualized IR vs [benchmark] is below 0.5. PASS only if the lower bound is above 0 AND the point estimate is ≥ 0.5. Otherwise UNDECIDED — keep accruing observations; UNDECIDED is never reported as pass. Excess-DSR ≥ 0.5 remains a separate required gate (multiplicity); IR CI alone never promotes a slot."*

### Adoption checklist
1. Add an `ir_monthly` block (IR_ann, NW SE lag=2, CI, t, n, beta, TE) to the forward-slot report generated from `reports/forward_observations.jsonl`.
2. Rewrite the ETF-row gate text from "IR≥0.5 at n≥36" to the three-state kill/pass/UNDECIDED wording above; n≥36 = reporting floor only.
3. In `tools/copy_trading_validation_gate.py`: print the IR CI next to the existing DSR/PBO columns (they cover sampling error vs multiplicity respectively).
4. Compute NW SEs via `statsmodels` HAC on the monthly excess series; add a test that an autocorrelated synthetic series yields a wider SE than OLS.
5. Report Sharpe + IR + beta together on every class row to expose beta-1 disagreements (already flagged as "no benchmark-matched IR" in `docs/edge_research/26_FINAL_RANKED_LIST_2026-11-23.md`).
6. Where monthly n is structurally < 36, publish daily excess IR with NW lag ≈ 21 (hold span) as *supporting* evidence, clearly marked as non-gating.
