# Pre-registration — does constant-variance-notional sizing hold outside SPX? (V5 cross-market)

**Sealed 2026-12-01, before the cross-market sizing run was executed.** Third in the series, after
`research/VAR_SWAP_PREREG_2026-11-30.md` (V-series) and
`research/VAR_SWAP_SIZING_PREREG_2026-12-01.md` (S-series). Rule M-107.

## What is already known, and what is genuinely new here

The S-series found that S1 (constant variance notional, `w ∝ 1/K_eff²`) cut SPX drawdown from
−65.4 % to −48.1 % at matched average exposure and raised Calmar 0.67 → 0.75, while giving up
Sharpe 0.99 → 0.92. That result is **post-hoc on the SPX sample**.

I have **not** looked at S1 on NDX, RUT or SX5E. So this test is:

- **in-sample in time** for every market (same history), and
- **out-of-sample in the cross-section** for the *rule*, because the rule was selected using SPX
  history alone and is now applied unchanged to three markets that played no part in choosing it.

That cross-sectional status is the only thing that makes this worth running, and it is weaker than
a forward test. **No promotion to real money follows from this document regardless of outcome.**

## One thing already closed

The four-market V2 test used `build_gate(px, vx)`, which ranks **each market's own** VIX − RV20
against **its own** trailing 252-day history, gated at `pct ≥ 0.5` and `vix < 30`. So the earlier
"is it a US artefact" test was already market-neutral; there is no US gate to replace. Recorded
here so that a future reader does not re-open a question that is already answered.

## Rules (unchanged from the S-series; nothing re-tuned)

| ID | weight `w_t` | role |
|---|---|---|
| S0 | `1` | baseline, capital `1.5 K_eff`, the sealed V2 rule |
| S1 | `∝ 1 / K_eff²` | constant variance notional — **the rule under test** |
| S5 | `0.5` flat | re-lever control; **never** counts as a fix |

Matched average exposure: S0 and S1 are both normalised to mean weight 1.0 within each market.

**Disclosed before running:** the normaliser `w / w.mean()` is a full-sample constant. Because it
multiplies every return by the same factor, it scales annualised return and drawdown identically and
leaves Sharpe, MDD-as-a-fraction-of-notional, Calmar and t **invariant**. The implementable version
would estimate that scale from trailing data; it cannot change the verdict. Also note
`(K̄/K)² / mean((K̄/K)²) = (1/K²) / mean(1/K²)`, so `K̄` cancels exactly and no full-sample level
enters the weights.

## Window, gate, benchmark

- Gate: per-market, exactly as sealed — own `vrp_pct ≥ 0.5` **and** own `vix < 30`.
- Window: each market's sealed OOS window, monthly, net of the 0.75 vol-point dealer spread.
- Benchmark: **each market's own buy-and-hold**, never zero.
- Costs: 2 bp round trip, already inside the sealed engine.

## Success criteria, fixed now

Judged **per market**, comparing S1 against that market's own S0:

- **V5-UNIVERSAL** — S1 lowers MDD **and** raises Calmar in at least **3 of 4** markets, and the
  remaining market is not materially worse (`Calmar_S1 ≥ Calmar_S0 − 0.05`). Then constant variance
  notional is a structural property of short-variance P&L, not an SPX artefact.
- **V5-PARTIAL** — improves MDD and Calmar in exactly **2 of 4**.
- **V5-SPX-ONLY** — improves in SPX alone (or fewer). Then the S1 finding is sample-specific, it must
  **not** be promoted, and the SPX drawdown clause stays unreachable by sizing.

## Pre-committed reporting

Regardless of outcome I will report, for all four markets: S0 and S1 Sharpe, ann %, MDD %, Calmar and
HAC t; the S5 control row; and an explicit statement of whether S1 changes **which** markets beat
their own buy-and-hold — because if S1 only "works" by making every market look better in drawdown
while still losing to buy-and-hold, that is not evidence of a tradeable premium and I will say so.

## Pre-committed reading if the answer is SPX-only

I will state plainly that the sizing fix does not replicate, that V2's 4/5 verdict and the standing
drawdown failure are unchanged, and that the earlier S-PARTIAL result should be treated as a
single-market observation rather than a property of the trade.
