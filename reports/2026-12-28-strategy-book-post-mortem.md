# Strategy book post-mortem - 2026-12-28

**Verdict: the statistical-validation red is a true negative, not a pipeline bug - and since
2026-12-27 the job has been failing for a second, different reason (the 1,000-signal floor)
that hides the verdict entirely.**

- **Input:** `alpha_engine/data/closed_picks.json` at `origin/main` = `aa8a76e7c0cf` (502 rows).
- **Unit / basis:** per-trade `pnl_pct` converted to fractions with `alpha_engine.pnl_units.to_fraction`;
  **per trade, gross** of commissions and slippage (the column carries no cost model), arithmetic
  (non-compounded) sums.
- **Validator:** `statistical_validator.py` at the same sha, seed 42, 10,000 bootstrap and
  10,000 Monte-Carlo resamples.
- Every number below is reproducible with the commands in the last section.

## 1. Two reds wearing one name

| Date (UTC) | Run | Rows loaded | What failed |
|---|---|---|---|
| 2026-12-25 | 51741132142 | 1,771 | the **verdict** (Sharpe -4.677 on the then-current book) |
| 2026-12-27 | 52033214750 | 502 | `::error::only 502 signals, need 1000` - verdict never ran |
| 2026-12-28 | 52197148389 | 533 | `::error::only 533 signals, need 1000` - verdict never ran |

The floor is a legitimate guard (`--min-signals`, default 1000, and the workflow's own comment says
lowering it is "not recommended"). But the input file is now permanently below it in quiet periods,
so the daily job is red for a reason that says nothing about the book. Anyone reading the red as
"the book failed validation" is right for the wrong reason; anyone reading "the floor failed" misses
that the book fails the verdict too.

## 2. The verdict, computed on today's file with the floor bypassed

Local run: `--min-signals 1 --allow-invalid` (the same code path, n unchanged):

| Metric | Value |
|---|---|
| Sample size | 502 (0 rows dropped - every row had a numeric `pnl_pct`) |
| Mean / median per trade | **-1.754% / -2.000%** |
| Std dev | 7.715% |
| Sharpe (per-trade x sqrt 252) | **-3.610** |
| Profit factor | **0.359** |
| Win rate | **22.31%** |
| Sum | -880.7 percentage points |
| PSR (P[SQ > 0]) | **1.37e-13** |
| Bootstrap 95% CI of Sharpe | **[-5.625, -1.969]** |
| Monte-Carlo percentile | 54.4% (bar: > 95); `prob_profit` = **0.0** of 10,000 paths |
| Skew / kurtosis | 0.37 / 37.8 |
| Checks passed | **1/4** |

Two notes on the checks. The one that passes is `n >= minimum_sample`, and `minimum_sample_size()`
returns **1** at this precision - a check that cannot fail, so the honest count is **0 meaningful
checks of 3**. The Monte-Carlo check resamples **with replacement** (`np.random.choice(...,
replace=True)`), i.e. it bootstraps the book's own returns rather than permuting them; its 54.4th
percentile and `prob_profit = 0.0` still say the same thing: not one resampled path made money.

**This is not noise.** Grouping the 502 trades by symbol (82 symbols, 445 trades in multi-trade
groups), the cluster-robust t of the mean is **-5.68** (naive -6.64, design effect 1.37). The
confidence interval excludes zero in the *losing* direction.

## 3. The entries are worse than random

Brackets cannot create edge: on a driftless walk the gross expectancy of any stop/target pair is
exactly zero, `E[R] = p_TP*(tp/sl) - p_SL = 0` for every geometry. So the informative test is
whether the realised exit mix matches the geometry's own prediction, `p_TP = sl/(sl+tp)`.

- 470 trades carry a valid entry/stop/target triple.
- Expected take-profits under the driftless null: **205.7** (43.8%).
- Observed TP exits: **102** (21.7%).
- Binomial lower tail: **P(X <= 102 | Bin(470, 0.438)) = 9.96e-24**.

The book reaches its target at less than half the rate a coin-flip entry would, with the same
brackets. That is a statement about **direction selection**, not about the bracket geometry - and it
is the single strongest finding here. A long-biased book in a falling tape produces exactly this
signature, so "worse than random" and "bad market beta" are not yet separated (section 7).

## 4. Anatomy

- **Exit mix:** 341 `SL_HIT` (sum -8.15), 34 `SL_HIT_REPLAY` (-1.57), 16 `TIME_EXPIRY`
  (mean **-24.98%**, sum **-4.00**), 100 `TP_HIT` (+4.63), 9 `TP_HIT_REPLAY` (+0.30), 2
  `TRAILING_STOP` (-0.01). 75% of trades exit on a stop.
