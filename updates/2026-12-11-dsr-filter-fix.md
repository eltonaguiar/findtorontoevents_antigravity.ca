# DSR filter in `mega_mutation_tournament.py` — 2026-12-11

## What was broken

`genome/mega_mutation_tournament.py` (~line 1010, section "4b. Deflated Sharpe Ratio
filter") deflated the tournament's top combos against the wrong null and then applied the
wrong test to its own output. Two independent defects:

1. **Trial count.** The expected maximum Sharpe under the null was computed from
   `n_mutations` (the number of mutation *templates*, 1,000). But the tournament runs
   `n_mutations × n_symbols` = **33,000** backtests, and a high Sharpe is available to any
   one of those cells — so the multiple-testing count is `total_backtests`, not the number
   of templates. Using 1,000 under-deflates by `√(log 33000 / log 1000) ≈ 1.23×`.

2. **Inverted test.** The stored `dsr_pval` is `Φ(z)`, i.e. the probability that the
   observed Sharpe genuinely exceeds the null's expected maximum (a *confidence*, not a
   p-value). The filter kept rows with `dsr_pval > 0.50` — that is, "better than a coin
   flip", which passes roughly half of any normally distributed sample regardless of edge.

An unused `inv_n` computation sat in the loop as a leftover.

## What changed

- `expected_max` now uses `n_trials = total_backtests`.
- `survives_dsr` now requires `dsr_pval >= 0.95` (Bailey & de Prado's 95 % level).
- Removed the dead `inv_n`; hoisted the `math` imports out of the loop.
- Added comments recording *why* the trial count is backtests and *why* the threshold is 0.95.

No other behaviour changed: the statistic, the `se` approximation, `n_obs` derivation, the
output schema (`dsr_pval`, `survives_dsr`) and the file layout are untouched, so downstream
readers keep working.

## Verification

Recomputed the stored `genome/data/tournament_results.json` top-50 under both nulls:

| null | expected max Sharpe | combos with confidence ≥ 0.95 |
|---|---|---|
| 1,000 trials (old) | 25.90 | 1/50 |
| 33,000 trials (fixed) | 31.78 | 1/50 |

The single survivor is `bb_overbought_short_m003_c580dd786f` on `FILUSDT` with **5 trades** —
not a promotable sample, and the same combo the old gate let through. The previously
recorded `survives_dsr = 3` in the file came from the 0.50 threshold; at 0.95 the tournament
yields one 5-trade artifact.

Caveat: the artifact only stores the top 50, so `sharpe_std` is estimated from a
selection-biased slice. That inflates `expected_max` and makes the corrected gate
*conservative* relative to a full-population estimate. The conclusion does not depend on it.

Also verified: `python3 -c "import py_compile; py_compile.compile('genome/mega_mutation_tournament.py', doraise=True)"`
compiles clean. The next scheduled run of `.github/workflows/monthly-tournament.yml` will
regenerate `tournament_results.json` with the corrected `survives_dsr` values; the current
file still holds the old booleans, so any reader must re-run or recompute.

## Context

Full audit and the companion costed forward test: `updates/2026-12-10-kimi-strategies-and-backtests-db-audit.md`
§8.1. The costed re-run (§8.2) shows the ledger's recorded prices are not market prices, so
the DSR question is moot for promotion — the tournament has no measurable edge to deflate.
