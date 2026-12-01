# Predictability matrix — FOREX and BOND run separately, plus a cost test

**Date:** 2026-12-01
**Files:** `tools/research/predictability_matrix.py`, `tools/research/edge_economics.py` (new)
**Outputs:** `research/PREDICTABILITY_MATRIX_2026-12-01.{json,md}`,
`research/EDGE_ECONOMICS_2026-12-01.json`, `research/EDGE_VERDICT_PER_CLASS_2026-12-01.md`

## What was broken

Two classes were not being measured as themselves:

**Intraday FOREX was silently classified STOCKS.** The intraday branch tested
`"_X_" in base`, but the files are `EURUSD_X_1h.csv`, so the stem is `EURUSD_X` — no
trailing underscore. The test never matched, and every intraday FX series fell
through to `"ETF" if base in ETF_NAMES else "STOCKS"`. **All 8 intraday FX series
were counted as STOCKS** in the 2026-11-30 run, and no intraday FOREX cell existed at
all. The daily branch already used `base.endswith("_X")`; the intraday branch did not.

**Bond ETFs were counted as plain ETFs.** TLT, IEF, LQD and HYG live in the ETF
cache, so they were pooled with SPY/QQQ/VNQ. Pooling a duration instrument with an
equity index measures neither.

Both bugs have the same signature: a class that vanishes into a neighbour reads as
"tested and flat" when it was never tested. The run now emits
`classes_with_zero_cells` so an empty class is loud instead of invisible.

## What changed

1. `BOND_NAMES = {TLT, IEF, SHY, AGG, BND, TIP, LQD, HYG, JNK}`, checked **before**
   the ETF branch in both the intraday and daily paths.
2. Intraday FX/FUTURES tests fixed to suffix matching (`endswith("_X")`,
   `endswith("_F")`), matching the daily branch.
3. `EXPECTED_CLASSES` + a `classes_with_zero_cells` field in the payload.
4. A written `.md` companion (per class, per class×bar×horizon, coverage holes,
   survivors). The docstring always promised one; only JSON was being written.
5. Output filename parameterised by `PRED_RUN_TAG` so a new run cannot overwrite the
   sealed 2026-11-30 artifact.
6. `path` stored per cell, so downstream tools re-read the exact series a verdict
   was reached on.
7. **New `tools/research/edge_economics.py`** — the economic test the statistical
   gate was missing (see below).

## Results

578 cells, 145 series, all six classes populated.

| class | cells | series | mean AUC | max AUC | lift vs null | gate passes |
|---|---:|---:|---:|---:|---:|---:|
| STOCKS | 249 | 49 | 0.5039 | 0.5546 | +0.0058 | 1 |
| ETF | 102 | 16 | 0.5010 | 0.5605 | +0.0026 | 1 |
| CRYPTO | 90 | 30 | 0.5169 | 0.5525 | +0.0167 | 2 |
| FOREX | 66 | 10 | 0.5058 | 0.5542 | +0.0077 | 1 |
| FUTURES | 49 | 7 | 0.5035 | 0.5321 | +0.0054 | 0 |
| BOND | 22 | 4 | 0.5017 | 0.5227 | +0.0056 | 0 |

FOREX intraday (1h/1h) is the strongest class×horizon in the matrix (mean AUC
0.5268, lift +0.0239). BOND is flat everywhere, with a *negative* lift in its one
1h/4h cell.

## The cost test — and why it changes the verdict

A gate pass is statistical. `edge_economics.py` asks whether the call pays for its
own friction on the same bars:

```
net_bps_per_trade = mean(sign(p-0.5) * forward_log_return) - round_trip_cost
```

Costs (optimistic retail): CRYPTO 16, FOREX 2.3, STOCKS 5, ETF 3, BOND 4,
FUTURES 2 bps. 2,000-sample block bootstrap for a 95% interval.

| class | symbol | bar/h | Bonf p | gross bps | cost | net bps | 95% CI |
|---|---|---|---:|---:|---:|---:|---|
| ETF | SPY | 1h/4h | 1.000 | +7.01 | 3.0 | +4.01 | [−92.1, +131.0] |
| STOCKS | PYPL | 1d/3d | 0.205 | +5.19 | 5.0 | +0.19 | [−311.9, +221.4] |
| FOREX | USDCHF_X | 1h/1h | 0.000 | +0.51 | 2.3 | **−1.79** | [−3.25, −0.22] |
| CRYPTO | ETHUSDT | 1h/4h | 0.016 | +17.86 | 16.0 | +1.86 | [−106.1, +195.7] |
| CRYPTO | DOGE-USD | 1d/1h | 0.206 | +14.07 | 16.0 | −1.93 | [−146.2, +120.6] |

**0 of 5 has a net-positive 95% interval.** The only interval that excludes zero at
all is USDCHF's, and it excludes it on the negative side.

The FX cell is the instructive one. Its three folds are all >0.54 and all three
shuffled-null folds are <0.51, so it is not noise. But: lag-1 autocorrelation of 1h
returns is **−0.0218** (bid-ask bounce); mean |1h return| is **6.58 bps**; and the
single feature `range` scores **AUC 0.5566 on its own**, versus the model's pooled
0.5542. The implied reversal trade grosses **+0.256 bps** and nets **−2.044 bps**
against a 2.3 bps spread. The edge is real and it is the spread.

## Verification

- Class routing unit-checked on 12 filename cases (0 failures) and the full task
  list re-inspected: `{STOCKS 249, ETF 102, CRYPTO 90, FOREX 66, FUTURES 49, BOND 22}`.
- Full 578-cell run completed; 5 gate passes; `OTHER` correctly reported as zero-cell.
- `edge_economics.py` initially compared the traded series against the full sample
  instead of the tested slices (`TypeError: expected x and y to have same length`);
  fixed by collecting buy-and-hold per fold and asserting alignment. Rerun gave the
  table above.
- Beyond the pre-registered gate, the Bonferroni p-values and the cost test are
  **post-hoc additions**, disclosed as such in `EDGE_VERDICT_PER_CLASS_2026-12-01.md`.

## Verdict

No asset class shows an edge that survives multiplicity correction *and* costs.
Prior verdict (512 cells, one unadjusted pass) is unchanged in direction and now
sharper: the one cell that does clear Bonferroni loses money with confidence.
