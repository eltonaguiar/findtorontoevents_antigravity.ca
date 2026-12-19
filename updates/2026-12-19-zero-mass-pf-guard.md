# Zero-mass profit factor guard (2026-12-19)

## What was broken

`tools/data_quality_sweep.py` reported resolved rows with `pnl_pct` exactly
`0.0` as one aggregate warning, but it never connected that mass to the
per-strategy profit factor. Across the pick book 64.7% of resolved rows
(93,717 / 144,959 in `trading_picks`) carry an exact-zero return, and the
share is far higher for some strategies (`non_crypto_consensus` 86.2%,
`markov_zone_transition` 90.7%). A strategy like that can display PF 2.99
or PF 7.85 from a handful of real wins while its mean return per trade is
below cost. The PF is not a measured ratio in that situation, and nothing
in the sweep said so.

## What changed

`check_closed()` now groups resolved rows by `strategy` (falling back to
`source_system`) and emits a `zero_mass_profit_factor` warning when a
strategy has:

- at least `ZERO_MASS_MIN_ROWS` (30) resolved rows with a numeric PnL,
- a flat share (`pnl_pct == 0.0`) of at least `ZERO_MASS_FLAT_SHARE` (50%),
- and a PF computed over the non-flat rows of at least `ZERO_MASS_PF`
  (1.5) — or no losing trades at all, in which case the PF is censored and
  reported as `null`, never as a number.

The finding names each strategy with its `n`, `flat_share` and `pf_ex_flat`
(top 10 by flat share). Thresholds are module constants so the guard is
pinned by tests. The guard is report-only: it changes no pick, no file and
no existing finding.

## How it was verified

- 7 new tests in `tests/test_data_quality_sweep_zero_mass.py` pin the three
  decisions: a majority-flat strategy with a high PF is flagged (both the
  censored no-loss case and a measured PF 2.0), while a sub-half flat share,
  a low PF, a 29-row sample, and unresolved (OPEN) rows are all spared.
- `python -m pytest tests/test_data_quality_sweep_zero_mass.py -q` → 7 passed.
- The sweep itself still runs on the real book: `python
  tools/data_quality_sweep.py` → 66 active rows, 2,270 closed rows, and the
  pre-existing findings (stale `hyperliquid_trader_database` 272.5 d,
  empty `dex_picks`, 16 dormant HL wallets) are unchanged.
