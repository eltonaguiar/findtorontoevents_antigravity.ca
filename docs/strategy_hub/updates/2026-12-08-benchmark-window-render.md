# Benchmark window render fix — 2026-12-08

> **Superseded:** Anchor values recorded before 2026-12-08 reflect the SPY-fallback era. `tools/ci_anchor_gate.py` is the only authority (`AUTHORITY_CHANGED` 2026-12-08).


The page printed `Annualised over its own window: +49.9%/yr vs SPY buy-and-hold
+8.7%/yr (BEATS_BENCHMARK)` and never printed the window. Every row's `benchmark`
block already carried `window` and `ann_method`, so 223 rows quoting 33 distinct
SPY values (and 8 distinct IWC values) all read as one class benchmark — and the
IWC 10.7-vs-11.9 argument was two rows over two windows, both correct.

Fixed in `tools/strategy_hub.py`:

* the headline sentence carries the row window and the compounding method;
* the status cell carries a `row-window <span>` chip beside the verdict;
* three new columns — `bench` (series), `bench %/yr` (row window), `bench window`;
* each class card states the CLASS benchmark once, over the class window, and says
  the per-row column is a different number for every row;
* `benchmark_window_gate()` fails `render()` when a benchmark block has no `window`
  or no `ann_method`.

Gates: `tools/check_benchmark_windows.py` (published hub + page),
`tests/test_benchmark_windows.py` (17 tests, includes the fail-closed render).

Worked example on the published page: PC-09 `IWC +10.7  2009-12-28 -> 2026-01-30`
and PC-11 `IWC +11.9  2009-04-06 -> 2026-11-24` — same series, two windows.
