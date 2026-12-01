# Is the gated short-variance premium a US artefact? Four index vol markets

Engine: `tools/research/varswap_multi_index.py` → `research/VAR_SWAP_MULTI_INDEX_2026-12-01.json`.

Same structure, same formula, same gate shape as V2 — only the index and its own implied-vol index
change. Each market is benchmarked against **its own buy-and-hold**, because the question is whether
selling that market's variance beats owning that market.

## Data

Vol indices come from the exchanges' own history files, because Yahoo carries only VIX and VXN:

| Index | Vol index | Source | Coverage |
|---|---|---|---|
| S&P 500 | VIX | `cdn.cboe.com/.../VIX_History.csv` | 1990 → 2026-11-30 |
| Nasdaq-100 | VXN | `cdn.cboe.com/.../VXN_History.csv` | 2009-09-14 → 2026-11-30 |
| Russell 2000 | RVX | `cdn.cboe.com/.../RVX_History.csv` | 2009-09-16 → 2026-11-30 |
| Euro Stoxx 50 | V2TX | `stoxx.com/.../h_v2tx.txt` | 1999-01-04 → 2026-11-30 |

`^VDAX` is unavailable on Yahoo and stooq is bot-blocked, so VSTOXX is used as the European proxy —
it is the traded Euro Stoxx 50 variance index, which is a better match to a variance swap than VDAX
anyway. RVX/VXN start in late 2009, so the non-US markets carry ~3 fewer years than SPX.

## Results

| Market | Window | n | OOS Sharpe | ann % | MDD % | HAC t | Full-period Sharpe | Buy-and-hold | Beats B&H |
|---|---|---|---|---|---|---|---|---|---|
| **SPX** | 2007-01 → 2026-10 | 238 | **+0.99** | +43.5 | −65.4 | **+2.53** | +0.71 | +0.52 | ✅ |
| SX5E | 2007-03 → 2026-10 | 233 | +0.81 | +40.0 | −76.3 | +1.86 | +0.65 | +0.20 | ✅ |
| NDX | 2009-09 → 2026-10 | 206 | +0.57 | +25.2 | −67.0 | +1.25 | +0.49 | +0.72 | ❌ |
| RUT | 2009-09 → 2026-10 | 206 | +0.41 | +11.9 | −35.8 | +1.19 | +0.50 | +0.38 | ✅ |

SPX reproduces the sealed V2 exactly (+0.99, −65.4 %, t 2.53), so the harness is faithful.

## What this does and does not show

**The premium is not a US artefact.** Sharpe is positive in **all four** markets (+0.99, +0.81,
+0.57, +0.41). The economic story — sellers of variance are paid for bearing crash risk — is
supported everywhere, and it is not an SPX quirk.

**But the statistical edge does not generalise.** Only SPX clears the sealed `t ≥ 2` bar. SX5E
(1.86), NDX (1.25) and RUT (1.19) all fall short, and **NDX fails outright against its own benchmark**
(+0.57 vs +0.72) — you would have been better off simply owning the Nasdaq.

That pattern matters more than the sign consistency. If the same premium were equally strong
everywhere, four independent markets would not spread from t = 1.19 to t = 2.53. **SPX being the one
market that clears the bar is exactly what the best-of-four looks like** — and it is why the V-series
result should be read as one draw from four, not as a confirmed edge. This does not overturn V2 (its
gate was sealed on SPX alone, before these markets were tested), but it does lower my confidence in
the 0.99 considerably.

**A genuine negative:** NDX has the richest implied-vol index of the four (VXN trades structurally
above VIX) and still loses to buy-and-hold. "Sell the richest variance" is not the rule that works.

## Caveats

- Windows differ (2007 vs 2009 start) because VXN/RVX do not exist earlier; the full-period column is
  shown alongside OOS so the difference is visible.
- All figures are additive and per posted capital, matching the sealed engine. `ann %` here is not
  comparable to the sealed doc's per-unit-vega column.
- The gate is the V2 gate, tuned on SPX. Applying an SPX-tuned gate to other markets is a mild
  in-sample contamination; a market-neutral gate (e.g. each market's own VRP percentile) would be
  cleaner and is the obvious next step.
