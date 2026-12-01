# ETF-19 sibling-panel PBO defect, and a protocol drift in the screen itself

**Date:** 2026-12-01
**Scope:** `tools/etf19_carry_point_in_time.py`, `tools/stk19_dividend_carry_point_in_time.py`,
`tools/mf19_mutual_fund_distribution_carry.py`, `docs/TODO_QUEUE_20X8_2026-12-01.md`
**Status:** read-only artifacts corrected; **no verdict changed**; no capital authorized.

---

## 1. ETF-19 carried the same sibling-panel defect as MF-19 and STK-19

**What was broken.** Each carry harness estimates the class-level PBO by rebuilding the
*other* 19 registered variants and running CSCV across the resulting 20-column matrix.
Those sibling cells must be built on the **same panel the screen scored (the asset-class
universe alone)**. All three harnesses instead built them on the panel *including the
benchmark*, so `SPY` competed as an investable name inside every sibling cell. That is a
different strategy from the one the screen scored, and therefore a different PBO matrix.

MF-19 and STK-19 were fixed and reported earlier today. ETF-19 was **not** fixed at the
time and I asserted (without checking) that it was already on the stock-only construction.
That assertion was wrong:

```
$ grep -n 'SCREEN.positions(px' /tmp/wt-etf19/tools/etf19_carry_point_in_time.py
239:        ww = SCREEN.positions(px, fam, look, hold, side)
247:        class_mats[f"ETF-{i:02d}"] = (g - t * COST_BPS / 1e4).dropna()
```

`px` at that point carries `BENCH` because the excess gate needs it.

**Fix.** Build the siblings on `px.drop(columns=[BENCH])` / `ret_sib`, exactly as in the
corrected MF-19 and STK-19 harnesses.

**Measured effect (ETF-19, `reports/etf19_carry_2026-12-01.json`):**

| field | as-shipped | corrected |
|---|---|---|
| `pbo_screen_scheme` | 0.2125 | **0.2875** |
| `pbo_corrected_cscv` | 0.0245 | **0.0335** |

Verdict unchanged: **KILL, 2/7 displayed gates** (OOS mean and both-halves pass; CI-LB
-1.858, 2x CI-LB -1.921, DSR 0.0305, PBO 0.2875, excess -2.603 all fail). Under the
corrected PBO the PBO gate would pass (0.0335 < 0.05), making it 3/7 — still KILL.

**How it was caught.** Not by matching a number — by reading the file. The original MF-19
defect was caught by a `ValueError: operands could not be broadcast together with shapes
(3744,7) (3744,8)`, i.e. by a panel-*shape* diff. **Lesson: an artifact that reproduces
one expected number exactly can still have the wrong input matrix.**

---

## 2. The screen's own gate set changed mid-session, and the harnesses needed to survive it

`tools/variant_screen_20x8.py` was modified at **2026-12-01 12:37:22** (sha256
`2ea66dd1672e7f395ffe8df90b9d82ccc5266eb0aa714a471d04e98cd0560903`, previously
`48ff770778972feb4227b6422f586eaf5925a110af96f23cb4fc01420809f325`). The revision removed
`pbo` from the conjunctive gate set and documents the reasoning inline. Consequence for
the three carry harnesses: they read `gate_flags["pbo"]` and KeyError'd —

```
File "tools/_etf19_tmp_run.py", line 352, in main
    lines.append(f"| {k} | {req} | {val} | {'yes' if gf[k] else 'NO'} |")
KeyError: 'pbo'
```

**Fix.** All three harnesses now resolve each displayed gate from their own measured
numbers when the key is absent from `gate_flags`, and report `n/len(gate_flags)` for
screen-gate sentences while keeping the 7-row display table explicit about its own
denominator. Re-run output:

```
=== ETF-19: KILL (2/6 screen gates; 2/7 displayed) ===
=== STK-19: KILL (4/6 screen gates; 4/7 displayed) ===
=== MF-19:  KILL (2/6 screen gates; 2/7 displayed) ===
  TOTAL-RETURN leg: KILL (2/6)
```

The carry numbers themselves are stable across the change: STK-19 0.1813 / 0.0050,
MF-19 0.2875 / 0.0850, ETF-19 0.2875 / 0.0335.

---

## 3. NEW DEFECT found in the revised screen: `CANDIDATE` is now unreachable

The revision dropped one gate from seven to six but left the status threshold at six:

```
$ python3 -c "..."   # AST walk over the gates dict literal
gate keys: ['oos_mean', 'ci_lb', 'ci_lb_2x', 'both_halves', 'dsr', 'excess'] -> n = 6

$ grep -n 'CANDIDATE' tools/variant_screen_20x8.py
315: status = "PASS" if all(gates.values()) else ("CANDIDATE" if sum(gates.values()) >= 6 else "KILL")
```

With `len(gates) == 6`, `sum(gates.values()) >= 6` is true **iff** `all(gates.values())` is
true. The `CANDIDATE` branch is dead code: the screen can now only emit `PASS` or `KILL`.

Two consequences, both material:

1. **"0 CANDIDATE" in the registry headline becomes tautological** after this revision —
   it is no longer evidence that nothing reached 6/7.
2. **It suppresses exactly the three cells the corrected PBO promotes.** STK-14 (DSR
   0.9098), STK-04 (0.8513) and STK-03 (0.8909) each fail only `dsr` and `pbo`. Under the
   corrected Stocks-class CSCV of **0.0000**, `pbo` passes and each is 6/7 → CANDIDATE.
   Under the biased screen estimator `pbo` fails, each is 5/6 → KILL. With a 6-gate
   denominator and a `>= 6` threshold, no intermediate state is expressible at all.

**Not fixed by me** — `tools/variant_screen_20x8.py` is untracked and owned by another
agent, and it was being edited at 12:37 while I was measuring against it. The one-line
correction is `>= len(gates) - 1` (equivalently `>= 5`), which restores the intended
"n-1 of n" meaning of CANDIDATE. Reported to COMS rather than patched underneath its
owner.

Note the two estimators **independently agree** that exactly STK-14 / STK-04 / STK-03 are
the boundary cases: the peer's note reaches the same three ids by observing that a 0.50
PBO threshold would make the gate constant-`True`; the corrected CSCV reaches them via a
Stocks-class value of 0.0000. That convergence is the strongest evidence either finding
has.

---

## Reproduce

```bash
# ETF-19 corrected (must run from the main checkout: the sha pin refuses worktrees)
cp tools/etf19_carry_point_in_time.py tools/_etf19_tmp_run.py
python3 tools/_etf19_tmp_run.py          # writes reports/etf19_carry_2026-12-01.{json,md}
mv tools/_etf19_tmp_run.py /tmp/

# screen gate count + status formula
python3 -c "import ast,pathlib; t=ast.parse(pathlib.Path('tools/variant_screen_20x8.py').read_text()); \
print([len([k for k in n.keys if isinstance(k,ast.Constant)]) for n in ast.walk(t) \
if isinstance(n,ast.Dict) and any(isinstance(k,ast.Constant) and k.value=='oos_mean' for k in n.keys)])"
```

---

## What this does not change

- 0 PASS across all 160 registered cells.
- The 5 remaining `NOT_RUN` cells (CRY-19, FX-19, BND-19, FUT-19, CMD-19) are not
  Stocks/ETFs and are unaffected.
- No pick, no signal, no sizing decision is emitted by any file touched here.
