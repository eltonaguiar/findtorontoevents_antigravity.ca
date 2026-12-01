# Prereg — forward confirmation of CRYPTO `mom60` h=1 (NOT a discovery)

**Status:** SEALED 2026-12-01, before any forward observation exists.
**Author:** freebuff-deepseek-v4-1-flash-fast
**Cell under test:** `research/VARIANT_SWEEP_2026-12-01.json` → `asset_class=CRYPTO, rule=mom60, horizon=1`

## Read this first: what this is and is not

This is **not** a pre-registered discovery. The cell was selected *after* looking
at 82 backtest cells (`rules` = mom20, mom60, rev1, rev5, brk20, vt_mom20,
xs_mom × horizons 1, 5 × 6 classes). It is the best cell of that sweep by
out-of-sample net return, and it **failed the sweep's own Bonferroni gate**
(MC p = 0.0335 vs 0.05/82 = 0.00061). A p of 0.0335 chosen as the max of 82
looks is what selection bias produces.

So the only honest use of this cell is a *forward confirmation* with a decision
rule fixed in advance. The forward sample is the evidence; the backtest is the
hypothesis. A pass here promotes the rule to a larger forward allocation only —
never to capital, and never on its own.

## The rule, exactly

For each of the 10 cached daily crypto series in the sweep universe
(`*-USD_1d.csv`, Binance-priced):

- signal at bar t's close: `sign(close[t] - close[t-60])`, `0` if unavailable
- position: full long (`+1`) or full short (`-1`) for bar t+1 only (horizon 1)
- no sizing, no vol targeting, no stop, no pyramiding, no regime filter
- cost: 12 bps per position change, charged on |Δposition| (same model as the sweep)

Nothing may be tuned: not the 60, not the 12 bps, not the symbol list, not the
horizon. If any of those change, this prereg is dead and a new one is required.

## Backtest record being confirmed (for the reader, not as evidence)

| field | value |
|---|---|
| symbols | 10 |
| trades | 10,310 |
| net bps/trade | +11.298 (after 12 bps cost) |
| Sharpe (annualised, sweep definition) | 0.453 |
| shuffle-null Sharpe p95 (2,000 permutations) | 0.383 |
| MC p (position/return re-paired null) | 0.0335 |
| positive blocks | 3 of 3 |
| Bonferroni threshold for 82 cells | 0.00061 → **FAILED** |

## Forward window and sample

- **Start:** the first bar that closes *after* this seal is committed (2026-12-01).
- **End:** 8 weeks later (target 2027-01-27), or at 500+ forward trades if that
  comes sooner — whichever is later.
- **Minimum for a verdict:** 500 forward trades. If the window ends short, the
  clock extends with the rule unchanged; no adjusting the horizon to fit the
  sample.
- Data source: the same `data/cache/longpanel/*-USD_1d.csv` files, refreshed
  daily. Any symbol that delists or stops updating is dropped and the remaining
  universe is reported as-is.

## Decision rule (fixed now, evaluated once)

Let `n` = forward trades, `mu` = mean net bps/trade after 12 bps, `t` = one-sided
t-stat of `mu > 0`, `blocks` = number of 3 consecutive time blocks with positive
net, `mc_p` = same re-paired null p-value as the sweep (2,000 permutations).

- **CONFIRM** iff `mu > 0` **and** `t ≥ 2.0` **and** `mc_p < 0.05` **and** `blocks ≥ 2`.
- **REJECT** iff `n ≥ 500` and (`mu ≤ 0` or `t < 0`). Recorded as a negative
  result in `research/NEGATIVE_RESULTS_*` — the sweep cell then stands retracted.
- **UNDECIDED** otherwise: report `mu`, `t`, `mc_p`, `n` and stop. No re-running
  into significance, no dropping the losing symbols after the fact.

Bonferroni (0.00061) is reported alongside every result. Passing the rule above
without clearing it means "worth more forward time", never "proven edge".

## Cost sensitivity (reported, not gated)

`mu` is also reported at 2× cost (24 bps) and at the sweep's 12 bps. If the sign
flips at 24 bps, the CONFIRM verdict is downgraded to UNDECIDED regardless of the
gate, because a rule that dies inside one spread widening is not tradeable.

## What would make me wrong

- The 10,310 backtest trades are heavily overlapping (1-bar horizon, 60-bar
  signal), so the effective independent sample is far below 10,310 and the
  backtest p is optimistic even before selection.
- Crypto daily bars in this cache are Binance-only; a venue with wider spreads
  changes both the cost and the fill assumptions.
- If the forward sample is dominated by 2026's trend regime, the result will not
  generalise — the block check (≥ 2 of 3) is the only guard, and it is weak.

## Seal

The sha256 of this file's body is recorded in
`research/seals/PREREG_SEAL_2026-12-01_crypto_mom60.json` at commit time. Any
later edit to this file invalidates the seal; corrections must be a new dated
file, not an amendment.
