# Four-market V2 gate, benchmark corrected — and why there is no best-of-four answer

Supersedes the "is the premium a US artefact?" section of
`research/VAR_SWAP_MULTI_INDEX_2026-12-01.md`. Engine:
`tools/research/varswap_multi_index_v2.py` → `research/VAR_SWAP_MULTI_INDEX_V2_2026-12-01.json`.

## Two defects in the first run

1. **Benchmark over the wrong window.** `varswap_multi_index.py` read
   `oos.get("first", "2007-01-01")`, but `stats()` emits no `"first"` key, so the default always
   fired: every buy-and-hold Sharpe covered 2007→2026 while the strategy covered 2020-01→2026-10.
2. **No clause was actually evaluated.** The first run reported only "beats own buy-and-hold" and
   then the write-up treated the one market clearing `t ≥ 2` as evidence about the premium. That is
   a best-of-four selection, not a test.

## How the selection problem is handled here

- The **sealed five clauses** from `var_swap_forward.py` are applied to each market separately, with
  **that market's own buy-and-hold** as the benchmark for both the Sharpe clause and the
  `1.5 × benchmark drawdown` clause.
- The inference is taken from the **count** of markets passing, not from the best market.
- **Bonferroni** over the four markets tested: at `α = 0.05` the per-market threshold is
  `p ≤ 0.0125`, i.e. `|t| ≥ 2.498`.
- An **equal-weight four-market sleeve** is reported as a single pre-specified portfolio, since a
  basket is not a choice among four.

**Benchmark convention.** The sealed engine compared a monthly additive strategy Sharpe against a
**daily** (`√252`) benchmark Sharpe, and an additive strategy drawdown against a **compounded**
benchmark drawdown. Both are mismatches. The primary table below uses monthly additive on both sides;
the sealed convention is reported alongside in the JSON and the clause verdicts turn out identical
for all four markets, so the choice does not drive the result.

## Per-market result (OOS 2020-01-31 → 2026-10-30, 82 months, net of 0.75 vol pts)

| Market | V2 Sharpe | ann % | MDD % | t | B&H Sharpe | B&H MDD % | 1.5× limit | Clauses | Fails |
|---|---|---|---|---|---|---|---|---|---|
| SPX | +0.99 | +43.52 | −65.38 | **+2.53** | +0.85 | −26.47 | −39.7 | **4/5** | drawdown |
| SX5E | +0.81 | +40.00 | −76.25 | +1.86 | +0.52 | −24.85 | −37.3 | 3/5 | drawdown, t |
| RUT | +0.41 | +11.90 | −35.82 | +1.19 | +0.45 | −30.43 | −45.6 | 2/5 | Sharpe, years+, t |
| NDX | +0.57 | +25.22 | −66.98 | +1.25 | +0.99 | −36.23 | −54.3 | 1/5 | four of five |

**Zero of four markets pass all five clauses.** The drawdown clause fails in every market, including
the two that beat their own benchmark on Sharpe. Every market is in-sample sign-consistent (IS Sharpe
+0.64 / +0.46 / +0.56 / +0.58) and every DSR at four trials is ≥ 0.5 (0.974 / 0.891 / 0.838 / 0.943),
so the failure is specifically the risk profile, not instability of the sign.

Bonferroni-corrected p-values: SPX **0.046**, SX5E 0.250, NDX 0.842, RUT 0.933. Only SPX is
individually significant after correcting for four markets, and it clears the threshold by 0.004 —
which is to say it does not clear it by anything worth leaning on.

## The equal-weight sleeve does not rescue it

Equal weight across all four, months with a missing constituent dropped (10 of 87), 77 months:

| | Sharpe | ann % | MDD % | t |
|---|---|---|---|---|
| Four-market sleeve | +0.83 | +27.58 | −41.84 | **+1.94** |
| Equal-weight buy-and-hold | +0.76 | +13.61 | −28.75 | +2.30 |

The sleeve passes four of five clauses and **fails `t ≥ 2`** (1.94). It earns more than its benchmark
and stays inside the 1.5× drawdown limit, but not by enough to be distinguished from luck at 77
months.

A note on how this number moved: an earlier construction of the sleeve used `skipna`, which produced
87 months of which 10 were effectively a single market. That version showed Sharpe 1.03 and t 2.52 —
a 5/5 pass. Requiring all four constituents in every month, which is what "equal weight" means, drops
it to 0.83 / 1.94. **The pass was an artefact of the construction**, and it is the reason the sleeve is
built as an intersection here.

## What this actually says

- The **sign** of the premium is universal: all four markets have positive OOS Sharpe. That is a real
  observation and it survives.
- The **tradeable form is not**: no market clears the sealed gate, the drawdown clause fails
  everywhere, and after correcting for four tests only SPX is individually significant — at p = 0.046.
- Diversifying across the four does not convert it into a pass. The best honest description is a
  **thin, crash-exposed premium** that is visible in the mean and does not survive its own risk
  budget.
- **V2 stays a 4/5 CANDIDATE**, and it is now clear that this is the *best single market's* verdict,
  not a property of the trade. Saying "the premium replicates in four markets" would be wrong;
  saying "its sign replicates while its tradeability does not" is what the numbers support.

## Verification

- The harness reproduces the sealed SPX verdict exactly: 4/5 clauses, failing drawdown, under **both**
  benchmark conventions. The sealed-convention `1.5×` limit computes to −50.9 % against the documented
  −50.6 % (SPY total return vs ^GSPC price); the clause verdict is unchanged.
- The sleeve is checked to have all four constituents in every retained month, with the number of
  dropped months written into the JSON rather than silently absorbed.
