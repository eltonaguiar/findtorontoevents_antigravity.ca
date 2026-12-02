# Hourly paper lab — performance scorecard

Snapshot `2026-12-02T20:46:18.326620+00:00`  ·  paper only, no orders, no capital. **money_ready: false**

- Cycles emitted: **6** (2026-12-02T1701Z → 2026-12-02T2040Z)
- Picks: **66** total · **64** open · **2** closed
- Closed book: n=2 WR **100.0%** mean net **+0.559%** t=+6.62 PF=--
- Cumulative P&L on $10,000/pick: **$+111.83** (+1.12% of one unit) · max drawdown **$+0.00**
- Exit mix: TP 2

## Family × class (the only buckets that may be judged)

| book | family | class | n | WR | mean net % | PF | t | verdict |
|---|---|---|---:|---:|---:|---:|---:|---|
| g1 | pattern | CRYPTO | 2 | 100.0 | +0.559 | -- | +6.62 | **INSUFFICIENT** |

## Gate before data — what each bucket must show to be CANDIDATE

| bucket | TP % | SL % | cost % | break-even WR | mean net % > | mean net % for t≥2 |
|---|---:|---:|---:|---:|---:|---:|
| g1|analyst|EQUITY | 2.72 | 5.43 | 0.10 | **67.9%** | 0.00 | +1.389 |
| g1|fundamental|EQUITY | 6.73 | 13.45 | 0.10 | **67.2%** | 0.00 | +3.460 |
| g1|pattern|CRYPTO | 0.77 | 1.55 | 0.20 | **75.3%** | 0.00 | +0.365 |
| g1|pattern|EQUITY | 2.65 | 5.30 | 0.10 | **67.9%** | 0.00 | +1.356 |
| g1|pattern|FOREX | 0.55 | 1.10 | 0.04 | **69.1%** | 0.00 | +0.279 |
| g1|technical|EQUITY | 6.52 | 13.04 | 0.10 | **67.2%** | 0.00 | +3.353 |
| g1|technical|FOREX | 0.76 | 1.51 | 0.04 | **68.4%** | 0.00 | +0.385 |
| g2|analyst|EQUITY | 4.60 | 2.30 | 0.10 | **34.8%** | 0.00 | +1.200 |
| g2|fundamental|EQUITY | 18.58 | 9.29 | 0.10 | **33.7%** | 0.00 | +4.811 |
| g2|pattern|CRYPTO | 1.46 | 0.73 | 0.20 | **42.5%** | 0.00 | +0.395 |
| g2|pattern|EQUITY | 5.28 | 2.64 | 0.10 | **34.6%** | 0.00 | +1.376 |
| g2|pattern|FOREX | 1.09 | 0.54 | 0.04 | **35.8%** | 0.00 | +0.285 |
| g2|technical|EQUITY | 8.88 | 4.44 | 0.10 | **34.1%** | 0.00 | +2.304 |
| g2|technical|FOREX | 1.51 | 0.76 | 0.04 | **35.1%** | 0.00 | +0.395 |

A bucket is CANDIDATE only when it clears *both* columns at 30+ closes: mean net above 0 **and** t ≥ 2. The break-even WR already includes the round-trip cost, so a hit rate below it cannot be a candidate however many picks accumulate.

## Time to verdict

| bucket | closed | pending | closes next 24 h | closes/h | hours to 30 closes |
|---|---:|---:|---:|---:|---:|
| g1|analyst|EQUITY | 0 | 7 | 0 | 1.75 | n/a |
| g1|fundamental|EQUITY | 0 | 7 | 0 | 1.75 | n/a |
| g1|pattern|CRYPTO | 2 | 4 | 0 | 1.50 | n/a |
| g1|pattern|EQUITY | 0 | 8 | 0 | 2.00 | n/a |
| g1|pattern|FOREX | 0 | 8 | 0 | 2.00 | n/a |
| g1|technical|EQUITY | 0 | 7 | 0 | 1.75 | n/a |
| g1|technical|FOREX | 0 | 8 | 0 | 2.00 | n/a |
| g2|analyst|EQUITY | 0 | 1 | 1 | 0.50 | 62.8 |
| g2|fundamental|EQUITY | 0 | 1 | 1 | 0.50 | 62.8 |
| g2|pattern|CRYPTO | 0 | 2 | 2 | 1.00 | 32.8 |
| g2|pattern|EQUITY | 0 | 2 | 2 | 1.00 | 32.8 |
| g2|pattern|FOREX | 0 | 4 | 4 | 2.00 | 18.9 |
| g2|technical|EQUITY | 0 | 1 | 1 | 0.50 | 62.8 |
| g2|technical|FOREX | 0 | 4 | 4 | 2.00 | 18.9 |

