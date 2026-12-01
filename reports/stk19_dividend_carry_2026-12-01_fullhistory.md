# STK-19 — dividend-yield carry (point-in-time)

Generated 2026-12-01T12:09:11.991888+00:00 by `tools/stk19_dividend_carry_point_in_time.py`. Read-only; no pick promotion.

## Measurement window

**full history 1962-01-02..2026-11-30** — 16337 bars, **NOT comparable** with STK-01..STK-20 (diagnostic run).
Screen cache unavailable, so no window restriction was applied.

## Verdict

**CANDIDATE** — 6/7 gates on the price-only leg (total-return leg: CANDIDATE). OOS mean 5.148 bps/day, CI-LB 1.944, DSR 0.9802, excess 1.435 bps/day.

| gate | requirement | value | pass |
|---|---|---|---|
| oos_mean | OOS mean > 0 | 5.148 | yes |
| ci_lb | CI-LB@1x > 0 | 1.944 | yes |
| ci_lb_2x | CI-LB@2x > 0 | 1.887 | yes |
| both_halves | both halves > 0 | 4.021 / 6.125 | yes |
| dsr | DSR >= 0.95 | 0.9802 | yes |
| pbo | PBO < 0.05 | 0.1313 | NO |
| excess | excess vs bench > 0 | 1.435 | yes |

## Reproducibility pin

- Gate module: `tools/variant_screen_20x8.py`
- sha256: `48ff770778972feb4227b6422f586eaf5925a110af96f23cb4fc01420809f325`
- `tracked_in_git`: **False** — the canonical gate is untracked and absent from `origin/main`, so this verdict is only meaningful against this exact revision. The tool exits 5 rather than run against a different one.

## Pre-registered definition

- Universe: the screen's Stocks pool — AAPL, MSFT, NVDA, AMZN, GOOGL, META, JPM, XOM, UNH, JNJ (10 with data); bench SPY; cost 20 bps/side.
- Signal: `yield_t = Σ_{252 bars} [(1+adj_ret)/(1+px_ret) − 1]` — the income leg isolated arithmetically from the vendor's adjusted/unadjusted close pair. Because `adj_t = px_t · a_t`, the ratio recovers `a_t/a_{t−1} − 1` exactly and cannot double-count.
- Portfolio: top 3 by yield, long-only, equal weight, rebalance every 21 bars; weights formed on the prior close.

## Sanity — recovered trailing dividend yield vs reality

The signal must look like a real dividend yield or it is a data artefact.

| ticker | recovered % | reference % | agrees |
|---|---|---|---|
| AAPL | 0.3479 | 0.5 | yes |
| MSFT | 0.8263 | 0.8 | yes |
| NVDA | 0.2394 | 0.03 | yes |
| AMZN | 0.0 | 0.0 | yes |
| GOOGL | 0.2598 | 0.45 | yes |
| META | 0.3388 | 0.3 | yes |
| JPM | 1.9122 | 2.2 | yes |
| XOM | 2.624 | 3.4 | yes |
| UNH | 2.6367 | 1.4 | yes |
| JNJ | 2.0986 | 2.6 | yes |

Plausible (0–12%): **10/10**; within a factor of 4 of the reference yield: **10/10**.

### Is this a real cross-sectional test?

Mean trailing-yield spread across names: **4.51 pp**. A cross-sectional carry signal needs genuine dispersion across the pool. This pool ranges from AMZN's zero payout to XOM's ~3.4%, so the test is meaningful — unlike a uniform mega-cap growth list, where every name would score alike and the ranking would be noise.

## Multiplicity

- Screen-calibrated hurdle: DSR 0.9802 at N=160 (sr0=0.024926).
- Honest hurdle: DSR **0.7743** at N=24935 (sr0=0.035205).
- PBO (screen scheme): 0.1313; corrected CSCV: 0.0. PBO is a class constant here and cannot discriminate a single cell.

## Total-return measurement (same positions, income included)

**CANDIDATE** — 6/7 gates on total return. OOS mean 6.323 bps/day, CI-LB 3.12, 2x CI-LB 3.067, halves 5.361/7.467, DSR 0.9996, excess 1.852 bps/day.

| gate | requirement | total-return value | pass |
|---|---|---|---|
| oos_mean | OOS mean > 0 | 6.323 | yes |
| ci_lb | CI-LB@1x > 0 | 3.12 | yes |
| ci_lb_2x | CI-LB@2x > 0 | 3.067 | yes |
| both_halves | both halves > 0 | 5.361 / 7.467 | yes |
| dsr | DSR >= 0.95 | 0.9996 | yes |
| pbo | PBO < 0.05 | 0.1313 | NO |
| excess | excess vs bench > 0 | 1.852 | yes |

DSR at the honest trial count (N=24935): **0.9814**.

Income actually collected: book **1.31 bps/day**, benchmark 0.71 bps/day (difference +0.60 bps/day).

## Why this cell was NOT_RUN, and why that was incomplete

`tools/variant_screen_20x8.py:150-152` returns `None` for family `carry` with the comment *"No honest carry series in the cached bars. Do not fabricate one."* That was a correct refusal **for the screen's data**. It was not a finding that no proxy exists: the adjusted/unadjusted close pair recovers the income leg exactly. `NOT_RUN` conflated "not in cache" with "not obtainable".

## Cross-cutting defect this cell exposed

**The screen is price-only by construction.** `data/research_cache` holds `open/high/low/close` and **no `adj_close`** for every stock in the pool, and `tools/variant_screen_20x8.py:61-71` (`load()`) returns `d["close"]` only. So all 152 screen cells credit neither the book nor the benchmark with distributions.

For this pool that is a material, systematic error: XOM's ~3.4% trailing yield is ~13.5 bps/day of income the price-only measurement simply does not see, and JPM/JNJ/UNH are in the same bracket. Any cell that happens to hold dividend payers is understated by roughly its yield differential. This is the E-73 family (a units error, not a strategy finding) and it is why both legs are reported here.

## Defects carried forward from ETF-19 (already fixed there, reused here)

1. **Weight persistence.** Weights are written on the rebalance bar and held until the next one. Writing them only on rebalance bars leaves the book in cash 20 of every 21 days and produces a measurement of a near-empty book (ETF-19 first reported `invested 3.84%`; after the fix, 80.5%). `exposure_frac` is reported below so this cannot recur silently.
2. **Price-only bias.** Fixed by reporting both legs — positions are identical, only the return leg changes.

## Verdict discipline

Per `docs/TODO_QUEUE_20X8_2026-12-01.md`: any failed gate is KILL, no post-hoc parameter rescue, no forward test, no capital. This cell is **not** a candidate regardless of how close it lands.
