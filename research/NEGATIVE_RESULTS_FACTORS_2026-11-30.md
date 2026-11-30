# Negative results — equity factors, 2026-11-30

All tests below were sealed before running (see `phase2_prereg_2026-11-29.md`), use a 60/40 chronological
split with a purge, and require **|t| ≥ 2.8 in both halves** unless stated. Costs are net (24 bp round trip
for long/short pairs; 12 bp single-leg). Source JSONs are cited per row.

## Cross-sectional factors (49-name US large-cap panel, 2010+)

| Factor | Signal / book | n | Mean net | t (IS / OOS) | Verdict | Source |
|---|---|---:|---:|---:|---|---|
| 12-1 momentum | long winners / short losers, monthly | 190 mo | +23.1 bp/mo | 0.47 (0.76 / −0.27) | REFUTED | `T203_MOMENTUM` |
| Low volatility | long low vol / short high vol | 200 mo | −151.3 bp/mo | −2.90 (−2.94 / −1.63) | REFUTED | `T204_LOWVOL` |
| 1-month reversal | long losers / short winners | 201 mo | −64.8 bp/mo | −1.71 (−0.68 / −1.42) | REFUTED | `T205_REVERSAL` |
| Beta (BAB) | long low beta / short high | 193 mo | −119.7 bp/mo | −2.05 (−1.54 / −1.37) | REFUTED (slope +1.33) | `T232_BETA` |
| Idiosyncratic vol | long low IVOL / short high | 191 mo | −172.0 bp/mo | −3.85 (−3.04 / −2.39) | REFUTED (inverted; OOS fails) | `T233_IVOL` |
| ETF TSMOM | 12m sign, long/short | 293 mo | +32.2 bp/mo | 1.89 (1.65 / 0.93) | REFUTED | `T235_TSMOM` |
| ETF MA trend | SMA50 vs SMA200 | 295 mo | +29.2 bp/mo | 1.65 (1.43 / 0.77) | REFUTED | `T236_MA_TREND` |
| Cross-asset TSMOM | pooled asset-months | 4,116 | −44.4 bp | −0.29 (−1.19 / +0.88) | FAIL (low power) | `T238_XASSET_TSMOM` |
| Cross-asset SMA200 | pooled asset-months | 4,525 | −136.5 bp | −0.70 (−0.89 / +0.28) | FAIL | `T239_XASSET_MA200` |
| Long-panel TSMOM | FX 2003+/BTC 2014+/fut 2000+ | 5,789 | +42.3 bp | 1.33 (−0.11 / 1.50) | FAIL | `T242_LONGPANEL_TSMOM` |
| Long-panel SMA200 | same | 5,891 | +38.7 bp | 0.97 (−0.24 / 1.06) | FAIL | `T243_LONGPANEL_MA200` |
| Vol-adjusted momentum | 49 stocks | 190 mo | +15.6 bp/mo | 0.36 (0.61 / −0.30) | FAIL | `T245_VAM` |
| Crypto carry+trend | funding + trend | 70 mo | +508.2 bp/mo | 1.58 (1.36 / 0.77) | FAIL | `T246_CARRY_TREND` |

## Fundamental factors (EDGAR PIT, 2010–2026, quarterly)

| Factor | Construction | n | Mean net | t (IS / OOS) | Verdict | Source |
|---|---|---:|---:|---:|---|---|
| Quality ROE | TTM NI / mean equity quintiles | 66 q | −168.9 bp/q | −1.10 (−0.30 / −1.55) | REFUTED | `T189_QUALITY_LONG` |
| Book-to-price | equity/shares ÷ raw price | 66 q | −405.2 bp/q (corrected) | −2.66 (−3.36 / −0.04) | REFUTED | `T191_VALUE_PB_UNADJ` |
| Earnings yield | TTM NI / market cap | 66 q | −405.5 bp/q | −2.45 (−2.21 / −0.97) | REFUTED | `T192_EARNINGS_YIELD` |
| Gross profitability | TTM GP / assets | 65 q | −238.5 bp/q | −1.45 (−0.90 / −1.20) | REFUTED | `T195_GP_A` |
| Asset growth | A_t/A_{t−4} − 1 quintiles | 65 q | −179.5 bp/q | −1.52 (−1.65 / −0.47) | REFUTED | `T200_ASSET_GROWTH` |
| Sloan accruals | balance-sheet accruals / assets | — | — | — | **BLOCKED** (tax tag coverage 21/49) | `T201_ACCRUALS_BLOCKED` |
| PEAD (annual SUE) | 10-K SUE quintiles, 3-month hold | 24 dates | +88.0 bp | 1.65 (1.31 / 1.04) | UNDERPOWERED | `T208_PEAD_ANNUAL` |
| PEAD (quarterly SUE) | quarterly SUE, 60-day hold | 1,096 events | +67.9 bp | 1.28 (1.22 / 0.39) | REFUTED | `T210_PEAD_QUARTERLY` |
| Insider net-buying | monthly (buys−sells)/mktcap quintiles | 208 mo | −95.5 bp/mo | −2.99 (−2.82 / −1.32) | REFUTED (wrong sign) | `T207_INSIDER` |
| Quality ROE (v2 corrected) | literal 4-quarter-row TTM NI | 66 q | −151.3 bp/q | −1.17 (0.18 / −2.33) | REFUTED | `T214_QUALITY_V2` |
| PEAD (v2 corrected) | 10-K cohorts | 0 cohorts / month n=118 | −130.5 bp | −0.87 (0.20 / −1.56) | UNDERPOWERED/REFUTED | `T215_PEAD_V2` |

