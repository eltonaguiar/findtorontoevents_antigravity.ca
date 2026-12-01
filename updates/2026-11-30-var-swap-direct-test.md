# Variance swap sold directly — new engine, two bugs found and fixed

**Date:** 2026-11-30
**Owner:** freebuff-deepseek-v4-1-flash-fast
**Files added:** `tools/research/var_swap_forward.py`, `research/VAR_SWAP_PREREG_2026-11-30.md`,
`research/VAR_SWAP_FORWARD_2026-11-30.md`, `research/VAR_SWAP_FORWARD_2026-11-30.json`,
`research/var_swap_ledger.jsonl`

## Why

`research/VRP_FORWARD_2026-11-30.md` refuted a 1-month SPY put spread once its credit was calibrated
to the live chain (Sharpe 1.31 modelled → 0.56 real). The open question was whether that was a
*structure* failure — the spread buys the 2σ wing at the richest part of the smile and sells the
0.75σ leg at a strike the same skew has already lifted — or a *premium* failure. A variance swap
integrates the smile exactly once, so selling it directly isolates the two.

## What was built

`tools/research/var_swap_forward.py` sells `VIX²` and pays realised variance monthly over
2007-01 → 2026-11, reusing `tools/research/vrp_forward.py` for the split, cost schedule, gate,
`nw_t`, `dsr`, `month_ends` and the chain fit so the two runs are directly comparable.

- `π = side·(K_eff² − RV)/(2·K_eff)` per unit vega notional, `K_eff = VIX − s`.
- Four candidates: always-on short (V1), gated short (V2), negative-VRP-veto short (V3), and a
  **long** swap as the control (V4) so the premium itself is falsifiable.
- Dealer spread `s` swept over {0, 0.25, 0.75, 1.5, 3.0} vol pts, plus a break-even search.
- Sealed protocol written first (M-107), including the gate and the falsifier.

## Bugs found and fixed

### 1. Option-chain diagnostics priced against the wrong index level

The first run passed **SPX**'s index level (7 343) into `chain_diagnostics`, but the option chain is
**SPY** (strikes 515–749). Every strike lookup was therefore off by 10×:

