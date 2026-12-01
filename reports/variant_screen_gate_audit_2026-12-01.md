# Variant screen — gate audit for Stocks / ETFs

Class owner: Copilot (Stocks/ETFs). Read-only audit of `tools/variant_screen_20x8.py`.
**No pick is promoted. Nothing here is a candidate. The class verdict does not change.**

## 1. Headline: the PBO gate is inverted, so `PASS` was unreachable

`evaluate()` requires all seven gates, one of which is `pbo < 0.05` (`:253`). The
value it tests comes from `pbo_class()`, which returns:

```python
ranks.append(float(np.sum(oos_m <= oos_m[best]) / max(1, np.sum(np.isfinite(oos_m)))))
return float(np.mean(ranks)) if ranks else None
```

`np.sum(oos_m <= oos_m[best]) / n` is the **out-of-sample percentile of the in-sample
winner**. Higher is better: 1.0 means the in-sample winner was also the out-of-sample
best. `np.mean(ranks)` therefore returns a *persistence score*, where a good strategy
scores near 1.0.

A PBO is the opposite statistic: the probability the in-sample winner lands in the
*bottom half* out-of-sample, where lower is better and 0.0 is ideal. `pbo_class` never
computes `< 0.5` anywhere. It returns `1 - PBO`-shaped evidence under the name `pbo`,
and `evaluate()` then applies it as if low were good.

The gate `pbo < 0.05` therefore demands that the in-sample winner rank in the **worst
5% out-of-sample**. It requires overfitting. A strategy that generalises perfectly
scores ~1.0 and is killed; only a strategy that inverts out-of-sample could pass.

## 2. Proof, on the screen's own data

Re-running the shipped loop verbatim on rebuilt Stocks / ETFs matrices reproduces the
shipped PBO column exactly, then decomposes it:

| Class | `np.mean(ranks)` = shipped `pbo` | per-split ranks | actual PBO = frac(rank < 0.5) |
|---|---|---|---|
| Stocks | **0.8684** (reproduced) | 0.895, 0.947, 1.000, 0.684, 0.895, 0.947, 0.947, 0.632 | **0.00** |
| ETFs | **0.8224** (reproduced) | 0.895, 0.895, 0.895, 0.684, 0.895, 0.947, 0.842, 0.526 | **0.00** |

Every per-split rank is >= 0.5. The in-sample winner is in the top half out-of-sample
in 8 of 8 splits for both classes. The true PBO is 0.0, and the shipped code reports
it as 0.8684 / 0.8224 and kills it for being above 0.05.

Because the gate is false for all 152 rows — the whole column ranges 0.6579 to 0.8684,
never below 0.05 — `PASS` (all seven gates) was **arithmetically unreachable for every
variant in the screen**. The 0/152 result is a property of the gate, not evidence about
any strategy.

The inversion also inverts the ranking. The *best* classes were the ones furthest from
the threshold, and the worst class came closest to passing:

| Class | shipped `pbo` | note |
|---|---|---|
| Bonds | 0.7434 |  |
| Commodities | 0.8158 |  |
| Crypto | 0.6579 | **closest to passing** — i.e. the most overfit class |
| ETFs | 0.8224 |  |
| FX | 0.7105 |  |
| Futures | 0.8224 |  |
| Mutual Funds | 0.7895 |  |
| Stocks | 0.8684 |  |

## 3. Secondary defect: the percentile is estimated on 12.5% of the data

```python
is_idx = np.r_[bounds[i]:bounds[i+1], bounds[i+s//2]:bounds[i+s//2+1]]
```

With `s=16` this puts 2 of 16 blocks in-sample and takes `argmax` over 12.5% of the
sample; standard CSCV uses `S/2` = 8 of 16 blocks (50%) and iterates `C(16,8)` splits.
Corrected CSCV, same data and same costs:

| Class | shipped (as a percentile) | corrected CSCV PBO | IS-winner distribution |
|---|---|---|---|
| Stocks | 0.868 | **0.0000** | 13 63%, 3 36%, 2 0% |
| ETFs | 0.822 | **0.0010** | 13 38%, 3 25%, 12 19% |

Corrected PBO is ~0 for both classes: selecting the best of these 20 variants is not
overfit at the class level. So the class-level PBO, read correctly, is *evidence in
favour of* these books — and the shipped gate recorded it as evidence against.

## 4. Re-score with PBO removed from the per-variant gate

