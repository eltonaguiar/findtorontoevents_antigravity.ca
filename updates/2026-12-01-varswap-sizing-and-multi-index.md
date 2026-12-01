# Variance swap: sizing test and four-market replication

Two follow-ups on `research/VAR_SWAP_FORWARD_2026-11-30.md`, plus the status of the forward ledger.

## 1. Can sizing meet the drawdown clause? (`varswap_sizing.py`)

V2 failed only the drawdown clause: −65.4 % of posted capital against a −50.6 % limit. A sizing
prereg was sealed **before** the run (`research/VAR_SWAP_SIZING_PREREG_2026-12-01.md`), disclosing
that the failure was already known and that any result is therefore post-hoc.

| Rule | Sharpe | ann % | MDD % | Calmar | t |
|---|---|---|---|---|---|
| S0 sealed baseline | +0.99 | +43.52 | −65.38 | 0.67 | +2.53 |
| **S1 const variance notional** | +0.92 | +36.07 | **−48.06** | **0.75** | +2.36 |
| S2 const vega | +0.96 | +40.40 | −58.85 | 0.69 | +2.45 |
| S3 vol target, trailing 252 d | +0.64 | +29.79 | −77.43 | 0.38 | +1.72 |
| S5 re-lever 2× capital (control) | +0.99 | +21.76 | −32.69 | 0.67 | +2.53 |

- **S5 is the proof that re-levering is not a fix:** it halves return and drawdown and leaves Calmar
  at exactly 0.67, unchanged. The drawdown clause was a capital-posting convention, not a signal
  defect.
- **S1 clears the clause at matched average exposure** (−48.06 %), improves Calmar to 0.75, and costs
  only 0.07 of Sharpe. It passes all five V-series clauses; it fails only the stricter `Sharpe ≥ 0.99`
  bar the sizing prereg itself set, so the sealed verdict is **S-PARTIAL**.
- **S3 is a warning:** trailing-vol targeting is the worst rule (−77.4 % MDD), because vol spikes
  after the crash and the rule de-risks into the recovery.
- Design flaw disclosed: S4 is algebraically identical to S2; both are reported, neither double-counted.

Because the fix is post-hoc with no unseen window left, V2 stays a 4/5 CANDIDATE. S1 defines a new
candidate (V5) whose only remaining test is forward.

## 2. Is the premium a US artefact? (`varswap_multi_index.py`)

Vol indices from the exchanges' own files (CBOE CSVs for VIX/VXN/RVX; STOXX for V2TX) because Yahoo
carries only VIX and VXN and stooq is bot-blocked. `^VDAX` unavailable, so VSTOXX is the European proxy.

| Market | n | OOS Sharpe | MDD % | t | Buy-and-hold | Beats B&H |
|---|---|---|---|---|---|---|
| SPX | 238 | **+0.99** | −65.4 | **+2.53** | +0.52 | ✅ |
| SX5E | 233 | +0.81 | −76.3 | +1.86 | +0.20 | ✅ |
| NDX | 206 | +0.57 | −67.0 | +1.25 | +0.72 | ❌ |
| RUT | 206 | +0.41 | −35.8 | +1.19 | +0.38 | ✅ |

Positive Sharpe in **all four** markets, so the variance risk premium is not SPX-specific. But only
SPX clears `t ≥ 2`, and NDX loses to its own buy-and-hold. Four markets spreading from t 1.19 to 2.53
is what a best-of-four looks like — so the V2 result should be read as one draw from four, which
lowers confidence in the 0.99 without overturning the sealed verdict.

## 3. Forward ledger — not yet resolvable

The variance-swap and put-spread ledger rows settle on the **2026-12-31** close. Today is
2026-12-01, so neither can be resolved: there is no December close to measure realised variance
against. They remain open with `gated_v2_trade: false` on both. Resolving them early would mean
inventing an outcome.

## Verification

- `python3 tools/research/varswap_sizing.py` → exit 0, S0 reproduces the sealed −65.38 % and +0.99.
- `python3 tools/research/varswap_multi_index.py` → exit 0, SPX reproduces the sealed +0.99 / −65.4 %.
- Metrics switched to additive throughout: a single month can lose more than 100 % of capital, which
  makes a compounded equity curve go negative (earlier compounded runs reported MDD of −1872 %).
- Metric convention corrected: "ann %" in the sealed doc is per unit vega; these documents are per
  posted capital. Sharpe/MDD/t are invariant, so no verdict changes.

## Files

`tools/research/varswap_sizing.py`, `tools/research/varswap_multi_index.py`,
`research/VAR_SWAP_SIZING_PREREG_2026-12-01.md`, `research/VAR_SWAP_SIZING_2026-12-01.{md,json}`,
`research/VAR_SWAP_MULTI_INDEX_2026-12-01.{md,json}`.
