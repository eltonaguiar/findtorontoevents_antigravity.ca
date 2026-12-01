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

## 3. CORRECTION TO MY OWN CLAIM: `CANDIDATE` is unreachable — but by design, not by bug

**This section replaces an earlier draft that called this a defect. It is not one.** The
draft was wrong because I read the `status` line without reading the six lines of comment
immediately above it. Recording both the observation and the retraction.

### The observation (still true)

```
$ python3 -c "..."   # AST walk over the gates dict literal
gate keys: ['oos_mean', 'ci_lb', 'ci_lb_2x', 'both_halves', 'dsr', 'excess'] -> n = 6

$ grep -n 'CANDIDATE' tools/variant_screen_20x8.py
315: status = "PASS" if all(gates.values()) else ("CANDIDATE" if sum(gates.values()) >= 6 else "KILL")
```

With `len(gates) == 6`, `sum(gates.values()) >= 6` is true **iff** `all(gates.values())`
is true, so the `CANDIDATE` label is unreachable and the screen can only emit `PASS` or
`KILL`.

### Why it is intended

`grep -n 'CANDIDATE'` with no context window showed the consequence and hid the cause. The
cause is three lines up, in the `gates` dict literal itself (`tools/variant_screen_20x8.py`
lines 296-313, verbatim):

```python
    # PBO is DELIBERATELY NOT a conjunctive gate. pbo_class() returns ONE
    # value per asset class, shared by all 19 cells, so it cannot
    # discriminate between rows. Two failure modes, both verified
    # 2026-12-01 against reports/variant_screen_2026-12-01.json:
    #   threshold 0.05 -> unattainable on a 19-cell class -> constant False
    #   threshold 0.50 -> every observed PBO is 0.13-0.34 -> constant True,
    #     which adds +1 to the `sum(gates) >= 6` fallback and silently
    #     promotes STK-14, STK-04, STK-03 from KILL to CANDIDATE.
    # A constant is not a gate. It is reported as a diagnostic instead.
```

The author named all three boundary cells, named the exact `+1` arithmetic that would
promote them, and chose binary status over an intermediate tier fed by a constant. Leaving
the threshold at 6 is the deliberate way to express "there is no 5-of-6 tier any more".

### What is genuinely left over

Only a wording problem, and it belongs to the registry headline rather than the screen:

- `"0 CANDIDATE"` in `docs/TODO_QUEUE_20X8_2026-12-01.md` is now **tautological** — a
  binary screen cannot report anything else. It should not be read as evidence that "nothing
  reached 6/7". The revision block above the table states the substantive count
  (0 PASS / 3 CANDIDATE / 152 KILL / 5 NOT_RUN under corrected CSCV) instead.
- The three cells are still exactly STK-14 / STK-04 / STK-03, and they are still held at
  KILL by `dsr` alone. That is the correct disposition: **they fail DSR and authorise no
  capital** whether you call them KILL or CANDIDATE.

### Process lesson (the real finding)

`grep -n` finds a line; it does not find a justification. A one-line `grep` on a
deliberate decision produced a confident, wrong bug report in under a minute. The rule this
session keeps re-proving: **before calling something a defect, read the 20 lines above the
line you grepped for.** The author's comment was doing its job; the reviewer was not.

## 4. ETF-19's row was the last table cell disagreeing with its own artifact

Bullet (d) above states that the three carry cells carry their **own** measured PBO
in their reports: ETF-19 0.2875 / 0.0335, STK-19 0.1813 / 0.0050, MF-19
0.2875 / 0.0850. Two of the three rows agreed with that sentence. ETF-19's did not.

**Defect (e-1) - wrong PBO cell.** The row read `0.1776`, which is the ETFs *class*
constant, not the cell's own measurement. `reports/etf19_carry_2026-12-01.json` says
`pbo_screen_scheme 0.2875` and `row_price_only.pbo 0.2875`; the matching `.md` says
`0.2875` on both gate tables (lines 16 and 61). The annotation also described `0.00`
as the corrected CSCV, while the artifact's `pbo_corrected_cscv` is `0.0335`.

**Defect (e-2) - the three carry rows were not column-comparable.** STK-19 and MF-19
put the **price-only** leg in the main metric columns (the screen's definition, chosen
for comparability with the class's other 19 variants). ETF-19 put the **total-return**
leg there instead, so its `OOS bps` of `3.82` was silently a different quantity from
STK-19's `6.21`. ETF-19 now carries price-only - `2.532 / -1.858 / -1.921 / -2.603 /
0.0305` - with the total-return leg (`3.82 / -0.463 / 0.698+2.62 / -2.396 / 0.1559`)
moved into the annotation where STK-19 and MF-19 keep theirs.

**Verification (command and number, not prose):**

```bash
python3 -c "import json;d=json.load(open('reports/etf19_carry_2026-12-01.json'));r=d['row_price_only'];print(r['pbo'],r['oos_mean_bps'],r['ci_lb_bps'],r['excess_bps'],r['dsr'],d['pbo_corrected_cscv'])"
# -> 0.2875 2.532 -1.858 -2.603 0.0305 0.0335
```

Post-edit integrity: `CRLF 219, bare LF 0`; `data rows 160`;
`Counter({'KILL': 155, 'NOT_RUN': 5})` - i.e. **0 PASS, 0 CANDIDATE, 155 KILL, 5
NOT_RUN in the cells**, unchanged by this edit (the `3 CANDIDATE` of bullet (c) is the
7-gate counterfactual, not a cell value). Diff is `3 insertions(+), 1 deletion(-)`:
the bullet (e) block plus the ETF-19 row.

Status is **KILL** under either leg - 2 of 6 gates, failing `ci_lb`, `ci_lb_2x`, `dsr`
and `excess` on both the price-only and the total-return measurement. The correction
makes the row honest, not the variant better.

### Process lesson (second-order, and it caught me twice)

My first pass "found" that STK-19's cells were also wrong - `0.1875` vs the artifact's
`0.1813`, and CSCV `0.0035` vs `0.005`. They were not: I was diffing against the
**stale main-checkout copy** of the queue, which predates the whole revision block. On
the branch the cells already read `0.1813` and `0.0050` and match the artifact. The
rule: **before reporting a cell as wrong, read it from the branch that will be merged,
not from a second working copy.** Comparing two copies of a file finds every difference
between the copies, most of which are one copy being old.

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
