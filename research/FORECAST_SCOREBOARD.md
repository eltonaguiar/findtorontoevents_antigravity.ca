# Live forecast scoreboard

_Generated 2026-11-30T18:35:36Z by `tools/research/score_forecasts.py --publish`._

Ledger `research/live_forecasts_2026-11-30.jsonl`: 11 rows, **4 resolved**, 7 pending.

## Brier vs base rate

| metric | value |
|---|---|
| resolved rows | 4 |
| hit rate | 0.750 |
| base rate (share of up-bars) | 0.250 |
| **Brier (model)** | **0.2424** |
| **Brier (base rate)** | **0.1875** |
| Δ Brier (model − base) | +0.0549 |
| mean abs. confidence error | 0.491 |

**Verdict:** INSUFFICIENT (n=4 < 30) — point estimate says the model is WORSE than the base rate, which is not yet a result

## Resolved rows

| symbol | bar | h | logged | dir | p_up | realised | hit | brier |
|---|---|---|---|---|---|---|---|---|
| SPY | 1h | 4 | 2026-11-27 16:00 | UP | 0.547 | +80.1 bp | 1 | 0.205 |
| ETHUSDT | 1h | 4 | 2026-11-29 20:00 | UP | 0.540 | -21.0 bp | 0 | 0.291 |
| ETHUSDT | 1h | 1 | 2026-11-29 21:00 | DOWN | 0.482 | -20.0 bp | 1 | 0.232 |
| BTCUSDT | 1h | 1 | 2026-11-29 21:00 | DOWN | 0.491 | -17.8 bp | 1 | 0.241 |

## Pending

| symbol | bar | h | entry bar | reason |
|---|---|---|---|---|
| SPY | 1d | 1 | 2026-11-27 00:00 | only 0/1 bars after entry |
| QQQ | 1d | 1 | 2026-11-27 00:00 | only 0/1 bars after entry |
| AAPL | 1d | 1 | 2026-11-27 00:00 | only 0/1 bars after entry |
| MSFT | 1d | 1 | 2026-11-27 00:00 | only 0/1 bars after entry |
| NVDA | 1d | 1 | 2026-11-27 00:00 | only 0/1 bars after entry |
| AVGO | 1d | 5 | 2026-11-27 00:00 | only 0/5 bars after entry |
| PYPL | 1d | 3 | 2026-11-27 00:00 | only 0/3 bars after entry |

---
Scored only on closed bars; the forming daily/hourly bar is never used.
A verdict needs 30+ resolved rows. The ledger itself is fixed, so this page cannot grow past 11 observations — new forecasts need a new ledger.