| Symptom | Cause | Fix |
|---|---|---|
| "truncated strip implies 0.00 vol" | forward-correction term `(spot/K₀ − 1)²` = 81 with `spot` 10× too large, swamping the integral | use `smile["spot"]` (the chain's own basis) |
| "deep wing = 100 % of strip variance" | `k < 0.80 × 7343` matched every strike | same |
| put-spread credit **−$0.34**, wing IV **15.8 %** | `chain_quote` snapped to the highest listed strike instead of the 2σ wing | same |

After the fix the diagnostics are coherent and, importantly, they *validate the premise*: the
model-free strip reproduces VIX to **−0.90 vol pts** (truncated at 0.70 S), and the 645 put quotes
at 29.60 vol against a VIX of 22.08.

### 2. Garman–Klass returned half the true variance

The prereg named GK as the seller-adverse robustness check. It produced **GK ÷ close-to-close =
0.575** (median over 2020+ months) — an impossible direction, since GK is supposed to correct a
*downward* bias in close-to-close RV, not halve it.

Cause: Yahoo's `^GSPC` **open equals the prior close on 13.8 % of rows** (23.8 % within 1e-4), so
`ln(C/O)` spans the overnight gap while `ln(H/L)` does not. The two terms of the GK identity are
measured over different intervals, and GK returns roughly half the variance — which would have
handed the seller a fictitious 42 % discount.

Fix: GK is **withdrawn as a gate input** and kept only as a flagged diagnostic. It is replaced by a
direct stress on realised variance, `RV × {1.00, 1.10, 1.25, 1.50}`, which needs no intraday data
and is monotone in the direction that hurts the seller. Recorded as deviation §10 of the prereg with
the evidence, plus the exact multiple at which the Sharpe falls to SPY's (×1.073 for V2).

**Lesson worth keeping: do not use Yahoo index OHLC for range-based variance estimators.**

### 3. Capital drawdown could not be compounded

A var-swap month can lose more than posted capital (2020-03: −91.2 vol pts = −154 % of the `1.5·K`
margin). Compounding `1+r` flips the equity curve negative, so `perf()` returned `NaN` annual
returns, `−10 894 %` drawdowns and `RuntimeWarning: invalid value encountered in scalar power`.

Fix: `additive_mdd()` accumulates P&L additively and takes the peak-to-trough, and a `quick()`
helper reports additive annual return for any series that can breach −100 % (spread sensitivity, RV
stress). Compounding is retained only where it is safe (`π` never reaches −1; worst is −0.91).

## Addendum (same day): the dealer-spread assumption, audited on 168 real chains

The 0.75 vol-point dealer spread was one of only two unpriced-by-data inputs. The real SPX chains
recovered later the same day allow it to be measured (`tools/research/varswap_strip_audit.py`):

| Measurement | n | median | sd |
|---|---|---|---|
| Strip mid-implied vol − VIX | 168 | **−0.23** vol pts | 0.61 (abs mean 0.36) |
| Executable half-spread on the replica | 168 | **0.228** vol pts | p10 0.172 / p90 0.360 |

- `K = VIX²` holds at scale: the static 1/K² strip reproduces quoted VIX to a median −0.23 vol pts.
- The assumed 0.75 dealer spread is **3.3× the measured replication cost** (30.4 %). At the measured
  cost V2's Sharpe rises to ~1.16 from 0.99, without changing the verdict — drawdown and the 7.3 %
  realised-variance fragility bind, not cost.

## Addendum 2: the 7.3 % fragility, decomposed (`tools/research/varswap_rv_convention.py`)

The prereg's binding weakness was a 7.3 % realised-variance margin. Whether that is a buffer or a
tripwire depends on which variance VIX² prices, so the daily/overnight split was measured on 5,009
SPY bars (2007-01-03 → 2026-11-30):

| Estimator | Span | Ann vol | vs CC |
|---|---|---|---|
| Close-to-close | 24 h incl. overnight | 19.64 % | 1.000 |
| Garman–Klass | session only | 15.88 % | 0.747 |
| Parkinson | session only | 15.66 % | 0.636 |

Over 238 months the session share averages 0.747 (median 0.684, p10 0.463, p90 1.083): the overnight
gap is ~25 % of total variance.

| Convention | V1 Sharpe | V2 Sharpe | V2 ann % | V2 HAC t |
|---|---|---|---|---|
| Close-to-close — matched to VIX² | +0.35 | **+0.99** | +12.43 | 2.58 |
| Garman–Klass — session only | +3.16 | +2.37 | +28.60 | 6.11 |
| Parkinson — session only | +3.10 | +2.33 | +28.30 | 6.08 |
| Close-to-close +7.3 % | +0.17 | +0.76 | +9.59 | 2.00 |
| Close-to-close +25 % | −0.20 | +0.27 | +2.91 | 0.73 |

**Two corrections to what this file previously said.** (1) The guess that a 7.3 % gap sat "inside the
plausible daily-vs-intraday disagreement" was wrong in direction — close-to-close already contains
both the session and the overnight gap, so it does not understate what VIX² prices. (2) The GK
numbers (2.37) are a **convention-mismatch artefact**, not evidence of a better trade: VIX² is a
365-day total-variance measure, so pairing it with a session-only realised variance manufactures
edge. This is the most common way published short-vol backtests overstate themselves.

The honest number stays **0.99**, and the margin remains thin for the reason that survives — one
estimator over 238 months cannot rule out a genuine +7 % regime shift, and at +25 % the trade is gone.

## Verification

```
$ python3 tools/research/var_swap_forward.py
EXIT=0
```

Clean run, ~25 s, no warnings, writes the JSON and one ledger row. Cross-checks performed:

| Check | Result |
|---|---|
| V4 (long) is the exact mirror of V1 | Sharpe −0.35 vs +0.35 ✅ |
| Chain strip vs quoted VIX | 21.18 vs 22.08, gap = truncation below 0.70 S ✅ |
| Put-spread model vs real credit on same chain | 5.88 vs 4.19 (−28.7 %), matching the parent's 42 % overstatement finding ✅ |
| V2 IS → OOS Sharpe | 0.69 → 0.99, no degradation ✅ |
| Ledger row is idempotent | re-running marks `already_logged`, does not duplicate ✅ |
| Y1-1.5× gate verdict | 2 of 5 → REFUTED, consistent with the reported fragility ✅ |

No unit tests exist for this research script; verification is a clean run plus the cross-checks
above and inspection of the JSON.

## Outcome

The wing was about half the problem: same window, same RV series, same gate, put spread **0.56** vs
variance swap **0.99**. The rest is the tail — V2 fails the drawdown clause at −65.4 % against a
−50.6 % limit, and its Sharpe edge over SPY disappears at an RV mark-up of **×1.073**. Retail
reachability still fails independently: a variance swap is OTC and cannot be traded by this book.
Full analysis in `research/VAR_SWAP_FORWARD_2026-11-30.md`.
