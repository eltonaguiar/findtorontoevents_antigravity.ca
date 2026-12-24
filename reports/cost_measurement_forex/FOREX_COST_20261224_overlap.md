# FOREX cost - London/NY overlap measurement (20261224)

**Status: `MEASURED_REPRESENTATIVE`** - generated 2026-12-24T14:01:21.855049+00:00

- **Endpoint:** `https://api.tiingo.com/tiingo/fx/top` via [`tools/fx_cost_sampler.py`](../../tools/fx_cost_sampler.py)
- **Session check:** weekday Thursday 14:xx UTC inside 13:00-16:00 UTC -> `LONDON_NY_OVERLAP` (in-window: True)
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
| eurusd | 30 | 0.093 | 0.187 | 0.280 | 0.280 | 0.374 | 0.234 | 0.073 | 27 | 26 | 2 | 0.8 | **REPRESENTATIVE** | n=30>= 30, distinct=27, max_run=2, median=0.280bp<=8.0bp, IQR/median=0.333<=0.5 |
| gbpusd | 30 | 0.078 | 0.156 | 0.235 | 0.235 | 0.469 | 0.214 | 0.096 | 27 | 24 | 2 | 0.7 | **REPRESENTATIVE** | n=30>= 30, distinct=27, max_run=2, median=0.235bp<=8.0bp, IQR/median=0.334<=0.5 |
| usdjpy | 30 | 0.062 | 0.124 | 0.154 | 0.185 | 0.247 | 0.161 | 0.053 | 24 | 22 | 2 | 0.8 | **REPRESENTATIVE** | n=30>= 30, distinct=24, max_run=2, median=0.154bp<=8.0bp, IQR/median=0.400<=0.5 |
| audusd | 30 | 0.153 | 0.307 | 0.460 | 0.460 | 0.613 | 0.404 | 0.117 | 21 | 20 | 2 | 0.8 | **REPRESENTATIVE** | n=30>= 30, distinct=21, max_run=2, median=0.460bp<=8.0bp, IQR/median=0.333<=0.5 |
| usdcad | 30 | 0.070 | 0.209 | 0.244 | 0.279 | 0.349 | 0.237 | 0.072 | 26 | 25 | 2 | 0.9 | **REPRESENTATIVE** | n=30>= 30, distinct=26, max_run=2, median=0.244bp<=8.0bp, IQR/median=0.286<=0.5 |
| usdchf | 30 | 0.116 | 0.347 | 0.463 | 0.579 | 0.926 | 0.486 | 0.196 | 29 | 25 | 2 | 0.7 | **WIDE** | IQR/median=0.500 > 0.5 (unstable) |
| eurgbp | 30 | 0.119 | 0.358 | 0.478 | 0.597 | 0.717 | 0.462 | 0.153 | 25 | 23 | 4 | 1.0 | **REPRESENTATIVE** | n=30>= 30, distinct=25, max_run=4, median=0.478bp<=8.0bp, IQR/median=0.500<=0.5 |
| eurjpy | 30 | 0.115 | 0.346 | 0.404 | 0.462 | 0.519 | 0.394 | 0.099 | 29 | 24 | 1 | 0.4 | **REPRESENTATIVE** | n=30>= 30, distinct=29, max_run=1, median=0.404bp<=8.0bp, IQR/median=0.286<=0.5 |

## Aggregate

- verdict counts: `{'REPRESENTATIVE': 7, 'WIDE': 1}`
- representative pairs: 7 / 8 (eurusd, gbpusd, usdjpy, audusd, usdcad, eurgbp, eurjpy)
- **decision cost:** 0.280295 bp - median of per-pair medians over REPRESENTATIVE probe pairs (n=7) - the all-pairs basis, matching the 55-cross traded universe
- USD-major median-of-medians: 0.2440658396102375 bp
- all representative pairs: median 0.28029524433093733 bp, mean 0.3221611940363848 bp, range [0.15438341065941313, 0.4778258926158412] bp
- all pairs median-of-medians: 0.34213168282015183 bp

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

- raw samples: `reports/cost_measurement_forex/fx_overlap_samples_20261224T1401Z.json`
- does not overwrite: reports/cost_measurement_forex/FOREX_COST_20261122.json, reports/cost_measurement_forex/FOREX_COST_20261122.md, reports/cost_measurement_forex/fx_top_of_book_samples.json, reports/cost_measurement_forex/fx_top_of_book_samples_window2.json
- kept previous artifact: no
