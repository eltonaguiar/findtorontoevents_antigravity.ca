# FOREX cost - London/NY overlap measurement (20261214)

**Status: `MEASURED_REPRESENTATIVE`** - generated 2026-12-14T15:06:16.209005+00:00

- **Endpoint:** `https://api.tiingo.com/tiingo/fx/top` via [`tools/fx_cost_sampler.py`](../../tools/fx_cost_sampler.py)
- **Session check:** weekday Monday 15:xx UTC inside 13:00-16:00 UTC -> `LONDON_NY_OVERLAP` (in-window: True)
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
| eurusd | 30 | 0.093 | 0.093 | 0.186 | 0.186 | 0.279 | 0.180 | 0.069 | 26 | 25 | 2 | 0.8 | **WIDE** | IQR/median=0.500 > 0.5 (unstable) |
| gbpusd | 30 | 0.078 | 0.097 | 0.155 | 0.214 | 0.311 | 0.161 | 0.067 | 28 | 27 | 1 | 0.7 | **WIDE** | IQR/median=0.750 > 0.5 (unstable) |
| usdjpy | 30 | 0.062 | 0.124 | 0.124 | 0.185 | 0.309 | 0.138 | 0.060 | 25 | 22 | 2 | 0.5 | **REPRESENTATIVE** | n=30>= 30, distinct=25, max_run=2, median=0.124bp<=8.0bp, IQR/median=0.500<=0.5 |
| audusd | 30 | 0.155 | 0.309 | 0.309 | 0.309 | 0.618 | 0.335 | 0.100 | 22 | 22 | 2 | 0.6 | **REPRESENTATIVE** | n=30>= 30, distinct=22, max_run=2, median=0.309bp<=8.0bp, IQR/median=0.000<=0.5 |
| usdcad | 30 | 0.069 | 0.139 | 0.208 | 0.277 | 0.346 | 0.212 | 0.081 | 30 | 29 | 1 | 0.3 | **WIDE** | IQR/median=0.666 > 0.5 (unstable) |
| usdchf | 30 | 0.231 | 0.491 | 0.693 | 0.808 | 0.924 | 0.639 | 0.191 | 27 | 26 | 2 | 0.5 | **REPRESENTATIVE** | n=30>= 30, distinct=27, max_run=2, median=0.693bp<=8.0bp, IQR/median=0.458<=0.5 |
| eurgbp | 30 | 0.120 | 0.239 | 0.359 | 0.359 | 0.479 | 0.299 | 0.093 | 22 | 21 | 2 | 0.6 | **REPRESENTATIVE** | n=30>= 30, distinct=22, max_run=2, median=0.359bp<=8.0bp, IQR/median=0.333<=0.5 |
| eurjpy | 30 | 0.057 | 0.287 | 0.345 | 0.460 | 0.517 | 0.356 | 0.110 | 29 | 29 | 1 | 0.5 | **WIDE** | IQR/median=0.500 > 0.5 (unstable) |

## Aggregate

- verdict counts: `{'WIDE': 4, 'REPRESENTATIVE': 4}`
- representative pairs: 4 / 8 (usdjpy, audusd, usdchf, eurgbp)
- **decision cost:** 0.334198 bp - median of per-pair medians over REPRESENTATIVE probe pairs (n=4) - the all-pairs basis, matching the 55-cross traded universe
- USD-major median-of-medians: 0.3093556894566363 bp
- all representative pairs: median 0.3341981667435703 bp, mean 0.3711279605147583 bp, range [0.12360672049916399, 0.6925087880727288] bp
- all pairs median-of-medians: 0.25861210689855857 bp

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

- raw samples: `reports/cost_measurement_forex/fx_overlap_samples_20261214T1506Z.json`
- does not overwrite: reports/cost_measurement_forex/FOREX_COST_20261122.json, reports/cost_measurement_forex/FOREX_COST_20261122.md, reports/cost_measurement_forex/fx_top_of_book_samples.json, reports/cost_measurement_forex/fx_top_of_book_samples_window2.json
- kept previous artifact: no
