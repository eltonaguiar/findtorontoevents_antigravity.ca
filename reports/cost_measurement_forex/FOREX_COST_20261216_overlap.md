# FOREX cost - London/NY overlap measurement (20261216)

**Status: `MEASURED_REPRESENTATIVE`** - generated 2026-12-16T13:49:52.572416+00:00

- **Endpoint:** `https://api.tiingo.com/tiingo/fx/top` via [`tools/fx_cost_sampler.py`](../../tools/fx_cost_sampler.py)
- **Session check:** weekday Wednesday 13:xx UTC inside 13:00-16:00 UTC -> `LONDON_NY_OVERLAP` (in-window: True)
- **Sampling:** 32 polls, 20.0s apart, target n>=30 plausible quotes per pair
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
| eurusd | 30 | 0.093 | 0.187 | 0.187 | 0.280 | 0.373 | 0.199 | 0.080 | 28 | 28 | 1 | 0.7 | **WIDE** | IQR/median=0.500 > 0.5 (unstable) |
| gbpusd | 30 | 0.078 | 0.157 | 0.157 | 0.235 | 0.470 | 0.206 | 0.104 | 30 | 26 | 1 | 0.7 | **WIDE** | IQR/median=0.500 > 0.5 (unstable) |
| usdjpy | 30 | 0.062 | 0.062 | 0.123 | 0.185 | 0.247 | 0.130 | 0.059 | 23 | 21 | 2 | 0.6 | **WIDE** | IQR/median=1.000 > 0.5 (unstable) |
| audusd | 30 | 0.156 | 0.312 | 0.468 | 0.469 | 0.781 | 0.416 | 0.132 | 25 | 23 | 2 | 0.6 | **REPRESENTATIVE** | n=30>= 30, distinct=25, max_run=2, median=0.468bp<=8.0bp, IQR/median=0.333<=0.5 |
| usdcad | 30 | 0.069 | 0.208 | 0.277 | 0.329 | 0.346 | 0.252 | 0.084 | 28 | 26 | 1 | 0.7 | **REPRESENTATIVE** | n=30>= 30, distinct=28, max_run=1, median=0.277bp<=8.0bp, IQR/median=0.437<=0.5 |
| usdchf | 30 | 0.344 | 0.459 | 0.574 | 0.688 | 0.803 | 0.570 | 0.130 | 25 | 24 | 2 | 0.7 | **REPRESENTATIVE** | n=30>= 30, distinct=25, max_run=2, median=0.574bp<=8.0bp, IQR/median=0.400<=0.5 |
| eurgbp | 30 | 0.238 | 0.358 | 0.358 | 0.477 | 0.596 | 0.386 | 0.102 | 21 | 19 | 1 | 0.6 | **REPRESENTATIVE** | n=30>= 30, distinct=21, max_run=1, median=0.358bp<=8.0bp, IQR/median=0.333<=0.5 |
| eurjpy | 30 | 0.058 | 0.230 | 0.346 | 0.346 | 0.576 | 0.319 | 0.131 | 27 | 23 | 1 | 0.5 | **REPRESENTATIVE** | n=30>= 30, distinct=27, max_run=1, median=0.346bp<=8.0bp, IQR/median=0.333<=0.5 |

## Aggregate

- verdict counts: `{'WIDE': 3, 'REPRESENTATIVE': 5}`
- representative pairs: 5 / 8 (audusd, usdcad, usdchf, eurgbp, eurjpy)
- **decision cost:** 0.357699 bp - median of per-pair medians over REPRESENTATIVE probe pairs (n=5) - the all-pairs basis, matching the 55-cross traded universe
- USD-major median-of-medians: 0.46844624200384466 bp
- all representative pairs: median 0.3576985674677855 bp, mean 0.4044859507313583 bp, range [0.2769153022624694, 0.5737037164714947] bp
- all pairs median-of-medians: 0.3112906138568334 bp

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

- raw samples: `reports/cost_measurement_forex/fx_overlap_samples_20261216T1349Z.json`
- does not overwrite: reports/cost_measurement_forex/FOREX_COST_20261122.json, reports/cost_measurement_forex/FOREX_COST_20261122.md, reports/cost_measurement_forex/fx_top_of_book_samples.json, reports/cost_measurement_forex/fx_top_of_book_samples_window2.json
- kept previous artifact: no