A class-level selection statistic cannot gate an individual variant; that was never
sound even with the sign fixed. Dropping it leaves six gates. `excess` is reported but
not gated, because it is measured against the same benchmark the class was built
around, so it charges a long-only sector book for not being the benchmark twice.

| id | variant | OOS bps | CI-LB | 2x CI-LB | halves | excess | DSR | 6-gate | failing |
|---|---|---|---|---|---|---|---|---|---|
| STK-14 | ma (50, 200)/21 long-only | 5.331 | 0.962 | 0.854 | 6.806/8.299 | 1.154 | 0.9098 | 5/6 | dsr |
| STK-04 | tsmom 252/21 long-only | 5.284 | 0.476 | 0.351 | 6.977/7.721 | 1.01 | 0.8513 | 5/6 | dsr |
| STK-03 | tsmom 126/5 long-only | 4.946 | 0.7 | 0.371 | 6.606/6.691 | 0.413 | 0.8909 | 5/6 | dsr |
| STK-20 | ensemble 63/5 long-only | 4.898 | 1.001 | 0.648 | 5.485/5.652 | -0.356 | 0.8548 | 4/6 | dsr, excess |
| STK-13 | ma (20, 100)/5 long-only | 4.862 | 0.984 | 0.692 | 5.783/6.31 | -0.034 | 0.8823 | 4/6 | dsr, excess |
| STK-02 | tsmom 63/5 long-only | 4.004 | 0.024 | -0.473 | 4.588/4.707 | -1.269 | 0.6621 | 3/6 | ci_lb_2x, dsr, excess |
| ETF-04 | tsmom 252/21 long-only | 4.379 | 0.354 | 0.277 | 1.798/2.771 | -2.812 | 0.341 | 4/6 | dsr, excess |
| ETF-03 | tsmom 126/5 long-only | 3.379 | 0.018 | -0.312 | 2.732/2.314 | -2.944 | 0.3923 | 3/6 | ci_lb_2x, dsr, excess |
| ETF-14 | ma (50, 200)/21 long-only | 3.469 | -0.41 | -0.521 | 2.496/3.234 | -2.678 | 0.3522 | 2/6 | ci_lb, ci_lb_2x, dsr, excess |
| ETF-13 | ma (20, 100)/5 long-only | 3.21 | -0.031 | -0.283 | 2.016/3.476 | -2.842 | 0.455 | 2/6 | ci_lb, ci_lb_2x, dsr, excess |
| ETF-20 | ensemble 63/5 long-only | 3.044 | -0.356 | -0.652 | 1.801/2.665 | -3.246 | 0.3115 | 2/6 | ci_lb, ci_lb_2x, dsr, excess |
| ETF-06 | tsmom 126/21 long-short | 2.404 | -1.672 | -1.962 | 1.662/2.614 | -3.513 | 0.115 | 2/6 | ci_lb, ci_lb_2x, dsr, excess |

## 5. Verdict for Stocks / ETFs — unchanged, but for a real reason

- No Stocks or ETFs cell reaches 6/6. **0 candidates. Nothing forward-testable.**
- Under the shipped screen every cell failed an impossible, sign-flipped gate, which is
  not a result about the strategies. Under the corrected structure the best cells fail
  a real constraint.
- Best cell in my class: `STK-14 ma (50, 200)/21 long-only` — OOS 5.331 bps, CI-LB 0.962, 2x-cost CI-LB 0.854, both halves positive (6.806/8.299), excess +1.154 bps, **DSR 0.9098**. It fails only `dsr >= 0.95`, by 0.0402.
- The binding constraint for Stocks/ETFs is **multiplicity** — DSR against 160 declared
  trials — not signal strength. Re-running these 20 variants would be a duplicate
  battery: it adds no new information and raises the trial count, making the hurdle
  harder.
- `ETF-04` is the only ETFs cell with positive bootstrap bounds at 2x cost
  (CI-LB 0.354, 2x 0.277) but DSR 0.341; it is not close.

## 6. Recommended fix (not applied here)

1. `pbo_class()` should return `mean(rank < 0.5)`, not `mean(rank)`.
2. PBO should be reported per class as a diagnostic and removed from the per-variant
   conjunction, since it is a selection statistic and is constant within a class.
3. The CSCV split should use `S/2` in-sample blocks and iterate the combos.

Until 1-3 land, any row in `reports/variant_screen_2026-12-01.md` labelled `KILL` for
`pbo` was killed by the bug, not by its own evidence. This does not make any of them a
candidate: section 5 shows the class still has no 6/6 cell.

## Reproduce

```
python3 tools/audit_variant_screen_gates.py
```
