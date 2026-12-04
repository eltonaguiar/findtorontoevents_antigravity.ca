# H-290: H-285's crash gate does not pay for its lost return

Date: 2026-12-04
Pre-registration: `31fd486` (committed before any equity curve was built)
Tool: `tools/h290_et02_crashgate_calmar.py` · Results: `reports/h290_et02_crashgate_calmar_2026-12-04.json`
Verdict: **NOT JUSTIFIED** — the drawdown saving is real but smaller than the return given up

## The question

H-285 (ET-02 plus a crash gate: skip the monthly rebalance when SPY is below its 200d SMA, or
VIX is above its trailing 252d 80th percentile) was rejected on **mean return per trade**
(OOS 0.838% vs base 1.031%). That is the wrong scorecard for a tail-risk tool: a crash gate
is *supposed* to cost mean return and buy back drawdown.

So H-290 asked the right question and fixed its answer in advance: build the **daily
portfolio equity curve** for both books and compare **CAGR, max drawdown and Calmar**. Gate
is justified only if **OOS Calmar rises ≥25%**, **≥75% of CAGR is retained**, and the full
sample agrees in direction.

## Results (daily NAV, 1/3 per name, weights lagged one day, 8 bps per entry, cash = 0%)

| book | window | CAGR | max drawdown | Calmar | Sharpe | ann vol | total |
|---|---|---|---|---|---|---|---|
| base | full | 5.98% | −30.75% | 0.19 | 0.55 | 11.87% | 7.14× |
| base | IS | 3.87% | −24.55% | 0.16 | 0.43 | 10.03% | 2.67× |
| base | OOS | **13.17%** | −30.75% | **0.43** | 0.83 | 16.54% | 2.66× |
| gated | full | 4.24% | −23.76% | 0.18 | 0.53 | 8.60% | 4.07× |
| gated | IS | 3.16% | −21.57% | 0.15 | 0.46 | 7.33% | 2.24× |
| gated | OOS | **7.81%** | −23.76% | **0.33** | 0.70 | 11.83% | 1.81× |

Exposure: base invested 61.9% of days, gated 44.1%.

**Decision:** OOS Calmar 0.43 → 0.33 (**×0.77**, bar ×1.25) and OOS CAGR retains only **59%**
(bar 75%). Full-sample Calmar is flat (0.19 → 0.18). All three pre-registered checks miss.

## Why it fails — the mechanism, not just the number

The gate does exactly what it says on the tin for risk: max drawdown −30.8% → −23.8%, annual
volatility 11.9% → 8.6%. Those are real improvements. But it pays for them with more return
than drawdown:

- It goes to cash **44% of the time**, and the condition (SPY below its 200d, VIX above its
  80th percentile) is **already true after the damage is done**. It exits late and re-enters
  late, so it misses recoveries — including the 2019–2026 stretch where the base earned
  essentially all of its OOS return (13.2%/yr).
- Calmar and Sharpe both fall, not just CAGR, so it is not merely "less leverage" — the risk
  taken per unit of return got *worse*.

In one line: **the gate is a de-risking tool, not a return-to-drawdown improvement.** An
investor who wants lower volatility could still rationally use it (vol falls 28%), but that
is a different objective from the one tested, and it should be sold as "less risk at
proportionally less return", not as a better strategy.

## Honest limits

- **Retrospective.** The price panel and the H-285 trade lists had already been examined, so
  this is a re-analysis on a new metric, not a confirmatory OOS test. Thresholds were fixed
  before the curves were built, which is what stops it becoming a fishing trip, but a pass
  would only have licensed forward paper testing.
- Equity-curve conventions move the answer and are stated in the file header: lagged weights
  (entry-day overnight gap not counted as owned), 0% cash yield, 8 bps per entry. Both arms
  use identical conventions, so the *comparison* is sound even though absolute CAGR is
  sensitive to them.
- A smarter gate (one that reacts to the crash rather than after it, or that re-enters on a
  recovery signal instead of a fixed calendar) is a different hypothesis and would need its
  own pre-registration.

PAPER ONLY. No orders, no capital.
