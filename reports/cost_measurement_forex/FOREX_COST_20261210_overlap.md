# FOREX cost - London/NY overlap measurement (20261210)

**Status: `MEASURED_REPRESENTATIVE`** - generated 2026-12-10T13:51:01.920156+00:00

- **Endpoint:** `https://api.tiingo.com/tiingo/fx/top` via [`tools/fx_cost_sampler.py`](../../tools/fx_cost_sampler.py)
- **Session check:** weekday Thursday 13:xx UTC inside 13:00-16:00 UTC -> `LONDON_NY_OVERLAP` (in-window: True)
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
| eurusd | 30 | 0.092 | 0.184 | 0.185 | 0.277 | 0.369 | 0.224 | 0.086 | 29 | 29 | 2 | 0.5 | **WIDE** | IQR/median=0.500 > 0.5 (unstable) |
| gbpusd | 30 | 0.077 | 0.173 | 0.231 | 0.308 | 0.385 | 0.254 | 0.084 | 29 | 28 | 1 | 0.5 | **WIDE** | IQR/median=0.583 > 0.5 (unstable) |
| usdjpy | 30 | 0.062 | 0.124 | 0.124 | 0.186 | 0.248 | 0.145 | 0.057 | 29 | 27 | 2 | 0.5 | **WIDE** | IQR/median=0.500 > 0.5 (unstable) |
| audusd | 30 | 0.152 | 0.304 | 0.304 | 0.456 | 0.608 | 0.355 | 0.128 | 27 | 25 | 2 | 0.4 | **WIDE** | IQR/median=0.500 > 0.5 (unstable) |
| usdcad | 30 | 0.070 | 0.209 | 0.279 | 0.349 | 0.419 | 0.277 | 0.081 | 29 | 27 | 1 | 0.4 | **REPRESENTATIVE** | n=30>= 30, distinct=29, max_run=1, median=0.279bp<=8.0bp, IQR/median=0.500<=0.5 |
| usdchf | 30 | 0.116 | 0.611 | 0.756 | 0.815 | 1.047 | 0.713 | 0.213 | 30 | 29 | 1 | 0.4 | **REPRESENTATIVE** | n=30>= 30, distinct=30, max_run=1, median=0.756bp<=8.0bp, IQR/median=0.270<=0.5 |
| eurgbp | 30 | 0.120 | 0.360 | 0.360 | 0.480 | 0.600 | 0.412 | 0.132 | 28 | 28 | 1 | 0.6 | **REPRESENTATIVE** | n=30>= 30, distinct=28, max_run=1, median=0.360bp<=8.0bp, IQR/median=0.333<=0.5 |
| eurjpy | 30 | 0.057 | 0.243 | 0.400 | 0.458 | 0.629 | 0.353 | 0.147 | 29 | 28 | 1 | 0.5 | **WIDE** | IQR/median=0.535 > 0.5 (unstable) |

## Aggregate

- verdict counts: `{'WIDE': 5, 'REPRESENTATIVE': 3}`
- representative pairs: 3 / 8 (usdcad, usdchf, eurgbp)
- **decision cost:** 0.359859 bp - median of per-pair medians over REPRESENTATIVE probe pairs (n=3) - the all-pairs basis, matching the 55-cross traded universe
- USD-major median-of-medians: 0.5175624973660768 bp
- all representative pairs: median 0.35985893541422626 bp, mean 0.4649946433821266 bp, range [0.2792759770604613, 0.7558490176716923] bp
- all pairs median-of-medians: 0.2917789928919656 bp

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

- raw samples: `reports/cost_measurement_forex/fx_overlap_samples_20261210T1351Z.json`
- does not overwrite: reports/cost_measurement_forex/FOREX_COST_20261122.json, reports/cost_measurement_forex/FOREX_COST_20261122.md, reports/cost_measurement_forex/fx_top_of_book_samples.json, reports/cost_measurement_forex/fx_top_of_book_samples_window2.json
- kept previous artifact: no
