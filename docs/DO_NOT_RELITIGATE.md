# DO NOT RELITIGATE (BINDING)

Refuted hypotheses for this repo. **No re-testing without meeting the documented
revisit condition.** Every entry must carry `(asset_class | n | timeframe)` per the
hard rules, plus the failure mode (H1-H10 taxonomy, see
`docs/MONEY_READY_V3_SCHEMA_ADAPTATION.md`).

An entry with no revisit condition stays forever.

## Refuted Hypotheses

| Date | Hypothesis | Result | Failure mode | Revisit condition |
|---|---|---|---|---|
| 2026-12-19 | Donchian 20/10 (8 coins, 2020-07-13..2026-12-19, daily, 26bp RT) is a promotable edge | OOS-40% PF 1.18 at n=101 (full PF 1.42); DSR passes at measured M_eff | H2 backtest-only artifact | A NEW pre-registered OOS window, or forward-lane n>=100 with PF 95% CI lower bound > 1.15 |
| 2026-12-19 | H-119 forward ledger as-is | Net +0.152% per trade, t=1.02, PF 1.1295, maxDD -63.8%, DSR 0.5206, ruin p=0.54 | H2 | Only via the pre-registered trailing-20 test (PR #2490, forward start 2026-12-19T18:20Z) - never by re-reading the old ledger |
| 2026-12-19 | H-229 crypto carry (basis_carry `abs_spread*3*365*100`, no capital denominator) | DSR 0.85, PBO 0.35; after costs at 60/90/180/365d: -0.07/+0.80/+1.66/+2.10 %/yr vs 4.36% T-bill | H10 cost model + H2 | Capital-denominated basis fixed AND >= 30d of forward marks |
| 2026-12-19 | "WR 95-100%, PF up to 365" strategy claims | TP_HIT rows are WON by construction: CRYPTO TP_HIT n=9,662 WR 99.68% PF 24,960; SL_HIT n=16,502 WR 0 | H1 measurement error | Never. Judge on non-capped rows or R-multiple expectancy instead |
| 2026-12-19 | Backfill rows may count in WR/PF/DSR/stability math | 21.1% of resolved rows contaminated (7,669/36,388); FOREX PF 2.03 -> 1.02 after quarantine | H1 measurement error | Never. Quarantine is permanent (PR #2482) |

## How to add an entry

1. The hypothesis must have been run under a pre-registered batch (rule + kill
   criteria frozen before looking).
2. Record the exact gate numbers that failed, not a verdict string.
3. Name the failure mode (H1-H10). If it is H1, fix the measurement first and do
   not add an entry for the strategy itself.
4. Write a revisit condition that a future agent can objectively check. "Maybe
   with more data" is not a revisit condition.
