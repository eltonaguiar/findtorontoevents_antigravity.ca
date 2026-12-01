# PRE-REGISTRATION — sell the variance swap directly (VIX² − realised variance)

**Written:** 2026-11-30, before any variance-swap P&L is computed.
**Owner:** freebuff-deepseek-v4-1-flash-fast. Rule M-107 (seal before reading returns).
**Extends:** `research/VRP_FORWARD_PREREG_2026-11-30.md` (same split, same gate, same cost discipline).
**Question it answers:** C5/C6 sold a put spread and were refuted once priced off the live chain. Was
that a *structure* failure (the spread pays for the put wing twice) or a *premium* failure? The
direct variance swap isolates the two.

## 0. Declared before writing (not hidden)

- C5/C6 (put spread) results are already known: C5 modelled Sharpe 1.31, **C5c chain-calibrated 0.56**
  (t 1.38, MDD −79.1 %), C6c 0.37. All REFUTED.
- The live 2026-11-30 SPY chain shows ATM IV 17.68 % against VIX 22.08 %, and the 643 put at 29.80 %.
  So VIX sits *above* ATM: it is a variance-swap rate, not an ATM quote.
- The VRP hit rate is 0.833 phase-averaged (IS 0.812 → OOS 0.829, n=82).

None of the variance-swap numbers below have been computed. That is the part this file seals.

## 1. Why the variance swap is the right test

A 1-month put spread touches two points of the smile and pays for the wing twice:

1. it **buys** the ≈2σ wing at the richest point of the curve (live: +7.7 vol pts over VIX), and
2. it **sells** the ≈0.75σ leg at a strike whose implied vol is already lifted by the same skew,
   while forgoing the rest of the premium (calls, the near-ATM body, the upside).

`VIX²` is by construction the model-free fair strike of a 30-day variance swap — the CBOE
calculation *is* a discretised variance-swap replication over the whole strip. So a variance swap
integrates the smile **exactly once, at fair value**. If the put spread failed only because of the
wing, selling the variance swap should recover the premium. If it also fails, the wing was not the
problem and the tail is.

## 2. Definitions (fixed now)

| Symbol | Definition |
|---|---|
| `K[t]` | `VIX[t] / 100`, decimal vol. **Variance strike = K²** (VIX² is the fair 30-day var-swap rate) |
| `K_eff` | `K − s`, where `s` is the dealer bid-ask in vol points (you sell below fair) |
| `RV[t]` | `252 × mean(log-return²)` over the **21 trading days after t**, annualised, decimal² |
| `RV_GK[t]` | Garman–Klass: `252 × mean(0.5·ln(H/L)² − (2ln2−1)·ln(C/O)²)` over the same days |
| `π[t]` | **vega-normalised P&L** = `(K_eff² − RV) / (2·K_eff)`, decimal vol units |

`π` is the standard identity `N_vega = 2K·N_var`, so `π` is P&L per $1 of vega notional. It is
scale-free, which is why it — not a capital-normalised return — is the series used for **Sharpe,
Newey–West t and DSR**. Using a time-varying capital denominator would distort those statistics.

Capital is used only where capital is the economically right unit:

| Quantity | Rule |
|---|---|
| Posted capital | `1.5 × K_eff × N_vega` — the loss incurred if realised vol doubles (RV = 2K) |
| Capital-normalised return | `π / (1.5·K_eff)`; used for **drawdown** and for the sleeve view only |

The 21-trading-day window matches VIX's 30-calendar-day (≈21 trading day) tenor, so the
strike/realisation windows are aligned rather than mismatched.

## 3. Candidates (four, fixed now)

| ID | Expression |
|---|---|
| **V1** | Short 1-month SPX variance swap, monthly, **always on** |
| **V2** | V1 **gated**: only when `vrp_pct ≥ 0.5` **and** `VIX < 30` (the C6 gate, for apples-to-apples) |
| **V3** | V1 **gated** on the no-trade veto only: skip when `vrp_past < 0` (trailing premium negative) |
| **V4** | **Long** variance swap, always on — the control. If V4 is not clearly negative, there is no premium to harvest and every short-vol result is an artefact |

V4 exists so that the premium itself is falsifiable, not assumed.

## 4. Cost schedule (fixed before running)

| Item | Charge |
|---|---|
| Dealer bid-ask, 1-month index var swap | sell at `K − s`; **base `s = 0.75` vol pts**; sensitivity `s ∈ {0, 0.25, 0.75, 1.5, 3.0}` |
| Commission / exchange fee | none (OTC) |
| Financing on collateral | 0, consistent with the parent prereg |

Break-even `s` is reported. If the strategy only works at `s = 0`, the dealer spread is the whole
edge and the answer is no.

## 5. Realised-variance bias, pre-declared

Close-to-close `RV` **understates** the true variance-swap payoff (it misses intraday oscillation),
which flatters the seller. So both estimators are computed, and:

- **primary = `RV` (close-to-close)**, the definition used by the parent prereg and the certainty
  scan, so the numbers stay comparable;
