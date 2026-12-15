# Pre-registration — mutual-fund ranking test (H-MF-01)
Written 2026-12-14 ~19:30 ET, BEFORE any return was computed. Paper only.

Question: can we predict which mutual fund will perform best next month from past NAVs?
Universe (28 US mutual funds + SPY, Yahoo adjusted NAV, 11y daily, 2015-12..2026-12):
VFIAX VTSAX VIGAX VIMAX VSMAX VWELX VWINX VGTSX FXAIX FCNTX FBGRX FLPSX FMAGX FSCSX AGTHX AIVSX ANCFX AMCPX AWSHX
ABALX PRGFX TRBCX PRNHX DODGX DODFX FAIRX OAKMX YAFFX. (SEQUX, MAGFX, TGMGX dropped: <11y data.)
Excluded before looking at results: none of the 28.

Rule (single rule, no tuning). At each month-end t: rank funds by 12-1 momentum = NAV(t-1)/NAV(t-13) - 1.
Hold top-3 equal weight for month t+1; rebalance monthly. Cost 5 bps per side on monthly turnover.
Secondary variant (pre-declared): top-1 only.
Benchmarks: EW of all 28 funds; SPY buy-and-hold.
Split: IS months 2017-01..2024-12; OOS 2025-01..2026-11 (23 months).
Metrics: mean monthly, ann. Sharpe (sqrt12), cumulative, max drawdown, t-stat of mean monthly excess vs EW,
bootstrap 95% CI (10,000 resamples) on mean monthly excess vs EW.

Gates (pre-declared, because n is monthly): verdict PROVEN only if OOS mean monthly excess vs EW has a bootstrap
95% CI excluding zero AND the OOS sign matches IS AND OOS excess > 0 in at least 60% of months.
Anything else = NOT_PROVEN; the test is structurally under-powered (n=23 OOS months) and the page will say so.
