# The 21-bar horizon is retired: same-universe grids at 63 and 126 beat it everywhere

**Date:** 2026-12-08 · PAPER ONLY — no orders, no capital.

This closes §6 of `updates/2026-12-08-lb21-family-retirement-review.md`, which
pre-committed the decision rule before any 63/126 data existed:

> `lb63_top10` or `lb126_top10` ≥ 6.03 → retire the 21-bar horizon outright;
> below 6.03 → the horizon claim is confounded with breadth and lb21 stays.

Both horizons clear the bar. The 21-bar horizon is retired.

## Method (what makes this comparison clean)

The sweep in `tools/lb21_rule_sweep.py` was parameterised on its lookback
(`--lookback N`, default 21) and given `--tag` so a re-run on a newer price
universe cannot overwrite the artefact a registered hypothesis cites.

All three grids below ran on **the same 808 priced constituents**, the same 372
PIT month-ends, the same 10 bps round-trip cost, the same clustered-t gate
(≥ 2.69), and the same 64 cells (4 signals × k∈{1,2,5,10} × hold∈{21,63} × market
gate on/off). Only the ranking window differs.

Artefacts: `reports/forward/lb_rule_sweep_u808.json` (lookback 21),
`lb_rule_sweep_lb63_u808.json`, `lb_rule_sweep_lb126_u808.json`.

## Result — matched cells, hold=63, SPY-200 market gate

| signal | k | t @ 21 bars | t @ 63 bars | t @ 126 bars | mean% @ 21 | mean% @ 63 | mean% @ 126 |
|---|---|---|---|---|---|---|---|
| `resid` | 1 | 2.46 | **3.15** | 2.91 | 7.49 | **10.16** | 9.18 |
| `resid` | 2 | 2.89 | 4.36 | **4.57** | 4.88 | 7.90 | **8.61** |
| `resid` | 5 | 4.94 | 5.90 | **6.57** | 4.82 | 6.04 | **7.15** |
| `resid` | 10 | 5.68 | **7.59** | 6.29 | 4.04 | **5.60** | 5.17 |
| `ret` | 1 | 2.66 | **3.65** | 3.04 | 5.16 | **8.47** | 5.83 |
| `ret` | 2 | 2.97 | 5.03 | **5.11** | 4.12 | 6.99 | **7.33** |
| `ret` | 5 | 4.60 | 6.09 | **6.52** | 4.21 | 5.90 | **6.59** |
| `ret` | 10 | 5.45 | **7.08** | 6.22 | 3.92 | **5.29** | 5.11 |

**The 21-bar column is the minimum of its row in all 8 rows, on both statistics,
at every breadth and for both signals.** This is not a single lucky cell: it holds
at k=1 through k=10, with and without the market gate (full grid in the JSONs).

Cell counts: **27/64** clear the gate at 21 bars, **43/64** at 63 bars, **50/64**
at 126 bars. The best cell overall is `resid` k=10 h=63 gate at 63 bars —
**t 7.59, mean 5.60%, n 2,790** — versus **5.68 / 4.04%** for the same cell at 21
bars.

63 and 126 each win somewhere: 126 has the higher per-name mean at k=5 (7.15% vs
6.04%) because it is still ranking on a strong 5-name book, while 63 has the
higher t at k=10 (7.59 vs 6.29) because a 63-bar window admits more eligible
names per month. Both dominate 21 bars; neither dominates the other, so the
horizon question is settled without having to pick between them.

## The registered evidence moved while the universe filled

H-323/H-324 cite **t 6.03, mean 4.27%** from a **775-name** universe artefact.
Re-running the identical 21-bar grid on today's **808-name** universe gives
**t 5.68, mean 4.04%**.

That is a −0.35 t shift from pricing 33 more constituents, and it is the
delisting-bias upper-bound caveat made concrete: the missing names are
disproportionately losers, so every coverage gain presses the historical t down.
Two consequences, both of which stay on the record:

* The numbers in `reports/hypothesis_registry.json` for H-323/H-324 remain the
  ones they were registered with, and are **upper bounds**, not live estimates.
* Any horizon that only barely cleared 2.69 on this evidence should be expected
  to fall through as coverage completes. The 21-bar row is exactly that kind of
  margin; the 63-bar row is not.

## Verdict

1. **Retire `lb21` as a promotion candidate.** It is no longer the best cell on
   identical data, its margin is the smallest in the family, and its search
   evidence fell when the universe filled. This needs no registry edit: the PIT
   verdict is already `UNIVERSE_DEPENDENT`, and
   `tools/forward_clock_frontier.py:pit_status()` already maps that to
   `promotable False`.
2. **Do not retire the family, the registry rows, or the forward clocks.** H-323
   and H-324 are pre-registered; a pre-registered parent's acceptance criterion
   is not rewritten because a new grid arrived, and their clocks are the only
   forward evidence the family will ever have. They continue and will be read
   against this new context.
3. **The claim to carry forward is `breadth × 63-bar lookback`**, not the 21-bar
   horizon. It is the best-measured cell in the family, and it is not yet
   registered as a forward clock of its own — that is the natural next filing,
   and it must be pre-registered before any of its trades are scored.
4. **Keep stating the universe size next to every horizon claim.** The 775 → 808
   shift is small in names and −0.35 in t. A table that omits the universe is not
   comparable to this one.

## What would overturn this

* An `lb21` cell beating its matched `lb63` cell on a **forward** sample (the
  grids are search evidence; the forward clocks are untouched).
* The 63-bar row failing its own forward clock. The horizon comparison says
  nothing about whether the 63-bar mechanism survives out of sample — only that
  it dominates 21 bars in the search window.

## Verification

* `python3 -m pytest tests/test_lb21_rule_sweep.py -q` → **3 passed**.
* `python3 tools/lb21_rule_sweep.py --lookback {21,63,126} --tag u808` reproduces
  all three JSONs; `--reuse` re-renders the markdown without recomputing.
* A verdict sentence that asserted "the only cell that clears at hold=21 is the
  widest one" was hard-coded from the 21-bar grid and false for 63/126 (16 and 22
  passing cells at hold=21, spanning every k). It now counts and prints the
  passing `top_k` set instead of asserting it.
