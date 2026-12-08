# FOREX cost - London/NY overlap measurement (20261208)

**Status: `MEASURED_REPRESENTATIVE`** - generated 2026-12-08T15:01:00.148887+00:00

- **Endpoint:** `https://api.tiingo.com/tiingo/fx/top` via [`tools/fx_cost_sampler.py`](../../tools/fx_cost_sampler.py)
- **Session check:** weekday Tuesday 15:xx UTC inside 13:00-16:00 UTC -> `LONDON_NY_OVERLAP` (in-window: True)
- **Sampling:** 30 polls, 20.0s apart, target n>=30 plausible quotes per pair
- **Commission:** `COMMISSION_UNKNOWN` - Tiingo top-of-book exposes bid/ask only; a retail commission cannot be determined from this feed and is NOT assumed zero. Round-trip cost here is SPREAD ONLY.
- **Strategy verdict:** `UNCHANGED_UNKNOWN` - session measured but the strategy re-run did not complete -> no new information
- **Verdict moves by this tool:** none by default - a blocked run changes no verdict; a measured run may write NOT_INVESTABLE or HUMAN_REVIEW_REQUIRED, never INVESTABLE, and never edits the programme tally

## Rules (verbatim, so the judgement is auditable)

- **session_window:** in-window iff weekday(Mon-Fri) AND 13:00 <= UTC hour < 16:00. GitHub cron is UTC; the window is fixed in UTC year-round.
- **min_samples:** a pair needs n >= 30 plausible quotes to be judged
- **no_quote:** n_plausible == 0
- **insufficient_n:** 0 < n_plausible < 30
- **frozen:** distinct spread values < max(3, 10% of n) OR longest run of identical bid/ask >= 10 OR median vendor quote age > 300s. A pair that returns one price for dozens of polls is frozen, not tight - it is never reported as a 0-sd bargain.
- **wide:** median full spread > 8.0 bp OR IQR/median > 0.5 (unstable book)
- **verdict_order:** NO_QUOTE -> INSUFFICIENT_N -> FROZEN -> WIDE -> REPRESENTATIVE (first match wins)
- **decision_cost:** median of the per-pair medians over the REPRESENTATIVE pairs of the probe universe (the traded universe is 55 crosses, so the all-pairs median is the honest basis); the USD-major median-of-medians is reported alongside
- **strategy_verdict:** NOT_INVESTABLE iff measured decision cost > break-even (derived from the re-run, not hardcoded); otherwise HUMAN_REVIEW_REQUIRED. The allowlist is ['NOT_INVESTABLE', 'HUMAN_REVIEW_REQUIRED', 'BLOCKED_NO_REPRESENTATIVE_SESSION', 'UNCHANGED_UNKNOWN'] - INVESTABLE is unreachable by construction.

## Per-pair (full spread = round trip, bp of mid)

| pair | n | min | p25 | median | p75 | max | mean | sd | distinct spreads | distinct mids | max identical run | median quote age s | verdict | rule |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| eurusd | 30 | 0.092 | 0.092 | 0.184 | 0.184 | 0.277 | 0.154 | 0.061 | 27 | 27 | 2 | 0.7 | **WIDE** | IQR/median=0.500 > 0.5 (unstable) |
| gbpusd | 30 | 0.077 | 0.077 | 0.154 | 0.231 | 0.231 | 0.151 | 0.062 | 26 | 23 | 1 | 0.8 | **WIDE** | IQR/median=1.000 > 0.5 (unstable) |
| usdjpy | 30 | 0.062 | 0.062 | 0.093 | 0.124 | 0.187 | 0.102 | 0.045 | 25 | 24 | 2 | 0.7 | **WIDE** | IQR/median=0.667 > 0.5 (unstable) |
| audusd | 30 | 0.152 | 0.152 | 0.304 | 0.419 | 0.457 | 0.299 | 0.116 | 26 | 24 | 2 | 0.8 | **WIDE** | IQR/median=0.875 > 0.5 (unstable) |
| usdcad | 30 | 0.070 | 0.210 | 0.210 | 0.280 | 0.350 | 0.231 | 0.078 | 26 | 24 | 2 | 0.5 | **REPRESENTATIVE** | n=30>= 30, distinct=26, max_run=2, median=0.210bp<=8.0bp, IQR/median=0.334<=0.5 |
| usdchf | 30 | 0.350 | 0.584 | 0.701 | 0.789 | 0.935 | 0.666 | 0.154 | 24 | 21 | 2 | 0.7 | **REPRESENTATIVE** | n=30>= 30, distinct=24, max_run=2, median=0.701bp<=8.0bp, IQR/median=0.292<=0.5 |
| eurgbp | 30 | 0.120 | 0.239 | 0.359 | 0.449 | 0.599 | 0.343 | 0.121 | 28 | 26 | 1 | 0.6 | **WIDE** | IQR/median=0.583 > 0.5 (unstable) |
| eurjpy | 30 | 0.172 | 0.244 | 0.315 | 0.401 | 0.516 | 0.325 | 0.092 | 28 | 26 | 1 | 0.4 | **WIDE** | IQR/median=0.500 > 0.5 (unstable) |

## Aggregate

- verdict counts: `{'WIDE': 6, 'REPRESENTATIVE': 2}`
- representative pairs: 2 / 8 (usdcad, usdchf)
- **decision cost:** 0.455546 bp - median of per-pair medians over REPRESENTATIVE probe pairs (n=2) - the all-pairs basis, matching the 55-cross traded universe
- USD-major median-of-medians: 0.4555464214502063 bp
- all representative pairs: median 0.4555464214502063 bp, mean 0.4555464214502063 bp, range [0.21016645185287813, 0.7009263910475345] bp
- all pairs median-of-medians: 0.2573203504717829 bp

## Chained FX mean-reversion re-run

- not run: `CHAIN_FAILED` (ModuleNotFoundError("No module named 'tools.fx_meanrev_research'"))

## Strategy decision

- **verdict written: `UNCHANGED_UNKNOWN`**
- rule: session measured but the strategy re-run did not complete -> no new information
- guard: allowlist ['NOT_INVESTABLE', 'HUMAN_REVIEW_REQUIRED', 'BLOCKED_NO_REPRESENTATIVE_SESSION', 'UNCHANGED_UNKNOWN'] enforced in `tools/fx_cost_sampler.py::guard_verdict (called before every write)`; INVESTABLE reachable: **False** - a machine that can promote a strategy to investable is a machine that can launder a bug into a position

## Programme state

- 0 INVESTABLE / 8 NOT_INVESTABLE / 6 UNKNOWN
- FX mean-reversion remains UNKNOWN until a representative weekday cost exists AND the window-clustered CI excludes zero
- none by default - a blocked run changes no verdict; a measured run may write NOT_INVESTABLE or HUMAN_REVIEW_REQUIRED, never INVESTABLE, and never edits the programme tally

## Provenance

- raw samples: `reports/cost_measurement_forex/fx_overlap_samples_20261208T1501Z.json`
- does not overwrite: reports/cost_measurement_forex/FOREX_COST_20261122.json, reports/cost_measurement_forex/FOREX_COST_20261122.md, reports/cost_measurement_forex/fx_top_of_book_samples.json, reports/cost_measurement_forex/fx_top_of_book_samples_window2.json
- kept previous artifact: no
