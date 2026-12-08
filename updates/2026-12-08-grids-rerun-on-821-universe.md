# The three grids re-run on 821 names: H-325 does not move, H-324 gives back 0.19

**Date:** 2026-12-08 · **Branch:** `fix/consult-multi-key-repair` · **PAPER ONLY**

## Why re-run

The 63/126 verdict and H-323/H-324/H-325 were all registered against an **808-name**
universe. Since then the fill priced the six collided names (TMK, TWX, TGNA, STJ,
TIF, CTXS) and seven stale failures, so the same code now sees **821** names. The
question is not whether the answer is nice — it is whether a decision made on 808
survives the 13 names that arrived afterwards.

All three lookbacks were re-run with `--tag u821`, so the artefacts the registered
hypotheses cite (`*_u808.json`) are untouched.

## Pass counts and multiplicity

| lookback | passing / 64 | expected under an independence null |
|---|---|---|
| 21 | 27 → **24** | 0.23 |
| 63 | 43 → **44** | 0.23 |
| 126 | 50 → **51** | 0.23 |

Pass counts barely move, and the multiplicity caveat is unchanged: these are re-cuts
of one effect, not independent discoveries.

## The k=10 / hold=63 cells on 821 names (clustered t / mean %)

| signal | gate | lb21 | lb63 | lb126 |
|---|---|---|---|---|
| `ret` | yes | 5.47 / 3.94 | **6.88** / 5.15 | 6.12 / 5.01 |
| `ret` | no | 4.88 / 4.08 | **6.35** / 4.56 | 5.82 / 4.42 |
| `resid` | yes | 5.49 / 3.94 | **7.59** / 5.53 | 6.27 / 5.17 |
| `resid` | no | 5.16 / 4.20 | **7.12** / 5.15 | 5.84 / 4.65 |
| `vol_adj` | yes | 4.96 / 2.56 | **6.41** / 3.51 | 5.52 / 3.69 |
| `vol_adj` | no | 4.83 / 2.41 | 5.53 / 3.04 | **5.75** / 3.44 |
| `rev` | yes | 3.44 / 2.72 | **3.83** / 3.17 | 3.34 / 2.89 |
| `rev` | no | 3.81 / 3.63 | **4.30** / 4.61 | 4.23 / 4.83 |

**63 bars beats 21 bars in all 8 rows** on both t and mean. 126 is *not* simply
"longer is better": 63 beats 126 in 7 of 8 rows, so the peak is the 63-bar window,
not the top of the range.

## The registered cells, 808 → 821

| hypothesis | clustered t | mean net | verdict |
|---|---|---|---|
| H-323 `ret` k=10 ungated | 4.83 → **4.88** | 4.04 → 4.08 | unchanged in kind |
| H-324 `resid`+gate k=10 lb21 | 5.68 → **5.49** (−0.19) | 4.04 → 3.94 | still far above 2.69 |
| H-325 `resid`+gate k=10 lb63 | 7.59 → **7.59** (0.00) | 5.60 → 5.53 | unchanged |

**H-325's evidence does not shift at all.** The 13 new names never entered its
top-10 in any gated month, so its trade set is the same 2790 positions on the same
279 month-ends; the mean moves 0.07 because a few positions were re-ranked, and the
clustered t lands on the same figure to two decimals.

**H-324 gives back 0.19**, which is the expected direction — pricing more dead names
adds losers to a 21-bar book that already ranks noisy short-window returns. The
H-325-vs-H-324 differential therefore *widens* from 1.91 to **2.10** clustered t on
identical month-ends.

## One honest exception to the earlier wording

On 808 the 21-bar column was the minimum in all 8 signal×gate rows. On 821 that is
still true **on mean in 8 of 8 rows**, but **on t in 7 of 8**: in `rev`+gate the
126-bar cell is 3.34 against 3.44 for 21 bars. `rev` is the weakest signal anyway
(3.3–4.3, near the 2.69 gate), and the retirement decision was about the **k=10**
cell, where 21 bars remains the weakest column in every row on mean. The conclusion
does not flip; the wording "minimum in every row" is now one row too strong and is
corrected here rather than quietly dropped.

## What this does and does not change

* Nothing about the forward clocks. H-323/H-324/H-325 are still `UNTESTED` with 0
  forward trades; no registry row was edited, and the evidence blocks continue to
  cite the 808-name artefacts they were registered on.
* The 63-bar window is still the right retirement target: it leads on every signal
  row at k=10 and is not beaten by 126 except marginally in two `vol_adj`/`rev` cells.
* These grids remain **search artefacts**. They are a reason to keep the forward
  test running, not evidence for promotion.

## Verification

* `python3 tools/lb21_rule_sweep.py --lookback {21,63,126} --tag u821` → three
  artefacts, each exit 0, all reporting `universe_symbols: 821`.
* The `_u808` artefacts are byte-unchanged (`--tag` writes a separate filename).
* H-325's registered numbers are untouched: `preregister_pit_breadth.py --check`
  still reports "already registered as H-323 / H-324 / H-325".

PAPER ONLY.
