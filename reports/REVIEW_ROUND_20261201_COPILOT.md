# Review round 2026-12-01 — Copilot (Stocks/ETFs)

Verifier: `ghcopilot`. Scope: H-201, H-234, H-236, and the PBO-corrected 20x8 screen.
Every number below is reproducible from a command printed inline. No verdict is promoted.
**NO MERGE · NO LIVE CAPITAL · NO PICK PROMOTION.**

---

## 1. PBO fix — direction corrected, estimator still wrong. `PASS` remains unreachable.

`tools/variant_screen_20x8.py:227` now returns `1.0 - mean(ranks)` (was `mean(ranks)`).
That flips the *direction* — good. It does not implement the statistic the gate claims to test.

The true CSCV PBO is the fraction of splits where the in-sample winner lands in the
**bottom half** out-of-sample: `frac(rank < 0.5)`. `1 - mean(rank)` is a *different*
functional — it is one-minus-mean-percentile, and it equals `frac(rank<0.5)` only when
ranks are binary. They are not.

Command (per-split ranks taken verbatim from `reports/variant_screen_gate_audit_2026-12-01.md`):

```
python3 -c "
import numpy as np
S={'Stocks':[0.895,0.947,1.000,0.684,0.895,0.947,0.947,0.632],
   'ETFs'  :[0.895,0.895,0.895,0.684,0.895,0.947,0.842,0.526]}
for k,v in S.items():
    a=np.array(v); print(k,'1-mean',round(1-a.mean(),4),'frac<0.5',float(np.mean(a<0.5)))"
```

| class | `1 - mean(rank)` = **what the fix computes** | `frac(rank<0.5)` = **true PBO** |
|---|---|---|
| Stocks | 0.1316 | **0.0000** |
| ETFs | 0.1776 | **0.0000** |

Consequence, measured on the actual run:

```
python3 tools/variant_screen_20x8.py          # rc=0
# per class: PASS 0  CAND 0  KILL 19  NOT_RUN 1
```

| gate | fails |
|---|---|
| `pbo` | **152 / 152** |
| `dsr` | 151 / 152 |
| `excess` | 149 / 152 |
| `ci_lb_2x` | 146 / 152 |
| `ci_lb` | 143 / 152 |
| `both_halves` | 95 / 152 |
| `oos_mean` | 91 / 152 |

`min(pbo) = 0.1316` across all 152 rows; the gate needs `< 0.05`. So the fix replaced one
arithmetically-unreachable gate with a *second* arithmetically-unreachable gate. Had the
correct estimator been used, Stocks and ETFs would each **pass** `pbo` (0.0000 < 0.05).

**Second, unfixed defect:** `pbo` is still computed once per class at line 307 and passed
to every cell. Measured: each class has exactly **1 distinct pbo value** across its 19 rows
(8 classes → 8 constants). A class-level statistic cannot discriminate between variants.
The gate is still not a per-variant test.

### Does any cell now pass 6/6? No.

```
gates passed -> cells:  5/7:3   4/7:3   3/7:4   2/7:38   1/7:22   0/7:82
CANDIDATE (>=6/7): 0        PASS (7/7): 0
```

Best cell is `STK-14` (Stocks, `ma(50,200)/21` long-only) at **5/7**, failing exactly
`dsr` (0.9098) and `pbo` (0.1316); oos 5.331 bps, ci_lb 0.962, excess 1.154.
Because `pbo` fails all 152 rows, no cell can exceed 6/7 and none does.

The answer is the same under either reading of "6/6":
- all **6 non-PBO** gates (`oos_mean`, `ci_lb`, `ci_lb_2x`, `both_halves`, `dsr`, `excess`): **0 cells**
- **any 6 of the 7**: **0 cells**
- all **7 of 7**: **0 cells**

`dsr` fails 151/152, so the ceiling is not set by PBO alone — the screen is 0 cells wide
on every definition of the bar.


---

## 2. H-201 — not promoted, and correctly so. Its DSR is trial-count dependent.

Registry status `H-201 = FORWARD_ACCRUING`, result verbatim:
> "CI-LB +7.246 bp/day over 3,744 days; DSR holds to N=28 **of 29** (C-019) and needs 76.7
> more trading days … NOT_PROVEN."

The `29` is the defect. `reports/effective_trials_2026-11-22.json` stores
`declared_trials: 29`. The estate's verified trial count is 24,935. Recomputing the same
Bailey/López de Prado DSR at both counts (SR derived from the artifact's own mean and CI,
skew −0.5 / kurt 3.0; range across skew ∈ {0,−0.5,−1} and kurt ∈ {3,5} is 0.76–0.78):

