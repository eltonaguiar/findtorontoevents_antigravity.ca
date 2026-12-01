# Variance swap: V5 sizing does not replicate across markets — plus two benchmark corrections

Continues the variance-swap thread from `updates/2026-12-01-varswap-sizing-and-multi-index.md`.

## What was done

Extended the constant-variance-notional sizing rule (S1, `w ∝ 1/K_eff²`) — which was selected on SPX
history alone — to NDX, RUT and SX5E, unchanged. Sealed first in
`research/VAR_SWAP_V5_MULTI_PREREG_2026-12-01.md` (rule M-107), because I had not yet looked at S1 on
those three markets. Engine: `tools/research/varswap_sizing_multi.py`.

## Result

| Market | B&H (same OOS window) | S0 Sharpe | S0 MDD % | S0 Calmar | S1 Sharpe | S1 MDD % | S1 Calmar |
|---|---|---|---|---|---|---|---|
| SPX | +0.72 | +0.99 | −65.38 | 0.67 | +0.92 | −56.85 | **0.75** |
| SX5E | +0.48 | +0.81 | −76.25 | 0.52 | +0.75 | −59.09 | **0.68** |
| NDX | +0.79 | +0.57 | −66.98 | 0.38 | +0.50 | −100.33 | 0.28 |
| RUT | +0.43 | +0.41 | −35.82 | 0.33 | +0.31 | −59.68 | 0.21 |

**V5-PARTIAL**: improves drawdown *and* Calmar in 2 of 4 markets and is materially worse in the other
2 (ΔCalmar −0.10, −0.12 against a 0.05 slack). Constant variance notional is not a structural
property of short-variance P&L; it is a two-market observation.

## What was broken (two window mismatches, both in previously reported numbers)

1. **Buy-and-hold benchmark over the wrong window.** `varswap_multi_index.py` called
   `oos.get("first", "2007-01-01")`, but its own `stats()` returns no `"first"` key, so the default
   always fired: benchmark Sharpe covered 2007→2026 while strategy Sharpe covered 2020-01→2026-10.
   Corrected to the identical window. **RUT no longer beats its own buy-and-hold** (0.41 vs 0.43,
   previously reported as a pass against a stale +0.38); NDX already failed. Two of four markets beat
   their benchmark, not three.
2. **S1 normalised outside the window it was judged on.** The S-series normalised weights to mean 1.0
   over the full sample, then evaluated on the OOS window where S1's average weight was ~0.845. At
   matched exposure *within* the OOS window, SPX S1 drawdown is **−56.85 %**, not −48.06 %. Calmar,
   Sharpe and t are scale-invariant and unchanged. Consequence: S1 **does not** clear the −50.6 %
   clause even in SPX, so the earlier claim that the drawdown clause is "reachable at matched
   exposure" is withdrawn.

## Changed files

- `tools/research/varswap_sizing_multi.py` (new)
- `research/VAR_SWAP_V5_MULTI_PREREG_2026-12-01.md` (new, sealed before the run)
- `research/VAR_SWAP_V5_MULTI_2026-12-01.{md,json}` (new)
- `research/VAR_SWAP_SIZING_2026-12-01.md` (correction section appended; original figures kept visible)
- `tools/agent_ownership.json` (registered the new paths)

## How it was verified

- `python3 tools/research/varswap_sizing_multi.py` exits 0 and writes the JSON; S0 reproduces the
  sealed S-series SPX row exactly (+0.99 Sharpe, +43.52 % ann, −65.38 % MDD, t 2.53), which confirms
  the harness is consistent and that the only difference in the S1 row is the normalisation window.
- The S5 re-lever control returns Calmar 0.67 / 0.52 / 0.38 / 0.33 in all four markets — identical to
  each market's S0, confirming the invariance claim rather than asserting it.
- Buy-and-hold now uses the same 82-month window (2020-01-31 → 2026-10-30) as the strategy; `n` and
  date bounds printed for every market and checked in the JSON.
- Arithmetic cross-check of correction 2: 48.06 × 1.183 = 56.85 and 36.07 × 1.183 = 42.67, i.e. a pure
  rescale, so no ratio moved.

## Standing verdicts

- **V2: 4/5 CANDIDATE, unchanged.** Drawdown clause failed; the sizing route to explaining it away is
  now closed.
- **V5: not promotable.** Two-of-four, negative in the other two, fails the absolute clause where it
  was derived.
- Ledger rows remain `pending`, expiry 2026-12-31; not resolvable before then.