- **`RV_GK` is the robustness check, and it governs if the two disagree on the gate verdict**,
  because the disagreement can only run in the seller's favour.

## 6. Split and gate (sealed, identical to the parent)

- IS ≤ 2019-12-31; **OOS 2020-01-01 → 2026-11-30**, first read after this file exists.
- PASS requires all five on OOS: (1) net return > 0; (2) Sharpe > SPY total-return Sharpe;
  (3) **capital** drawdown no worse than 1.5 × SPY's; (4) ≥ 70 % of calendar years positive;
  (5) Newey–West t ≥ 2 on `π`. Clause 3 is evaluated on capital-normalised returns because both
  sides are then drawdowns of posted capital.
- Failing 2 or 3 ⇒ REFUTED as a standalone strategy, and the report must say what it *is* good for.

## 7. Structural diagnostics (measured, not asserted)

From the live chain, report:
1. the CBOE-style model-free variance implied by the truncated put strip, against quoted `VIX²`;
2. the variance contributed by strikes below 0.80 S — "how much of VIX² is the wing";
3. the put spread's credit under (a) flat VIX vol, (b) the prereg +2/+5 skew, (c) real bid/ask —
   the dollar size of the double tax;
4. the wing's share of the short leg's receipt;
5. the retail cost of replicating the var swap with a 1/K² option strip at ask, in vol points.

## 8. Prospective ledger

One row in `research/var_swap_ledger.jsonl` for the current month: `K`, `K_eff`, variance strike,
vega notional, posted capital, expiry 2026-12-31, `status: pending`. Resolves against the realised
variance of SPX over the 21 trading days to that date — no re-striking, no re-pricing.

## 9. Falsifier

- If **V1/V2/V3 fail the gate** but their Sharpe beats C5c's 0.56, the wing was *part* of the
  problem and the tail is the rest: the premium is real, the structure is right, the size is wrong.
- If **V1/V2/V3 fail and V4 is not negative**, there is no harvestable premium at all and the
  parent's §8 conclusion stands without qualification.
- Either way, **retail reachability is a separate gate**: a variance swap is OTC and cannot be
  traded by this book. Passing the statistical gate makes it an institutional/dealer result, not a
  tradeable one, and the report must say so in those words.

---

## 10. DEVIATION, recorded 2026-11-30 after the first run (before the verdict was written)

§5 declared Garman–Klass as the robustness estimator that governs on disagreement. **It is
withdrawn, because its input data is not a coherent session.**

Evidence, measured on the cached `^GSPC` OHLC (5 764 rows, 2004-01-02 → 2026-11-30):

| Check | Result |
|---|---|
| `open[t]` exactly equals `close[t-1]` | **13.8 %** of rows (23.8 % within 1e-4) |
| GK variance ÷ close-to-close variance, 2020+ months | median **0.575** (p10 0.399, p90 0.890) |

Yahoo's `^GSPC` "open" is frequently the prior close, so `ln(C/O)` already contains the overnight
gap while `ln(H/L)` does not — the two terms of the GK identity are measured over different
intervals. The estimator therefore returns roughly **half** the true variance, i.e. it would hand
the seller a fictitious 42 % discount. It cannot serve as the seller-adverse check.

**Substitute (in force for the verdict):** a direct stress on realised variance,
`RV × {1.00, 1.10, 1.25, 1.50}`, applied to the same months. This needs no intraday data, is
monotone in the direction that hurts the seller, and directly bounds any downward bias in
close-to-close RV. GK is still computed and reported, but flagged as a diagnostic, never as a gate.

**Second deviation, same run:** §2's capital rule `1.5·K_eff` (loss if realised vol doubles) is
*breached* by the realised 2020-03 month, which loses ~1.5× that capital. The rule is retained for
reporting, but the capital drawdown is computed **additively** (`cumsum`, peak-to-trough) rather than
by compounding, so that a month which breaches capital is recorded as the ruin it is instead of
producing a negative equity curve. Neither change loosens the gate: the stress grid can only reject
more, and additive drawdown can only read worse than a floored compounded one.

### §10 addendum, recorded 2026-11-30 after the RV-convention test

The withdrawal above stands for `^GSPC`, but it was a statement about the *data*, not about the
estimator. Garman–Klass has now been run on **SPY**, whose OHLC is coherent (open equals prior close
on 0.8 % of rows, high/low bracket the close on 100 %), in
`tools/research/varswap_rv_convention.py`.

The result reverses what §5 expected. Session-only variance is **0.747** of close-to-close (median
0.684, p10 0.463, p90 1.083 over 238 months), so the overnight gap carries ~25 % of total variance
and close-to-close already contains both components. GK therefore does **not** govern on
disagreement — it is a lower bound that omits the overnight gap that VIX² prices, and using it
against a 365-day VIX strike reports a Sharpe of 2.37 instead of 0.99 by convention mismatch alone.

Close-to-close remains the governing estimator, as sealed. The verdict's fragility (RV × 1.073 →
Sharpe 0.76) is unchanged and remains the binding clause.
