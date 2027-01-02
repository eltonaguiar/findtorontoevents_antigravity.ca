# FOREX cost - London/NY overlap measurement (20261229)

**Status: `MEASURED_REPRESENTATIVE`** - generated 2026-12-29T15:05:24.247501+00:00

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
| eurusd | 30 | 0.187 | 0.375 | 0.469 | 0.562 | 0.562 | 0.440 | 0.102 | 27 | 26 | 1 | 0.8 | **REPRESENTATIVE** | n=30>= 30, distinct=27, max_run=1, median=0.469bp<=8.0bp, IQR/median=0.400<=0.5 |
| gbpusd | 30 | 0.548 | 0.626 | 0.704 | 0.782 | 0.860 | 0.688 | 0.093 | 28 | 27 | 2 | 0.6 | **REPRESENTATIVE** | n=30>= 30, distinct=28, max_run=2, median=0.704bp<=8.0bp, IQR/median=0.222<=0.5 |
| usdjpy | 30 | 0.246 | 0.492 | 0.522 | 0.614 | 0.737 | 0.526 | 0.098 | 26 | 22 | 2 | 1.0 | **REPRESENTATIVE** | n=30>= 30, distinct=26, max_run=2, median=0.522bp<=8.0bp, IQR/median=0.235<=0.5 |
| audusd | 30 | 0.614 | 0.614 | 0.768 | 0.921 | 1.075 | 0.778 | 0.145 | 26 | 26 | 2 | 0.5 | **REPRESENTATIVE** | n=30>= 30, distinct=26, max_run=2, median=0.768bp<=8.0bp, IQR/median=0.400<=0.5 |
| usdcad | 30 | 0.626 | 0.695 | 0.730 | 0.765 | 0.904 | 0.728 | 0.063 | 27 | 27 | 2 | 0.8 | **REPRESENTATIVE** | n=30>= 30, distinct=27, max_run=2, median=0.730bp<=8.0bp, IQR/median=0.096<=0.5 |
| usdchf | 30 | 0.692 | 0.924 | 1.039 | 1.154 | 1.155 | 1.008 | 0.145 | 28 | 27 | 2 | 0.8 | **REPRESENTATIVE** | n=30>= 30, distinct=28, max_run=2, median=1.039bp<=8.0bp, IQR/median=0.222<=0.5 |
| eurgbp | 30 | 0.719 | 0.838 | 0.839 | 0.959 | 1.078 | 0.887 | 0.107 | 24 | 23 | 2 | 0.6 | **REPRESENTATIVE** | n=30>= 30, distinct=24, max_run=2, median=0.839bp<=8.0bp, IQR/median=0.143<=0.5 |
| eurjpy | 30 | 0.518 | 0.533 | 0.633 | 0.691 | 0.806 | 0.628 | 0.089 | 30 | 26 | 1 | 0.7 | **REPRESENTATIVE** | n=30>= 30, distinct=30, max_run=1, median=0.633bp<=8.0bp, IQR/median=0.250<=0.5 |

## Aggregate

- verdict counts: `{'REPRESENTATIVE': 8}`
- representative pairs: 8 / 8 (eurusd, gbpusd, usdjpy, audusd, usdcad, usdchf, eurgbp, eurjpy)
- **decision cost:** 0.716992 bp - median of per-pair medians over REPRESENTATIVE probe pairs (n=8) - the all-pairs basis, matching the 55-cross traded universe
- USD-major median-of-medians: 0.7169920777868861 bp
- all representative pairs: median 0.7169920777868861 bp, mean 0.7128940945220046 bp, range [0.4685091596451191, 1.0386433015922951] bp
- all pairs median-of-medians: 0.7169920777868861 bp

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

- raw samples: `reports/cost_measurement_forex/fx_overlap_samples_20261229T1505Z.json`
- does not overwrite: reports/cost_measurement_forex/FOREX_COST_20261122.json, reports/cost_measurement_forex/FOREX_COST_20261122.md, reports/cost_measurement_forex/fx_top_of_book_samples.json, reports/cost_measurement_forex/fx_top_of_book_samples_window2.json
- kept previous artifact: no
