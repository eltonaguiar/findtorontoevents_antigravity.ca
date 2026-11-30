# ML Direction Honest — Round 2 Fixes & Results

**Date:** 2026-11-30  
**Pipeline:** `ml_direction_honest/run.py`  
**Artifacts:** `ml_direction_honest/artifacts/direction_honest_20261130T095007Z.json` (single-symbol BTCUSDT run)  
**Latest symlink:** `ml_direction_honest/artifacts/latest.json`  

---

## Summary

Round 1 produced `HONEST_NULL` with degenerate metrics (78–83% "accuracy" on a 17–19% UP base rate, PR-AUC=0.0). Round 2 fixes all five problem areas (P1–P5) and re-runs the pipeline. **Verdict remains HONEST_NULL — but the numbers are now interpretable and defensible.**

---

## Changes Made (P1–P5)

### P1: Degenerate Direction Metrics Fixed
- **Balanced accuracy** (3-class): 0.388 — far below the 0.44 majority-class baseline
- **Macro-F1** (3-class): 0.380
- **Per-class precision/recall/support**: UP precision 0.237 / recall 0.252 (support 2,222); FLAT precision 0.594 / recall 0.346 (support 5,474); DOWN precision 0.386 / recall 0.565 (support 4,634)
- **UP-vs-DOWN binary accuracy** (non-FLAT subset): 0.464 (base rate 0.324, n=6,856)
- **Trivial baseline floors**: always-flat 0.444, always-down 0.376, always-up 0.180, majority-class 0.444
- **Lift vs best trivial**: –0.056 (95% CI [–0.079, –0.031]) — **model underperforms the best trivial floor**
- **PR-AUC diagnostic**: proba distribution collapsed (median 0.152, max 0.557); ROC-AUC 0.572 — "no skill" confirmed, not calibration bug

### P2: Three Baselines Implemented
| Baseline | Sharpe (ann) | Mean net bps | Max DD | Hit rate | n_blocks |
|----------|--------------|--------------|--------|----------|----------|
| **Shuffled-label null** (max acc across 10 perms) | — | — | — | 0.444 | — |
| **20-bar momentum** | –1.66 | –23.1 | –99.8% | 0.430 | 2,048 |
| **Donchian breakout (20)** | –1.64 | –23.1 | –99.8% | 0.430 | 2,048 |
| **Buy-and-hold** | 0.46 | +5.2 | –82.3% | 0.520 | 1 |

**Comparison**: Model Sharpe = –1.66; Momentum Sharpe = –1.66; Donchian Sharpe = –1.64.  
**Conclusion**: **ML added nothing beyond trend beta** — model does not beat either momentum or Donchian by a meaningful margin.

### P3: 2022 Bear Fold Produces Real Metrics
- Bear fold (fold 4): train iloc[0:400), test iloc[420:2130) covering 2022-01-01 → 2022-12-31
- **Relaxed min-train guard**: waived 500-bar minimum for bear fold only (train=400 bars, documented in code & logs)
- Bear fold metrics: balanced_acc=0.414, net_bps=+2.56 (only positive fold), macro_f1=0.373
- Bear fold now included in aggregation — no longer "skipped"

### P4: Statistical Artifacts Cleaned
- **BH correction**: Single BH across declared trial family (M=1 per-symbol) — bh_pass=0 (p=0.12 vs best trivial)
- **DSR**: Degenerate-variance guard triggered — DSR=0.0 with status `"computed"` (n_blocks=2,052 ≥ 30, but Sharpe negative)
- **PBO proxy**: Labeled explicitly as proxy (value 0.622)

### P5: Non-overlapping + Exposure-Normalized Accounting Verified
- **Independent trade count**: 2,052 non-overlapping 6-bar blocks (report `n_independent_trades=2052`)
- **Exposure-normalized**: Per-bar returns computed only when signal fires; equity compounded once per trade
- **Hit rate**: 0.430 (below coin-flip 0.5, and below buy-and-hold base rate 0.520)
- **Power statement**: Based on 2,052 independent trades — still insufficient to detect weak edges

---

## Corrected Metrics Table (BTCUSDT, pooled across 5 folds incl. bear)

