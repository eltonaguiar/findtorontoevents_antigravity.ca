# R10 — Cross-asset correlation guard (2026-12-15)

Implements the OVERALL Section 4 R10 rule:

> Every candidate reports factor betas (SPY, HYG, TLT, GLD, carry); pairwise
> corr > 0.6 => merge as one sleeve; correlated trials count once.

## Tool

`tools/correlation_guard.py` (stdlib only, no numpy/pandas):

```
python tools/correlation_guard.py \
  --input docs/review_2026-12-15/correlation_guard_input.json \
  --out   docs/review_2026-12-15/correlation_guard_results.json \
  --threshold 0.6 --min-n 24 --strict
```

Input schema: `required_factors` + `sleeves{name: {periods[{entry, exit, ret, factors{...}}]}}`.
`--strict` exits 2 unless every sleeve has >= `--min-n` aligned periods and every
pair has a defined correlation (so an uncertified candidate cannot silently pass).

The tool emits:
- per-sleeve OLS alpha (bp), factor betas for SPY/HYG/TLT/GLD/CARRY, R², n;
- pairwise Pearson correlation of exit-month sleeve returns with overlap n;
- union-find clusters where |corr| > threshold;
- `independent_trial_count` = number of clusters (correlated trials count once);
- `gate_pass` and explicit `flags` for missing factors / short overlap.

## Snapshot run (2026-12-15)

Input: `docs/review_2026-12-15/correlation_guard_input.json` built from five
`docs/strategy_hub/ledgers/*.csv` sleeves on `origin/main` plus factor returns
measured over each sleeve's own entry->exit windows (SPY/HYG/TLT/GLD adjusted closes
from `antigravity_review_Nov192026/data/etf_daily`, CARRY = long AUD/JPY daily close
proxy from Yahoo, fetched 2026-12-15). Units were normalized via the ledger's
gross/net price ratio (ETF_MOM_126 and ETF_SECTOR_ROT are fractions; HERMES-ETF-MOM63-T3
and ETF-SWEEP-1/2 are in percent units).

Result (`docs/review_2026-12-15/correlation_guard_results.json`): 5 sleeves reported,
**3 independent sleeves**, gate_pass=true, no flags.

Merged cluster (|corr| > 0.6):
- ETF-SWEEP-1 ~ ETF-SWEEP-2: r = 0.8925 (n=239 months)
- ETF-SWEEP-1 ~ ETF_MOM_126_3_42_21: r = 0.6342 (n=63)
- => {ETF-SWEEP-1, ETF-SWEEP-2, ETF_MOM_126_3_42_21} count as ONE sleeve/trial.

Standalone:
- ETF_SECTOR_ROT_63 (closest pair: ETF_MOM_126, r=0.5872 n=58 — below 0.6, flagged as near-threshold in the doc, not merged by the rule)
- HERMES-ETF-MOM63-T3 (pairwise |r| <= 0.22 with the rest; note its unit normalization hinges on the price-ratio check)

Factor betas (OLS with intercept, per sleeve; full values in results JSON):
- ETF-SWEEP-1: SPY 0.777, HYG -0.264, TLT 0.145, GLD 0.229, CARRY 0.010; R² 0.703; n=255; alpha -9.08 bp/period
- ETF-SWEEP-2: SPY 0.752, HYG -0.310, TLT 0.177, GLD 0.227, CARRY 0.010; R² 0.676; n=251; alpha -12.68 bp/period
- ETF_MOM_126_3_42_21: SPY 0.617, HYG -0.121, TLT -0.042, GLD 0.207, CARRY 0.222; R² 0.615; n=83; alpha -27.13 bp/period
- ETF_SECTOR_ROT_63: SPY 0.677, HYG 0.188, TLT 0.019, GLD 0.032, CARRY 0.335; R² 0.713; n=139; alpha -9.20 bp/period
- HERMES-ETF-MOM63-T3: SPY 0.540, HYG 0.416, TLT 0.036, GLD 0.055, CARRY 0.407; R² 0.738; n=99; alpha -2.55 bp/period

All five sleeves load heavily on SPY beta (0.54-0.78): they are not market-neutral.
Observed alpha vs the 5-factor model is negative for every sleeve; this is a factor
attribution screen, not an edge verdict (no benchmark/hold comparison, no forward test).

## Limitations / next actions

- Period returns are per rebalance window; pairwise correlation is computed after
  averaging returns by exit month (approximation for sleeves that rebalance mid-month).
- CARRY is a transparent proxy (long AUD/JPY), not a multi-asset carry index.
- Ledger unit inconsistencies are documented in `gross_over_net_median_ratio`; any
  new candidate should state units and supply the input block before pre-registration.
- The guard does not replace the excess-return DSR gate (R4) or a benchmark proof.
- Use this tool at candidate registration: register only `independent_trial_count`
  trials in the multiplicity denominator, and merge sleeves in one cluster into a
  single sleeve for future forward slots.