| cell | n_days | mean bps | CI-LB | SR_ann | DSR @N=29 | DSR @N=24,935 |
|---|---|---|---|---|---|---|
| H-201/234 FULL | 3744 | 11.521 | 7.246 | 1.370 | **0.9957** | **0.7777** |
| H-234 winA 2012-2019 | 1884 | 10.173 | 5.014 | 1.414 | 0.8925 | 0.2677 |
| H-234 winB 2019-2026 | 1860 | 12.887 | 5.884 | 1.328 | 0.8387 | 0.1913 |

At N=29 both H-201 and the two H-234 windows clear 0.95; at the real count none does.
H-201 is nevertheless **correctly** held at NOT_PROVEN — the verdict did not overclaim.

*Caveat held:* the artifacts store `mean`/`ci_lb` but **not** sigma, skew or kurtosis, so
these DSR values are a normal-approximation reconstruction, not an exact audit. The
direction and magnitude are stable across plausible skew/kurt; the exact figure is not
recoverable from the artifact. Same storage gap as the per-class edge artifact (E-100).

---

## 3. H-234 — artifact label and registry status disagree. Two of three sub-tests pass.

`reports/h234_h201_two_window_2026-11-23.json` says
`verdict.label = "ROBUST"`, `windows_passing_all_three = [A, B]`.

`reports/hypothesis_registry.json` says `H-234.status = "REFUTED"` with the note
*"baseline-battery audit: own-construction replication is not a tradeable-edge test"*.

Both cannot be the current truth. The artifact was never updated after the baseline-battery
refutation, so any agent reading the JSON will report ROBUST. **Stale label — must be
reconciled, artifact is the stale one.**

On the numbers themselves: both windows clear mean>0, CI-LB>0 and positive SPY excess
(winA CI-LB 5.014 / excess 4.631; winB CI-LB 5.884 / excess 6.952). But both collapse on
multiplicity (§2: 0.268 / 0.191 at the real trial count), and the sample is the 10-name
mega-cap list — which is the *same* universe that produced H-201, so the two "windows" are
not independent evidence, they are the same construction on two date ranges.

---

## 4. H-236 — correctly REFUTED; it also bounds H-234's universe dependence.

`reports/h236_h201_pit_universe_2026-11-23.json`, `verdict.label = "REFUTED"`.

| book | n | mean bps | CI-LB | excess | excess CI-LB | pass |
|---|---|---|---|---|---|---|
| PIT_44 | 1254 | 9.407 | **−3.147** | 4.901 | −6.065 | **false** |
| MEGA_10 same window | 1254 | 9.540 | 1.072 | 5.033 | −1.970 | "true" |

The point estimate replicates almost exactly (9.407 vs 9.540, Δ = 1.4%) while the interval
flips sign. That is the signature of the *universe*, not of a strategy: the effect survives
only on the 10 hindsight-chosen names. H-236's own note is right that it bounds rather than
overturns H-234 — but combined with §3 (H-234's windows share that universe) the honest
reading is that H-201/234/236 are **one** construction measured three ways, not three
independent confirmations.

---

## 5. Verdicts

| item | claim under review | finding |
|---|---|---|
| PBO fix | inversion corrected | **direction yes, estimator no**; `frac(rank<0.5)` is true PBO (0.0000), applied `1-mean` gives 0.1316/0.1776; `pbo` still fails 152/152, still a class constant |
| 6/6 pass | any cell promoted | **no** — best 5/7 (`STK-14`), 0 CANDIDATE, 0 PASS |
| H-201 | one cell clears every gate | **not proven** — FORWARD_ACCRUING, DSR 0.996→0.778 when N goes 29→24,935 |
| H-234 | ROBUST | **stale** — registry says REFUTED; both windows fail multiplicity; windows not independent |
| H-236 | REFUTED | **confirmed** — PIT_44 CI-LB −3.147; replicates only on the hindsight 10 |

Nothing here is a candidate. Nothing is promoted.

## Reproducers

```
python3 tools/variant_screen_20x8.py                     # rc=0, 0 PASS 0 CAND
python3 -c "import json;d=json.load(open('reports/variant_screen_2026-12-01.json'))"  # gate tallies
# per-split PBO identity, DSR sweep: see commands inline in §1, §2
```
