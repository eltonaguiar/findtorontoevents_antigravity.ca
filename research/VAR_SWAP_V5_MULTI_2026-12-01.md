# Does constant-variance-notional sizing replicate outside SPX? (V5 cross-market)

Pre-registration: `research/VAR_SWAP_V5_MULTI_PREREG_2026-12-01.md`, sealed before the run.
Engine: `tools/research/varswap_sizing_multi.py` → `research/VAR_SWAP_V5_MULTI_2026-12-01.json`.

**Evidence class, stated plainly.** This is out-of-sample in the **cross-section** — S1 was selected
on SPX history alone and is applied unchanged to NDX, RUT and SX5E — but it is in-sample **in time**
for every market. It is weaker than a forward test. Nothing here promotes a strategy.

## Result

OOS window 2020-01-31 → 2026-10-30, 82 monthly trades per market, net of the sealed 0.75 vol-point
dealer spread, additive metrics, weights matched to mean 1.0 **within the OOS window**.

| Market | Buy-and-hold (same window) | S0 Sharpe | S0 MDD % | S0 Calmar | S1 Sharpe | S1 MDD % | S1 Calmar | ΔCalmar | t (S0/S1) |
|---|---|---|---|---|---|---|---|---|---|
| SPX | +0.72 | +0.99 | −65.38 | 0.67 | +0.92 | **−56.85** | **0.75** | **+0.09** | 2.53 / 2.36 |
| SX5E | +0.48 | +0.81 | −76.25 | 0.52 | +0.75 | **−59.09** | **0.68** | **+0.16** | 1.86 / 1.72 |
| NDX | +0.79 | +0.57 | −66.98 | 0.38 | +0.50 | **−100.33** | 0.28 | −0.10 | 1.25 / 1.15 |
| RUT | +0.43 | +0.41 | −35.82 | 0.33 | +0.31 | **−59.68** | 0.21 | −0.12 | 1.19 / 0.89 |

S5 (the re-lever control) reproduces Calmar exactly in every market — 0.67, 0.52, 0.38, 0.33 — which
is the standing proof that posting more capital is not a fix and is invariant across markets.

## Verdict: V5-PARTIAL

The prereg's count rule: 2 of 4 markets improve (SPX, SX5E) → **V5-PARTIAL**, and both remaining
markets are worse by more than the 0.05 Calmar slack, so the V5-UNIVERSAL route is blocked twice
over. **Constant variance notional is not a structural property of short-variance P&L.** It is a
2-of-4 result that reverses sign in half the sample.

Interpretation, flagged as interpretation and not measurement: S1 upweights months with a low strike
`K`. Where the following move is modest that is harmless, and where a crash arrives out of a calm
low-`K` month it is ruinous. RUT is the clean case — the mildest baseline drawdown of the four
(−35.8 %) becomes the second worst (−59.7 %) because the calm months it upweights are exactly the
ones preceding the sell-offs. NDX at **−100.33 %** loses more than all posted capital at some point.

S1 does not change **which** markets beat their own buy-and-hold: SPX and SX5E under both rules, NDX
and RUT under neither. So the sizing change buys no new evidence of a tradeable premium.

## Two corrections to the previous turn, found while building this

### 1. The multi-index buy-and-hold benchmark was computed over the wrong window

`varswap_multi_index.py` read `oos.get("first", "2007-01-01")`, but its own `stats()` returns no
`"first"` key, so the default always fired and every market's benchmark Sharpe was measured over
**2007 → 2026** while the strategy Sharpe was measured over **2020-01 → 2026-10**. This is exactly
the comparison error the project rules forbid — one metric over one window against another metric
over a different window.

Corrected to the identical OOS window:

| Market | B&H as previously reported (full sample) | B&H over the actual OOS window | Beats it? |
|---|---|---|---|
| SPX | +0.52 | +0.72 | ✅ 0.99 > 0.72 |
| SX5E | +0.20 | +0.48 | ✅ 0.81 > 0.48 |
| NDX | +0.72 | +0.79 | ❌ 0.57 < 0.79 |
| RUT | +0.38 | **+0.43** | ❌ **0.41 < 0.43 — this was previously reported as a pass** |

So the previous claim that three of four markets beat their own buy-and-hold is wrong: **two of four
do**, and RUT fails by 0.02 of Sharpe. The "positive Sharpe in all four markets" statement survives
(the Sharpe values themselves were never affected), but "beats its own benchmark" does not.

### 2. S1's drawdown reduction was partly under-deployment, not sizing skill

The S-series normalised `w` to mean 1.0 over the **full** sample, then reported statistics over the
OOS window only. S1's average weight inside that window was therefore ~0.845, so roughly 15 % of its
drawdown improvement was simply holding a smaller position during the period being judged. Matching
average exposure **within the evaluated window** — the only defensible reading of "matched" — gives:

| SPX, S1 | MDD % | Calmar | Sharpe | t |
|---|---|---|---|---|
| as reported in the S-series | −48.06 | 0.75 | 0.92 | 2.36 |
| matched within the OOS window | **−56.85** | 0.75 | 0.92 | 2.36 |

Sharpe, Calmar and t are invariant to the scale (as the prereg predicted they would be), but the
drawdown is not. **At matched exposure S1 does not clear the −50.6 % clause even in SPX.** The
earlier statement that "the drawdown clause *is* reachable at matched exposure" is therefore
withdrawn: the return-per-drawdown improvement in SPX is real (Calmar 0.67 → 0.75), but the absolute
drawdown clause stays unmet.

## Where this leaves V2 and V5

- **V2: unchanged at 4/5 CANDIDATE.** Drawdown clause still failed, now with one fewer route to
  explaining it away.
- **V5: not promotable.** It improves Calmar in 2 of 4 markets, fails the absolute drawdown clause
  in the market it was derived from, and reverses in the other 2. It remains a forward-only candidate
  with no supporting evidence beyond a two-market observation.
- The drawdown clause should now be described as a **leverage constraint on a strategy that cannot
  be re-levered into compliance**, not as something a sizing rule fixes.

## Cost caveat

The 0.75 vol-point dealer spread is sealed for SPX. The strip audit measured real SPX replica cost at
0.228 vol points, but there is no equivalent measurement for NDX, RUT or SX5E, so their net figures
inherit an unverified cost assumption. Direction of the error: if non-SPX spreads are wider, every
non-SPX Sharpe above is optimistic.
