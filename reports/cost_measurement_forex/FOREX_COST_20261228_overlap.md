# FOREX cost - London/NY overlap measurement (20261228)

**Status: `MEASURED_REPRESENTATIVE`** - generated 2026-12-28T14:01:50.354587+00:00

- **Endpoint:** `https://api.tiingo.com/tiingo/fx/top` via [`tools/fx_cost_sampler.py`](../../tools/fx_cost_sampler.py)
- **Session check:** weekday Monday 14:xx UTC inside 13:00-16:00 UTC -> `LONDON_NY_OVERLAP` (in-window: True)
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
| eurusd | 30 | 0.094 | 0.187 | 0.187 | 0.281 | 0.375 | 0.212 | 0.069 | 27 | 25 | 2 | 0.6 | **REPRESENTATIVE** | n=30>= 30, distinct=27, max_run=2, median=0.187bp<=8.0bp, IQR/median=0.500<=0.5 |
| gbpusd | 30 | 0.078 | 0.157 | 0.235 | 0.313 | 0.313 | 0.230 | 0.087 | 28 | 26 | 2 | 0.5 | **WIDE** | IQR/median=0.666 > 0.5 (unstable) |
| usdjpy | 30 | 0.061 | 0.123 | 0.123 | 0.184 | 0.246 | 0.139 | 0.062 | 28 | 25 | 2 | 1.0 | **WIDE** | IQR/median=0.500 > 0.5 (unstable) |
| audusd | 30 | 0.154 | 0.308 | 0.308 | 0.462 | 0.616 | 0.344 | 0.126 | 23 | 20 | 2 | 1.2 | **WIDE** | IQR/median=0.500 > 0.5 (unstable) |
| usdcad | 30 | 0.070 | 0.209 | 0.279 | 0.348 | 0.348 | 0.279 | 0.071 | 27 | 27 | 2 | 0.6 | **REPRESENTATIVE** | n=30>= 30, distinct=27, max_run=2, median=0.279bp<=8.0bp, IQR/median=0.499<=0.5 |
| usdchf | 30 | 0.116 | 0.578 | 0.694 | 0.810 | 1.041 | 0.675 | 0.195 | 29 | 25 | 1 | 0.6 | **REPRESENTATIVE** | n=30>= 30, distinct=29, max_run=1, median=0.694bp<=8.0bp, IQR/median=0.334<=0.5 |
| eurgbp | 30 | 0.120 | 0.359 | 0.479 | 0.479 | 0.718 | 0.439 | 0.142 | 25 | 22 | 2 | 0.5 | **REPRESENTATIVE** | n=30>= 30, distinct=25, max_run=2, median=0.479bp<=8.0bp, IQR/median=0.250<=0.5 |
| eurjpy | 30 | 0.288 | 0.403 | 0.461 | 0.461 | 0.576 | 0.434 | 0.071 | 29 | 27 | 1 | 0.6 | **REPRESENTATIVE** | n=30>= 30, distinct=29, max_run=1, median=0.461bp<=8.0bp, IQR/median=0.125<=0.5 |

## Aggregate

- verdict counts: `{'REPRESENTATIVE': 5, 'WIDE': 3}`
- representative pairs: 5 / 8 (eurusd, usdcad, usdchf, eurgbp, eurjpy)
- **decision cost:** 0.460694 bp - median of per-pair medians over REPRESENTATIVE probe pairs (n=5) - the all-pairs basis, matching the 55-cross traded universe
- USD-major median-of-medians: 0.2787135981526813 bp
- all representative pairs: median 0.4606941509277272 bp, mean 0.41987705933200303 bp, range [0.18741332140593514, 0.6939464739673395] bp
- all pairs median-of-medians: 0.29323964807267056 bp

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

- raw samples: `reports/cost_measurement_forex/fx_overlap_samples_20261228T1401Z.json`
- does not overwrite: reports/cost_measurement_forex/FOREX_COST_20261122.json, reports/cost_measurement_forex/FOREX_COST_20261122.md, reports/cost_measurement_forex/fx_top_of_book_samples.json, reports/cost_measurement_forex/fx_top_of_book_samples_window2.json
- kept previous artifact: no