- **Mass points:** -2.5% x162, -2.0% x129, +3.0% x35, +3.75% x24 - **69.7% of all trades sit on four
  bracket levels**. The median is a bracket, not a distribution. No zero-sentinel problem: exactly
  0 rows carry `pnl_pct == 0`.
- **Fill convention:** stop-outs realise the configured distance almost exactly (median configured
  stop 2.50%, median realised -2.50%), so the book assumes **zero slippage** on stops; real fills
  would make every number above worse. TP rows realise +3.00% against a 2.50% target, which is a
  marker of how those rows are priced and deserves the same scrutiny in the exit resolver.
- **Direction:** LONG 457 trades, win rate **19.47%**, mean -1.879%; SHORT 45, win rate 51.1%,
  mean -0.491%. The book is 91% long.
- **Concentration (sum of losses):** `volume_spike_breakout` n=147, win rate **7.48%**, sum -2.99;
  `macd_rsi_confluence` n=132, win rate 20.45%, sum -1.29. Two strategies carry 199 of 502 trades.
  Symbol: `UUSDT` n=61 win rate **0.0%**; `EURUSDT` n=46 win rate **0.0%** - 107 trades (21% of the
  book) without a single win.
- **Recency:** 2026-08 n=337 (win rate 16.9%), 2026-12 n=114 (40.4%), 2026-07 n=8; 43 rows have no
  parseable timestamp and are unplaceable.

## 5. One execution defect hiding in the tail

`TIME_EXPIRY` is 16 trades (3.2% of the book) but **-4.00 of the -8.81 total (45%)**, averaging
-25% each - some far past their stops. A stop that never fires on a trade that later expires is an
exit-logic defect, not a strategy result: these rows should be resolved against the price at
expiry (and their stops checked against the bar path), not written off at whatever the expiry
mark was. They also drive the kurtosis of 37.8.

## 6. The input is decaying

Row counts of the same file over three days: **1,771 -> 502 -> 533**. `clean_old_picks.py` only
**appends** to `closed_picks.json`, so a wholesale rewriter elsewhere is truncating it. Two
consequences:

1. Every verdict is about a moving window; "Sharpe -4.677" (1,771 rows) and "Sharpe -3.610" (502)
   are not comparable numbers about the same object.
2. With the file below 1,000 in quiet periods, the floor fails by construction and the verdict is
   never even computed on the days it would matter most.

Also observed: the `STATISTICAL_VALIDATION_REPORT.md` committed on main is still the **legacy
static template** (its header literally contains `$(date -u '+%Y-%m-%d %H:%M UTC')`), so the
artifact a reader finds does not reflect the last run at all. Finding the truncating writer and
repairing the report commit are separate, named follow-ups.

## 7. What this does NOT establish

**Selection alpha against buy-and-hold is not measured here.** The picks are 91% long, and until
each trade's window return is compared with the underlying's own return over the same window, "the
strategies are bad" and "the market fell while the book was long" cannot be separated (skill rule 7).
The recipe is ready: pair each pick's return with the symbol's buy-and-hold over
`opened_at -> closed_at` from daily bars, and report the mean paired excess with its clustered CI.

## 8. Power, stated honestly

Required n for the measured effect, `n = 7.85*(sigma/mu)^2` with sigma/mu = 4.40:
**152 trades**. At 502 the book is *over*-powered for the loss it shows - "too small a sample" is
not available as an excuse. For a useful **+5bp per trade** the requirement is
**~186,900 trades** - unverifiable at any realistic n, which is why bracket retuning will never
prove anything.

## 9. What not to do

- Do **not** lower the floor to make the job green - it would re-enable a verdict that is already
  failing on 3 of 3 meaningful checks.
- Do **not** widen or narrow the brackets: `E[R] = 0` for every geometry on a driftless walk, and the
  measured problem is direction, not geometry.
- Do **not** delete the losing rows, or the two 0%-win-rate symbols, from the input.
- Do **not** re-run with new parameters and call the best cell a finding (new hypothesis, new run id).

## 10. Reproduce

```
git fetch --filter=blob:none origin main
git show origin/main:alpha_engine/data/closed_picks.json > /tmp/closed_picks_main.json
python statistical_validator.py --input /tmp/closed_picks_main.json \
  --min-signals 1 --allow-invalid --report /tmp/report.md --out /tmp/result.json
```

The CI-side evidence is the three runs in section 1 (`gh run view <id> --log`).
