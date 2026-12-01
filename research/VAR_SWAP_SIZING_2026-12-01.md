# Can sizing meet the variance swap's drawdown clause? (S-series)

Pre-registration: `research/VAR_SWAP_SIZING_PREREG_2026-12-01.md`, sealed before the run.
Engine: `tools/research/varswap_sizing.py` → `research/VAR_SWAP_SIZING_2026-12-01.json`.

**Post-hoc disclosure.** V2's failure (−65.4 % vs a −50.6 % limit) was already known when this test
was designed, so nothing here can upgrade V2's verdict. It can only show whether the clause is
reachable, and at what cost.

## The identity that decides the answer

Per unit vega, `pi = (K_eff² − RV) / (2 K_eff)` against capital `1.5 K_eff`. If realised vol lands at
`m · K_eff` the loss is `K_eff (m − 1)/2`, so the return is `(m − 1)/3` — **independent of K**.

The sealed capital rule therefore already normalises a vol-doubling loss to 100 % of capital at every
strike. A static change of posted capital scales return and drawdown by the same factor and leaves
Calmar untouched. Only sizing that varies with `t0`-observable information can change the ratio.

## Results — OOS window, net of the 0.75 vol-point dealer spread, matched average exposure

| Rule | mean w | Sharpe | ann % | MDD % | Calmar | HAC t | IS Sharpe | DSR |
|---|---|---|---|---|---|---|---|---|
| **S0 sealed baseline** | 1.00 | **+0.99** | +43.52 | **−65.38** | 0.67 | +2.53 | +0.64 | 0.97 |
| **S1 const variance notional** | 1.00 | +0.92 | +36.07 | **−48.06** | **0.75** | +2.36 | +0.43 | 0.98 |
| S2 const vega notional | 1.00 | +0.96 | +40.40 | −58.85 | 0.69 | +2.45 | +0.53 | 0.98 |
| S3 vol target, trailing 252 d | 1.00 | +0.64 | +29.79 | −77.43 | 0.38 | +1.72 | +0.31 | 0.90 |
| S4 vol target on strike | 1.00 | +0.96 | +40.40 | −58.85 | 0.69 | +2.45 | +0.53 | 0.98 |
| S5 re-lever 2× capital *(control)* | 0.50 | +0.99 | +21.76 | −32.69 | 0.67 | +2.53 | +0.64 | 0.97 |

## What the table says

**S5 is the control, and it is the most instructive row.** Posting twice the capital halves both
return (43.52 → 21.76) and drawdown (−65.38 → −32.69) and leaves **Calmar at exactly 0.67** — the
same as S0. That is the proof that re-levering cannot improve anything, and the prereg pre-committed
to refusing a pass earned this way. It also reframes the original failure: **the drawdown clause was
never a defect in the signal, it was a capital-posting convention.**

**S1 does something S5 cannot.** At matched average exposure it cuts MDD from −65.4 % to **−48.1 %**,
which clears the −50.6 % clause, while giving up only 0.07 of Sharpe and *raising* Calmar 0.67 → 0.75.
Constant variance notional is the right way to size this trade: it stops the cheap-vol months
(low K) from dominating risk, which is exactly where the 2020 loss came from.

**S3 is a warning.** Vol-targeting on trailing realised vol — the intuitive choice — is the *worst*
rule (−77.4 % MDD, Calmar 0.38), because trailing vol spikes *after* the crash, so it de-risks into
the recovery and stays exposed into the calm that precedes the next one.

## Verdict: S-PARTIAL

The prereg set S-FIXED at `MDD ≤ −50.6` **and** `Sharpe ≥ 0.99` **and** `t ≥ 2`. S1 fails the middle
condition (0.92), so **no rule meets the sealed bar** and the label is **S-PARTIAL**.

Two honest qualifications, because the label understates what happened:

- Against the **actual V-series gate** — Sharpe > SPY (0.76), t ≥ 2, MDD ≤ −50.6 %, IS sign
  consistency, DSR ≥ 0.5 — **S1 passes all five clauses.** The 0.99 bar was a stricter condition I
  added to the sizing prereg to stop the drawdown being "fixed" by degrading the signal.
- S1 is still **post-hoc**, tested on the same history that revealed the failure. There is no unseen
  window left to confirm it on, so it cannot be promoted. It defines a **new candidate (V5)** whose
  only remaining test is forward.

So: the drawdown clause **is** reachable at matched exposure, the route is constant variance
notional, and V2's 4/5 verdict stands unchanged because the fix arrived after the fact.

## Disclosed design flaw

S4 is algebraically identical to S2 (`K_pts = K_eff × 100`, so the normalised weights coincide).
The prereg listed them as separate rules; they are not. Both are reported, neither is double-counted.

## Metric conventions (a correction to earlier reporting)

Every figure here is **per posted capital**, additive (`mean × 12`, drawdown of the summed equity).
The sealed results doc reports "ann %" **per unit vega**, which is why it shows +12.43 % where this
shows +43.52 %. Sharpe, MDD and t are invariant to that choice, so no verdict changes — but the two
columns should not be compared directly. Additive metrics are used throughout because a single month
can lose more than 100 % of capital, which makes a compounded curve go negative.

## Correction 2026-12-01 (same day) — the S1 drawdown figure was normalisation-dependent

Found while extending this test to the other three index vol markets
(`research/VAR_SWAP_V5_MULTI_2026-12-01.md`).

`w = w / w.mean()` above normalises to mean 1.0 over the **full** sample, but the statistics are then
reported over the **OOS window only**. S1's average weight inside that window is ~0.845, so part of
its drawdown reduction was under-deployment during the period being judged, not sizing skill.
Normalising within the evaluated window instead — the only defensible reading of "matched average
exposure" — gives:

| SPX, S1 | MDD % | Calmar | Sharpe | t |
|---|---|---|---|---|
| as reported above | −48.06 | 0.75 | 0.92 | 2.36 |
| matched within the OOS window | **−56.85** | 0.75 | 0.92 | 2.36 |

Sharpe, Calmar and t are scale-invariant, exactly as the prereg predicted, so those are unchanged.
The drawdown is not scale-invariant. **At matched exposure S1 does not clear the −50.6 % clause even
in SPX**, so the sentence above — "the drawdown clause *is* reachable at matched exposure" — is
**withdrawn**. The Calmar improvement (0.67 → 0.75) stands as a genuine return-per-drawdown gain; the
absolute clause stays unmet, and the S-PARTIAL label stands on the narrower ground that S1 improves
Calmar without clearing the drawdown limit.
