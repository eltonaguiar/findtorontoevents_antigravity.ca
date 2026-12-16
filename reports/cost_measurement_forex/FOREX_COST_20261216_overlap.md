# FOREX cost - London/NY overlap measurement (20261216)

**Status: `MEASURED_REPRESENTATIVE`** - generated 2026-12-16T15:01:10.668319+00:00

- **Endpoint:** `https://api.tiingo.com/tiingo/fx/top` via [`tools/fx_cost_sampler.py`](../../tools/fx_cost_sampler.py)
- **Session check:** weekday Wednesday 15:xx UTC inside 13:00-16:00 UTC -> `LONDON_NY_OVERLAP` (in-window: True)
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
| eurusd | 30 | 0.093 | 0.187 | 0.234 | 0.280 | 0.374 | 0.234 | 0.077 | 27 | 26 | 1 | 0.4 | **REPRESENTATIVE** | n=30>= 30, distinct=27, max_run=1, median=0.234bp<=8.0bp, IQR/median=0.400<=0.5 |
| gbpusd | 30 | 0.078 | 0.157 | 0.157 | 0.235 | 0.313 | 0.185 | 0.078 | 28 | 27 | 2 | 0.4 | **WIDE** | IQR/median=0.500 > 0.5 (unstable) |
| usdjpy | 30 | 0.062 | 0.077 | 0.123 | 0.124 | 0.247 | 0.119 | 0.046 | 29 | 28 | 1 | 0.5 | **REPRESENTATIVE** | n=30>= 30, distinct=29, max_run=1, median=0.123bp<=8.0bp, IQR/median=0.375<=0.5 |
| audusd | 30 | 0.156 | 0.313 | 0.313 | 0.469 | 0.626 | 0.370 | 0.126 | 25 | 21 | 2 | 0.6 | **WIDE** | IQR/median=0.500 > 0.5 (unstable) |
| usdcad | 30 | 0.069 | 0.156 | 0.242 | 0.277 | 0.346 | 0.228 | 0.079 | 30 | 30 | 1 | 0.6 | **WIDE** | IQR/median=0.500 > 0.5 (unstable) |
| usdchf | 30 | 0.344 | 0.573 | 0.688 | 0.774 | 0.918 | 0.658 | 0.147 | 26 | 24 | 1 | 0.3 | **REPRESENTATIVE** | n=30>= 30, distinct=26, max_run=1, median=0.688bp<=8.0bp, IQR/median=0.292<=0.5 |
| eurgbp | 30 | 0.119 | 0.358 | 0.477 | 0.477 | 0.597 | 0.418 | 0.107 | 26 | 23 | 2 | 0.3 | **REPRESENTATIVE** | n=30>= 30, distinct=26, max_run=2, median=0.477bp<=8.0bp, IQR/median=0.250<=0.5 |
| eurjpy | 30 | 0.115 | 0.289 | 0.346 | 0.404 | 0.519 | 0.346 | 0.092 | 28 | 27 | 1 | 0.5 | **REPRESENTATIVE** | n=30>= 30, distinct=28, max_run=1, median=0.346bp<=8.0bp, IQR/median=0.333<=0.5 |

## Aggregate

- verdict counts: `{'REPRESENTATIVE': 5, 'WIDE': 3}`
- representative pairs: 5 / 8 (eurusd, usdjpy, usdchf, eurgbp, eurjpy)
- **decision cost:** 0.346293 bp - median of per-pair medians over REPRESENTATIVE probe pairs (n=5) - the all-pairs basis, matching the 55-cross traded universe
- USD-major median-of-medians: 0.2335905418854824 bp
- all representative pairs: median 0.3462933634630524 bp, mean 0.3737654048047781 bp, range [0.12349795618388097, 0.6882036183435246] bp
- all pairs median-of-medians: 0.27740992879376386 bp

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

- raw samples: `reports/cost_measurement_forex/fx_overlap_samples_20261216T1501Z.json`
- does not overwrite: reports/cost_measurement_forex/FOREX_COST_20261122.json, reports/cost_measurement_forex/FOREX_COST_20261122.md, reports/cost_measurement_forex/fx_top_of_book_samples.json, reports/cost_measurement_forex/fx_top_of_book_samples_window2.json
- kept previous artifact: no
