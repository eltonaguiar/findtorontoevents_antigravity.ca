# FOREX cost - London/NY overlap measurement (20261222)

**Status: `MEASURED_REPRESENTATIVE`** - generated 2026-12-22T14:02:27.609870+00:00

- **Endpoint:** `https://api.tiingo.com/tiingo/fx/top` via [`tools/fx_cost_sampler.py`](../../tools/fx_cost_sampler.py)
- **Session check:** weekday Tuesday 14:xx UTC inside 13:00-16:00 UTC -> `LONDON_NY_OVERLAP` (in-window: True)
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
| eurusd | 30 | 0.093 | 0.094 | 0.187 | 0.187 | 0.280 | 0.159 | 0.056 | 27 | 26 | 1 | 0.4 | **WIDE** | IQR/median=0.500 > 0.5 (unstable) |
| gbpusd | 30 | 0.078 | 0.078 | 0.156 | 0.156 | 0.391 | 0.143 | 0.071 | 27 | 25 | 1 | 0.5 | **WIDE** | IQR/median=0.500 > 0.5 (unstable) |
| usdjpy | 30 | 0.062 | 0.077 | 0.124 | 0.186 | 0.247 | 0.134 | 0.059 | 27 | 24 | 2 | 0.5 | **WIDE** | IQR/median=0.875 > 0.5 (unstable) |
| audusd | 30 | 0.154 | 0.154 | 0.308 | 0.308 | 0.616 | 0.282 | 0.122 | 24 | 19 | 1 | 1.4 | **WIDE** | IQR/median=0.500 > 0.5 (unstable) |
| usdcad | 30 | 0.139 | 0.139 | 0.209 | 0.279 | 0.349 | 0.212 | 0.074 | 26 | 24 | 2 | 0.5 | **WIDE** | IQR/median=0.667 > 0.5 (unstable) |
| usdchf | 30 | 0.232 | 0.463 | 0.637 | 0.695 | 0.927 | 0.602 | 0.173 | 30 | 26 | 1 | 0.5 | **REPRESENTATIVE** | n=30>= 30, distinct=30, max_run=1, median=0.637bp<=8.0bp, IQR/median=0.364<=0.5 |
| eurgbp | 30 | 0.120 | 0.239 | 0.239 | 0.359 | 0.598 | 0.275 | 0.122 | 29 | 27 | 1 | 0.6 | **WIDE** | IQR/median=0.500 > 0.5 (unstable) |
| eurjpy | 30 | 0.173 | 0.304 | 0.347 | 0.405 | 0.463 | 0.355 | 0.076 | 28 | 26 | 1 | 0.5 | **REPRESENTATIVE** | n=30>= 30, distinct=28, max_run=1, median=0.347bp<=8.0bp, IQR/median=0.292<=0.5 |

## Aggregate

- verdict counts: `{'WIDE': 6, 'REPRESENTATIVE': 2}`
- representative pairs: 2 / 8 (usdchf, eurjpy)
- **decision cost:** 0.492002 bp - median of per-pair medians over REPRESENTATIVE probe pairs (n=2) - the all-pairs basis, matching the 55-cross traded universe
- USD-major median-of-medians: 0.6369926590573207 bp
- all representative pairs: median 0.49200151010563453 bp, mean 0.49200151010563453 bp, range [0.3470103611539483, 0.6369926590573207] bp
- all pairs median-of-medians: 0.22424348231092753 bp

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

- raw samples: `reports/cost_measurement_forex/fx_overlap_samples_20261222T1402Z.json`
- does not overwrite: reports/cost_measurement_forex/FOREX_COST_20261122.json, reports/cost_measurement_forex/FOREX_COST_20261122.md, reports/cost_measurement_forex/fx_top_of_book_samples.json, reports/cost_measurement_forex/fx_top_of_book_samples_window2.json
- kept previous artifact: no