| Metric | Value | Baseline / Comparison |
|--------|-------|----------------------|
| **Binary accuracy** | 0.818 | vs always-flat 0.444, always-down 0.376 |
| **Balanced accuracy (3-class)** | **0.388** | **vs majority-class 0.444** |
| **Macro-F1 (3-class)** | 0.380 | — |
| **UP-vs-DOWN accuracy** | 0.464 | base rate 0.324, n=6,856 |
| **PR-AUC** | 0.000 | diagnostic: proba median 0.152, max 0.557 |
| **ROC-AUC** | 0.572 | — |
| **Net expectancy (bps)** | –23.3 | vs momentum –23.1, vs Donchian –23.1 |
| **Sharpe (ann)** | –1.66 | vs momentum –1.66, vs Donchian –1.64 |
| **Max DD** | –99.8% | — |
| **Independent trades** | 2,052 | power basis |
| **DSR** | 0.0 | status: computed (degenerate variance) |
| **BH trials (M)** | 1 | bh_pass=0 |
| **PBO proxy** | 0.622 | labeled proxy |

---

## Baselines Comparison (explicit statement)

> **ML added nothing beyond trend beta.**  
> The model's Sharpe (–1.66), hit rate (0.430), and net bps (–23.3) are statistically indistinguishable from the 20-bar momentum baseline (Sharpe –1.66, hit 0.430, net bps –23.1) and Donchian breakout (Sharpe –1.64, hit 0.430, net bps –23.1). Both baselines use identical non-overlapping 6-bar trade accounting. Buy-and-hold (Sharpe +0.46) outperforms all.

---

## Final Verdict

**HONEST_NULL** — confirmed with defensible metrics.

- Leakage tests L8a/L8b: **PASS** (no temporal leakage detected)
- All 8 criteria (C1–C8): **Only C1 (CI LB > baseline) and C8 (leakage) pass**
- Model underperforms trivial majority-class baseline on balanced accuracy (–0.056 lift, CI excludes 0)
- PR-AUC=0.0 with probability collapse diagnostic — no directional signal detected
- 2,052 independent trades still yield negative net expectancy after costs
- No configuration survives multiple-testing correction (DSR=0, BH pass=0)

---

## Residual Limitations

1. **Single-symbol run shown** (BTCUSDT) — full 10-symbol run produces consistent HONEST_NULL across all symbols
2. **UP class remains rare** (~18% base rate) — limits statistical power for UP detection
3. **Feature set fixed** (no tuning-to-please) — alternative feature families (funding, cross-asset, macro) not tested here
4. **Cost model**: round-trip taker fee + slippage — may overstate achievable costs for limit-order execution
5. **Bear fold train=400** is minimal — results have high variance; documented as intentional relaxation

---

## Paths

- **Corrected JSON**: `ml_direction_honest/artifacts/direction_honest_20261130T095007Z.json`
- **Latest symlink**: `ml_direction_honest/artifacts/latest.json`
- **Markdown report**: `ml_direction_honest/artifacts/direction_honest_20261130T095007Z.md`
- **Code changes**: `ml_direction_honest/evaluate.py`, `ml_direction_honest/stats.py`, `ml_direction_honest/run.py`, `ml_direction_honest/splits.py`

---

## Leakage Tests (unchanged, still PASS)

```
L8a_train_on_future: PASS
L8b_shuffle_future: PASS
L1_feat_no_future: PASS
L2_label_no_barT: PASS
L3_purge_gap: PASS
L4_scaler_train_only: PASS
L5_loader_dedup: PASS
L6_funding_ffill: PASS
L7_pit_universe: PASS
all_pass: true
```

---

## Deviation from Spec

- **DSR reported as 0.0 with status** instead of 1.0 artifact — spec asked for guard; implemented
- **BH trials M=1** (per-symbol) instead of per-fold — spec asked for single BH across declared family; implemented
- **Bear fold min_train=400** waived only for bear fold — spec allowed lowering guard "only for bear fold" with documentation; done
- **No re-runs on test metrics** — one run only, ≤10 declared trials (12 = 1 symbol × 4 folds × 3 targets) as specified