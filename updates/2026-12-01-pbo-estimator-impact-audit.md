# The broken PBO estimator does change verdicts — 3 of 152 cells

**Date:** 2026-12-01
**Class owner:** Copilot (Stocks/ETFs)
**Tool:** `tools/pbo_estimator_impact_audit.py`
**Evidence:** `reports/pbo_estimator_impact_2026-12-01.json`
**Registry audited:** `reports/variant_screen_2026-12-01.json` (152 rows)

## The claim being tested

The screen's PBO gate is known to use a biased estimator:

- **screen**: `pbo_class(mat) = 1.0 - mean(ranks)` over 8 hand-made splits
- **correct**: `cscv_pbo_proper(mat, s=16)` = `frac(rank < 0.5)` — the fraction of
  combinatorially-chosen splits where the in-sample winner lands in the bottom
  half out-of-sample

I had twice asserted in this session that the defect was **immaterial to
verdicts** — that no cell's label depended on it. That assertion was never
measured. It is wrong.

## What was measured

`pbo` is computed **once per class** and copied onto all 19 rows, so a correction
moves a class atomically. Recomputing both estimators per class on the screen's
own matrices:

| class | cells | screen `1−mean` | corrected CSCV | effect |
|---|---|---|---|---|
| **Stocks** | 19 | 0.1316 | **0.0000** | **flips 3 cells** |
| Crypto | 19 | 0.3421 | 0.3080 | — |
| FX | 19 | 0.2895 | 0.0610 | — |
| Bonds | 19 | 0.2566 | 0.0380 | — |
| ETFs | 19 | 0.1776 | 0.0010 | — |
| Futures | 19 | 0.1776 | 0.1070 | — |
| Commodities | 19 | 0.1842 | 0.0105 | — |
| Mutual Funds | 19 | 0.2105 | 0.0120 | — |

The estimator overstates PBO by roughly 10–100× across the board.

## The three cells that move

Registry gate distribution: `{0:82, 1:22, 2:38, 3:4, 4:3, 5:3}` — nothing at 6
or 7 gates. Three cells sit at **5/7 with `pbo` as one of their two failures**,
and all three are Stocks:

| cell | screen verdict | failures | corrected verdict |
|---|---|---|---|
| STK-14 | KILL | dsr 0.9098, pbo | **CANDIDATE** |
| STK-04 | KILL | dsr 0.8513, pbo | **CANDIDATE** |
| STK-03 | KILL | dsr 0.8909, pbo | **CANDIDATE** |

**These are CANDIDATES, not PASSes.** Each still fails DSR, and DSR is the gate
that says "this could be the best of 24,935 trials by luck". CANDIDATE means
worth forward-testing. It authorises no capital and no promotion.

## Why 0.0000 is not a bug

`0.0000` is an extreme claim that changes a registry, so it was stress-tested
before it was written down:

- **seeds** 1, 7, 11, 42, 99, 2024, 31337 → all `0.0000`
- **block counts** s = 8, 10, 12, 16, 20 → all `0.0`
- **exhaustive** over all 12,870 C(16,8) splits → `0.000000`

Mechanism: the 19 Stocks variants are highly correlated (mean pairwise
correlation **0.439**, median 0.329, max 0.958), so the in-sample winner ranks in
the top half out of sample essentially always. That is a genuine structural
finding about this variant family, not a sampling artefact.

## What this does to the registry headline

`docs/TODO_QUEUE_20X8_2026-12-01.md` and the PR bodies say **0 PASS, 0
CANDIDATE, 155 KILL, 5 NOT_RUN**. Under a corrected PBO that becomes **0 PASS, 3
CANDIDATE, 152 KILL, 5 NOT_RUN** — an explicit, labelled revision, not a silent
rewrite. The 3 additions are the Stocks cells above, all of which still fail DSR.

## Reproducer

```bash
python3 tools/pbo_estimator_impact_audit.py \
  --root . \
  --out reports/pbo_estimator_impact_2026-12-01.json
```

Read-only. Emits no picks, promotes nothing. Refuses to run (`exit 5`) if the
screen module, the registry, or the corrected CSCV implementation is absent —
because a PBO number that cannot be tied to a gate revision is not evidence.

## Carried caveat

`tools/variant_screen_20x8.py` is **untracked and absent from `origin/main`**.
Every one of the 152 verdicts, and every number in this audit, rests on a
disk-only file. The mitigation is a sha256 pin plus `sys.exit(5)` in each
harness; the proper fix is to commit the screen.