Closes/h is picks per cron cycle (the cron is hourly), or the guaranteed hold-limit schedule if that is higher — whichever the bucket has actually shown. Every pick is guaranteed out at its own hold limit, so TP/SL can only shorten the wait; a bucket whose pending picks cannot reach 30 has its tail filled at the emission rate, never assumed to be infinite.

The projected gate is when the 30th close is expected, not a promise: a bucket that stops emitting stops its own clock. Verdicts are re-evaluated on every hourly tick, and each further 30 closes is a fresh verdict — the last three verdicts per bucket are what matter, not the first one.

`n/a` means the bucket's pending picks alone cannot reach 30 and its book is no longer emitting, so no honest date exists. That is a stopped experiment, not a slow one.

## Verdict timeline

| bucket | closes | hours to 30 | projected gate | current verdict |
|---|---:|---:|---|---|
| g1|analyst|EQUITY | 0 | n/a | n/a | INSUFFICIENT |
| g1|fundamental|EQUITY | 0 | n/a | n/a | INSUFFICIENT |
| g1|pattern|CRYPTO | 2 | n/a | n/a | INSUFFICIENT |
| g1|pattern|EQUITY | 0 | n/a | n/a | INSUFFICIENT |
| g1|pattern|FOREX | 0 | n/a | n/a | INSUFFICIENT |
| g1|technical|EQUITY | 0 | n/a | n/a | INSUFFICIENT |
| g1|technical|FOREX | 0 | n/a | n/a | INSUFFICIENT |
| g2|analyst|EQUITY | 0 | 62.8 | 2026-12-05T11:36Z | INSUFFICIENT |
| g2|fundamental|EQUITY | 0 | 62.8 | 2026-12-05T11:36Z | INSUFFICIENT |
| g2|pattern|CRYPTO | 0 | 32.8 | 2026-12-04T05:36Z | INSUFFICIENT |
| g2|pattern|EQUITY | 0 | 32.8 | 2026-12-04T05:36Z | INSUFFICIENT |
| g2|pattern|FOREX | 0 | 18.9 | 2026-12-03T15:40Z | INSUFFICIENT |
| g2|technical|EQUITY | 0 | 62.8 | 2026-12-05T11:36Z | INSUFFICIENT |
| g2|technical|FOREX | 0 | 18.9 | 2026-12-03T15:40Z | INSUFFICIENT |

## Hold clock — did each book exit on its own hold?

| book | booked hold | closes | mean h held | max h held | overruns | exits |
|---|---:|---:|---:|---:|---:|---|
| g1 | 30.0 h | 2 | 1.89 | 2.18 | 0 | TP 2 |

An **overrun** is a close that came later than that row's own `max_hold_h` (with one bar of slack). TP/SL exits are expected to be *shorter* than the hold, which is why the hold is a ceiling and not a target.

A hold that expires while an EQUITY market is closed cannot be filled until the next bar, so equity rows booked in the last hours of the session legitimately overrun — the clock is hourly, the tape is not. Crypto and FX run through the hole; only equity shows that artefact.

## Books under test

| book | geometry | hold | break-even WR | n | mean net % | verdict |
|---|---|---:|---:|---:|---:|---|
| g1 | TP 1×ATR / SL 2×ATR | 30 h | 66.7% | 2 | +0.559 | INSUFFICIENT |
| g2 (active) | TP 2×ATR / SL 1×ATR | 6 h | 33.3% | 0 | -- | INSUFFICIENT |

## Pooled by family and by class

| slice | n | WR | mean net % | PF | verdict |
|---|---:|---:|---:|---:|---|
| family:pattern | 2 | 100.0 | +0.559 | -- | INSUFFICIENT |
| class:CRYPTO | 2 | 100.0 | +0.559 | -- | INSUFFICIENT |

## Open book

- Open picks: **64** CRYPTO 6, EQUITY 34, FOREX 24
- Oldest open pick: **3.75 h** (each book exits on its own hold limit, so time exits start at first cohort + that book's hold)

## How to read this

- **INSUFFICIENT** below 30 closes is not a soft verdict: it is the refusal to call a coin-flip edge. Picks are correlated (same symbols, same hours), so the effective sample is smaller than n.
- **RETIRE** at 30+ closes with mean net ≤ 0 is pre-committed: kill the family, log the kill in `reports/hypothesis_registry.json`, stop paying its costs.
- **CANDIDATE** needs mean > 0 *and* t ≥ 2; even then it is a paper claim, not a promotion, and never capital.
- **g1** breaks even at a **66.7%** win rate before costs (TP 1×ATR / SL 2×ATR): a 55% hit rate cannot clear it, so that book tests its own break-even rather than the signal.
- **g2** breaks even at a **33.3%** win rate before costs (TP 2×ATR / SL 1×ATR): a 55% hit rate clears it, so that book can show the signal.

Provenance: `reports/hourly_edge_lab/{picks,resolved}.jsonl` → `performance.json` (this snapshot) → `performance_history.jsonl` (every snapshot).