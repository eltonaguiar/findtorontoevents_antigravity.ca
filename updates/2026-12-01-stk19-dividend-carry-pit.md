# STK-19 dividend-yield carry: executed, KILL (4/7) — and the screen is price-only

**Date:** 2026-12-01
**Owner:** Copilot (Stocks/ETFs seat, `copilot-20x8-stocks-etf`)
**Artifacts:** `tools/stk19_dividend_carry_point_in_time.py`,
`reports/stk19_dividend_carry_2026-12-01.{json,md}`,
`reports/stk19_dividend_carry_2026-12-01_fullhistory.{json,md}`
**Queue row:** `docs/TODO_QUEUE_20X8_2026-12-01.md` → STK-19 `NOT_RUN` → **KILL**

---

## What was asked

Take the next open item in `docs/TODO_QUEUE_20X8_2026-12-01.md` for the Stocks
class. STK-19 (`Dividend-yield carry`) was the last Stocks cell still
`NOT_RUN`. Execute it, write evidence, move on.

## What was broken

`tools/variant_screen_20x8.py:150-152` returns `None` for family `carry` with the
comment *"No honest carry series in the cached bars. Do not fabricate one."*

That refusal was correct **for the screen's data** but wrong as a conclusion:

1. **The screen is price-only.** `data/research_cache` holds
   `open/high/low/close` and **no `adj_close`** for every stock in the pool, and
   `load()` (lines 61-71) returns `d["close"]` only. So all 152 screen cells
   credit neither the book nor the benchmark with distributions. For this pool
   that is material: XOM's ~3.4% trailing yield is ~13.5 bps/day of income the
   measurement cannot see, and JPM/JNJ/UNH sit in the same bracket. This is the
   E-73 family — a units error, not a strategy finding.
2. **A yield proxy was obtainable.** Because `adj_t = px_t · a_t`, the ratio
   `ir_t = (1+adj_ret_t)/(1+px_ret_t) − 1` recovers `a_t/a_{t−1} − 1` exactly and
   cannot double-count. Summing over a trailing year recovers the trailing
   dividend yield, with no dividend API and no look-ahead.

So `NOT_RUN` conflated "not in cache" with "not obtainable".

## What was changed

New tool `tools/stk19_dividend_carry_point_in_time.py`, ported from the validated
ETF-19 harness, with three deliberate departures:

1. **Registered window is the screen's window.** `fetch_pair` uses
   `period="max"`, which for XOM/JNJ reaches 1962 — a 16,337-bar panel. The other
   19 Stocks cells were scored on 3,744 bars (2012-01-03..2026-11-20). The
   verdict is therefore computed on a slice restricted to the shared window;
   anything else is a different experiment. The long history is available only
   behind `--full-history` and is written to a separate, clearly labelled
   artifact.
2. **Yield sanity is checked against reality**, not just bounded. Each recovered
   trailing yield is compared with a reference dividend yield and must land
   within a factor of 4.
3. **Signal dispersion is reported**, because a cross-sectional carry test on a
   pool with no yield spread would be vacuous rather than failed.

Also fixed in the tool (carried forward from ETF-19, where both were real
defects): weights persist between rebalances, and both a price-only and a
total-return leg are reported.

## How it was verified

```
$ python3 -c "import py_compile;py_compile.compile(
    'tools/stk19_dividend_carry_point_in_time.py',doraise=True)"
COMPILE OK

$ python3 tools/stk19_dividend_carry_point_in_time.py
panel 2012-01-03..2026-11-20 (3744 bars) bench SPY
measurement window: registered window 2012-01-03..2026-11-20
comparable with STK-01..STK-20: yes
sanity — recovered trailing dividend yield (%):
  AAPL 0.35 / MSFT 1.01 / NVDA 0.24 / AMZN 0.00 / GOOGL 0.26
  META 0.34 / JPM 1.91 / XOM 2.62 / UNH 2.64 / JNJ 2.23
plausible 0-12%: 10/10 — agrees with reference within factor-of-4: 10/10
signal dispersion — mean trailing yield spread across names: 3.88 pp
=== STK-19: KILL (4/7) ===
  PASS oos_mean 6.21 | PASS ci_lb 0.29 | PASS ci_lb_2x 0.278
  PASS both_halves 4.748/3.936
  FAIL dsr 0.3137 | FAIL pbo 0.1813 | FAIL excess -0.118
  dsr@24935: 0.0366  pbo_cscv=0.005
  avg names held 3.0, invested 93.27%
```

The recovered yields are correct to a few tenths on every name (AMZN exactly 0,
as it pays no dividend), which is the check that says the proxy is measuring
income and not an artefact. Dispersion of 3.88 pp means the ranking was a real
cross-sectional decision, not noise.

**Self-found defect in this harness's PBO, corrected after the first run.** The
19 sibling columns were originally built from the same panel used for the
strategy — and that panel carries SPY as a column because the excess gate needs
it. So every "sibling" was silently allowed to hold SPY as an investable name, a
different strategy from the 19 the screen scored, and therefore a different PBO
matrix. Measured both ways on the registered window:

| sibling panel | screen `1−mean` | corrected CSCV |
|---|---|---|
| as-shipped, stocks + SPY | 0.1875 | 0.0035 |
| **corrected, stocks only** | **0.1813** | **0.0050** |

The verdict does not move — 0.005 is far below 0.05, so STK-19 fails PBO under
both estimators regardless — but the published numbers were wrong and are now
the stock-only ones. The same defect was found and fixed in MF-19, where it also
failed to change the verdict. **General rule: a class-level PBO matrix must be
built on exactly the universe the screen scored. A benchmark column that is
harmless inside one strategy is contamination inside a sibling set.**

**Total-return leg (same positions, income included):** KILL **5/7** —
OOS 7.339, CI-LB 1.351, halves 5.623/5.368, **excess vs SPY flips positive
+0.350 bps/day** (from −0.118 price-only). It still fails on DSR 0.5561 and PBO.
This is the expected direction: crediting the book with its dividends is worth
about half a basis point a day against a SPY benchmark that also collects its
own.

## The 6/7 that is not a result

`--full-history` (1962-2026, 16,337 bars) returns **CANDIDATE 6/7**, the first
cell in the 152-cell registry to reach six gates. It is not a finding.
Before the 1990s the pool is effectively **XOM + JNJ only**, so the
"cross-sectional" top-3 ranking has two candidates, the OOS sample is 4.4×
larger, and DSR rises to 0.9802 largely because `sr0 ∝ 1/√n`. That is a
different strategy on a different sample, measured against 19 siblings scored on
15 years. It is recorded as a diagnostic with `comparable_with_stk01_to_stk20:
false` and it does not decide anything.

## Verdict

**STK-19 = KILL.** 4/7 on the registered measurement, 5/7 on total return. Per
the queue's discipline, any failed gate is KILL: no post-hoc parameter rescue, no
forward test, no capital. The excess-vs-benchmark gate is genuinely negative on
price return, and DSR fails by a wide margin even before the honest trial count
is applied (0.0366 at N=24,935).

## Carried-forward finding

The screen's price-only construction is a **class-wide** defect, not a STK-19
curiosity. Every one of the 152 cells is measured without distributions. Any cell
that happens to hold dividend payers is understated by roughly its yield
differential. Fixing that is a screen-level change and is out of scope for a
single cell; it is recorded here so the next agent does not re-derive it.
