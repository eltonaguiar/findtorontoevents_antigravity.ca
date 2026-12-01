# Fixing the gatekeeper mask, retesting the variance gate, and a replication pack

**Date:** 2026-12-01

Three follow-ups from the previous round, each of which changed a claim. **This supersedes the ML
numbers in `updates/2026-12-01-ml-verify-sizing-settle-paper.md`** — that doc quoted 0.6785/0.6801,
measured before the mask fix below.

## 1. Fix the gates — the mask was missing a forward profit factor

**What was wrong.** Leakage masking is ON by default (`_drop_leakage_enabled()` returns True unless
`ML_GATE_DROP_LEAKAGE=0`), so the production path is the masked one — correct default. But the mask
covered `forward_wr`, `strat_fwd_wr`, `eb_forward_wr`, `age_hours` and **missed `strat_fwd_pf`**, which
the code describes as *"Strategy forward performance (from REAL tracked outcomes)"*. It sits at index 7,
immediately next to `strat_fwd_wr` at index 6, which was already masked.

In the production-clean path it was populated on **3,341 of 3,500 picks**, and on its own scored AUC
**0.617 pooled and 0.787 within FOREX** — better than the full model achieved in that class.

**What changed.** `_LEAKAGE_FEATURE_INDICES` is now `(5, 6, 7, 19, 30)`. The two trade-count columns
(8, 9) are deliberately left unmasked: populated but signal-free (AUC 0.508, 0.503).
Regression test: `tests/test_gatekeeper_leakage_list.py` (7 tests, passing) fails if any
forward-performance feature is added to `FEATURE_NAMES` without being masked.

**Measured effect** (`research/GATEKEEPER_LEAKAGE_AUDIT_2026-12-01.md`):

| | unmasked | masked | delta |
|---|---|---|---|
| pooled | 0.7057 | 0.6842 | +0.0215 |
| CRYPTO (1,835) | 0.758 | 0.7083 | **+0.0497** |
| ETF (588) | 0.5816 | 0.5642 | +0.0174 |
| EQUITY (782) | 0.5729 | 0.5587 | +0.0142 |
| FOREX (204) | 0.7573 | 0.7584 | −0.0011 |
| COMMODITY (50) | 0.4587 | 0.4587 | 0.0 |

**What is still unexplained, and I am not guessing at it:** FOREX keeps a 0.758 AUC with the entire
forward-performance family masked, driven by `ml_composite_score`, `tp_dist_pct` and `trust_score` —
none of which look forward-looking by name. Either one is computed with hindsight or 204 picks is too
few for a 3-fold AUC to mean anything. Flagged as open.

**A methodological bug in my own first attempt:** the first version of the audit compared the masked
matrix against itself (the loader masks by default), so every delta came out exactly 0.0000 and it
looked like there was no leakage. Fixed by loading twice with the env flag flipped. The lesson is
recorded because an audit that can only return "clean" is worse than no audit.

## 2. Retest the gate — no gate survives

`research/VAR_SWAP_GATE_SEARCH_2026-12-01.md`: eleven economically distinct gates on 238 months, each
against a block-permutation null (2,000 draws, 6-month blocks), then Bonferroni for having been the
winner of eleven tries.

| gate | months | mean month | Sharpe | p (perm) | p (Bonferroni) |
|---|---|---|---|---|---|
| always (no gate) | 238 | 5.411% | 0.586 | 1.0 | 1.0 |
| v2 sealed | 116 | 7.435% | 1.045 | 0.2354 | 1.0 |
| contango | 208 | 7.458% | 0.909 | 0.0300 | 0.3298 |
| rv_falling | 131 | **9.108%** | **1.19** | 0.0570 | 0.6267 |
| har_vrp | 84 | 7.543% | 0.842 | 0.3003 | 1.0 |

**None passes.** The best raw p (`contango`, 0.03) becomes 0.33 after correction. The best mean
(`rv_falling`, 9.1%/month) has p 0.057 raw and 0.63 corrected.

The correct reading is not "the premium is fake" — the unconditional 5.411%/month is not in question.
It is that **the premium is not timable with these inputs**: no filter on VIX, realised vol, the term
structure or a HAR forecast of variance selects better months than chance. A gate's only defensible job
here is exposure reduction, which is a risk decision rather than an edge.

## 3. Replication pack

`research/REPLICATION_2026-12-01.md`: environment, gitignored data and how each cache is rebuilt, run
order with runtimes, the table of numbers to compare against, five invariants a reviewer should try to
break, and the known limitations stated up front.

## Verification

- `py_compile` clean on both new scripts and on the edited `gatekeeper.py`.
- `pytest tests/test_gatekeeper_leakage_list.py` — **7 passed**.
- Gate search ran to exit 0; `always` returns p=1.0 as a sanity check (a random subset of all months
  cannot beat the mean of all months), which confirms the permutation machinery is not producing
  spurious significance.
- Leakage audit ran to exit 0; populated counts are measured on the unmasked load, so a masked load
  cannot make the columns look empty and the audit cannot silently pass.
- `verify_gatekeeper_cv.py` re-run against the fixed mask: pooled **0.678** (CI 0.660–0.695), logistic
  **0.679**, time-ordered **0.62**.

## Limitations

- The leakage audit uses a smaller model than the baseline (depth 3 / 60 iters / 3 folds vs depth 4 /
  200 / 5) to fit the box's runtime. The two arms are compared with each other, so the delta is sound;
  the absolute levels are not comparable with the 0.678 baseline.
- The mask fix changes what `ML_GATE_DROP_LEAKAGE=1` masks, so the next retrain will produce a
  different bundle. That retrain has **not** been run — it overwrites a model currently serving picks.
- FOREX and COMMODITY per-class gates remain untrustworthy for the reasons above.