> T214 variant note: the −151.3 bp/q, t −1.17 headline is the **literal 4-quarter-row** variant
> (`results.sealed_literal_split`); the **duration-safe reconstructed true-TTM** variant is 65 q,
> **−194.05 bp/q, t −1.421** (also REFUTED). Label and number must come from the same variant.


## Macro / volatility

| Result | n | Mean net | t (IS / OOS) | Verdict | Source |
|---|---:|---:|---:|---|---|
| VIX/VIX3M stress long-ETF | 247 | −2.4 bp | −0.14 (−0.29 / +0.08) | REFUTED | `T218_VIX_SLOPE` |

## Other asset-class results already closed

| Result | Finding | Verdict | Source |
|---|---|---|---|
| Sentiment (ETF fear-long) | sealed PASS then withdrawn; CBOE replication p≈0.50, VIX p .31/.13 | WITHDRAWN | `T141`, `T147` |
| FX RSI divergence | direction negative, magnitude implementation-dependent (t −2.84 vs −5.66) | REFUTED / direction-only | `T171` |
| Crypto RSI divergence | direction negative, t −1.09…−2.91 vs −3.32 | REFUTED / direction-only | `T175` |
| Futures roll yield | deferred-spread proxy only | REFUTED | `T185` |
| Volatility targeting | Sharpe Δ CI spans zero in both windows | REFUTED | `T159`, `T173` |
| ORB (ETF/FX/stocks/crypto) | gross ≈ 0; cost-driven negative | REFUTED | `T112`, `T176` |

## Added 2026-11-30 — T250 / T251 (preregistered: `research/prereg_T250_T251_2026-11-30.md`)

| Factor | Signal / book | n | Mean net | t (IS / OOS) | Verdict | Source |
|---|---|---:|---:|---:|---|---|
| Persistence (hit-rate) | share of last 36 months positive; long top / short bottom third | 335 / 224 mo | −90.0 bp/mo IS, −48.2 bp/mo OOS | −3.46 / −2.08 | REFUTED (long leg −37.2 / −18.2 bp/mo **vs universe**) | `T250_PERSISTENCE` |
| Earnings acceleration | Δ(YoY NI growth), filing-month cohorts, 60d hold | 64 / 44 cohorts | −71.4 bp IS, +272.3 bp OOS | −0.76 / +2.37 | REFUTED (fails IS; OOS +187.5 bp vs universe, t 3.05, 44 overlapping cohorts) | `T251_EARN_ACCEL` |

> T250 note: the raw long-only line (+1.38%/mo OOS) is **beta** — the equal-weight universe made
> +1.56%/mo over the same months. Consistently-up names are a low-vol signature (see T204/T216).
> T251 note: no consensus estimates exist in the cache, so "beat earnings" is not measurable; this
> is growth acceleration. Full write-up: `research/T250_T251_RESULTS_2026-11-30.md`.

## What survives

- No cross-sectional or fundamental factor passes.
- The only statistically robust results are **negative** (ORB cost drag; RSI‑divergence direction), and even those
  are not deployable (inversion still loses after cost).
- Trial ledger: **N=569**, reconciled from the DB — `N_sharpe_is` 399 + `N_null_is` 160 = 559, and `by_family` / `by_run_id` / `by_source` each sum to 559; Bonferroni 3.921845, DSR‑95 3.745152, expected-max 2.947372, `kept=0` (`trial_ledger.local_summary.json`).

## Method notes and caveats

- Survivorship: the 49-name panel is today’s large caps; results are not survivorship-free.
- Data: EDGAR PIT by filing date; quarterly NI derived by YTD differencing. Provenance for the annual-row check is
  the `ttm_validation` blocks in `T183` (870/872 annual 10-K rows on a fiscal-year end) and `T189` (1861/1864), with
  the few mismatches listed there; the earlier 758/863 claim has no result-JSON artifact and is withdrawn.
  Split-consistent prices for book/value tests.
- Multiple testing: every added test raises the Bonferroni/DSR bar. F011 (t=3.16) and commodity bollinger (t=2.96)
  exceed the lower expected-max reference (2.947372) but stay below the Bonferroni (3.921845) and DSR-95 (3.745152)
  gates.
- Reproduction: T147, ORB and vol-target reproduce exactly; T141's n/mean/t reproduce but its randomization p is
  sidedness-sensitive (reported one-sided 0.50 vs reproduced one-sided 0.286 / two-sided 0.44). RSI-divergence
  magnitudes do not reproduce, and **T216 low-vol magnitude is also definition-sensitive (−69.9 vs −151.3 bp/mo)**.
| Earnings acceleration, non-overlapping | same signal; cohorts kept only when holding windows are disjoint | 22 / 16 cohorts | −32.4 bp IS, +251.1 bp OOS | −0.22 / +1.15 | REFUTED (overlap-corrected: OOS excess +205.3 bp, t 1.82; OOS n=16 < prereg floor 20) | `T251B_NONOVERLAP` |
