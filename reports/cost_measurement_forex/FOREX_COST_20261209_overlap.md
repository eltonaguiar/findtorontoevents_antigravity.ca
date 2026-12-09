# FOREX cost - London/NY overlap measurement (20261209)

**Status: `MEASURED_REPRESENTATIVE`** - generated 2026-12-09T14:01:20.339424+00:00

- **Endpoint:** `https://api.tiingo.com/tiingo/fx/top` via [`tools/fx_cost_sampler.py`](../../tools/fx_cost_sampler.py)
- **Session check:** weekday Wednesday 14:xx UTC inside 13:00-16:00 UTC -> `LONDON_NY_OVERLAP` (in-window: True)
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
| eurusd | 30 | 0.092 | 0.184 | 0.184 | 0.184 | 0.276 | 0.175 | 0.056 | 26 | 26 | 2 | 1.0 | **REPRESENTATIVE** | n=30>= 30, distinct=26, max_run=2, median=0.184bp<=8.0bp, IQR/median=0.001<=0.5 |
| gbpusd | 30 | 0.077 | 0.096 | 0.153 | 0.211 | 0.230 | 0.153 | 0.057 | 26 | 25 | 1 | 0.8 | **WIDE** | IQR/median=0.750 > 0.5 (unstable) |
| usdjpy | 30 | 0.062 | 0.078 | 0.124 | 0.124 | 0.186 | 0.122 | 0.045 | 23 | 22 | 4 | 0.8 | **REPRESENTATIVE** | n=30>= 30, distinct=23, max_run=4, median=0.124bp<=8.0bp, IQR/median=0.375<=0.5 |
| audusd | 30 | 0.152 | 0.303 | 0.303 | 0.455 | 0.455 | 0.334 | 0.115 | 26 | 24 | 1 | 0.6 | **WIDE** | IQR/median=0.500 > 0.5 (unstable) |
| usdcad | 30 | 0.070 | 0.140 | 0.211 | 0.281 | 0.351 | 0.197 | 0.081 | 28 | 26 | 1 | 0.8 | **WIDE** | IQR/median=0.667 > 0.5 (unstable) |
| usdchf | 30 | 0.234 | 0.351 | 0.585 | 0.702 | 0.819 | 0.542 | 0.203 | 29 | 28 | 1 | 0.5 | **WIDE** | IQR/median=0.600 > 0.5 (unstable) |
| eurgbp | 30 | 0.120 | 0.240 | 0.360 | 0.360 | 0.480 | 0.296 | 0.098 | 27 | 25 | 2 | 0.7 | **REPRESENTATIVE** | n=30>= 30, distinct=27, max_run=2, median=0.360bp<=8.0bp, IQR/median=0.333<=0.5 |
| eurjpy | 30 | 0.171 | 0.342 | 0.399 | 0.513 | 0.627 | 0.414 | 0.123 | 29 | 26 | 1 | 0.6 | **REPRESENTATIVE** | n=30>= 30, distinct=29, max_run=1, median=0.399bp<=8.0bp, IQR/median=0.429<=0.5 |

## Aggregate

- verdict counts: `{'REPRESENTATIVE': 4, 'WIDE': 4}`
- representative pairs: 4 / 8 (eurusd, usdjpy, eurgbp, eurjpy)
- **decision cost:** 0.271762 bp - median of per-pair medians over REPRESENTATIVE probe pairs (n=4) - the all-pairs basis, matching the 55-cross traded universe
- USD-major median-of-medians: 0.15389803727517654 bp
- all representative pairs: median 0.2717624726995748 bp, mean 0.26660429913096323 bp, range [0.12401139667774325, 0.39888085444696] bp
- all pairs median-of-medians: 0.25701742298224345 bp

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

- raw samples: `reports/cost_measurement_forex/fx_overlap_samples_20261209T1401Z.json`
- does not overwrite: reports/cost_measurement_forex/FOREX_COST_20261122.json, reports/cost_measurement_forex/FOREX_COST_20261122.md, reports/cost_measurement_forex/fx_top_of_book_samples.json, reports/cost_measurement_forex/fx_top_of_book_samples_window2.json
- kept previous artifact: no
