# FOREX cost - London/NY overlap measurement (20261230)

**Status: `MEASURED_REPRESENTATIVE`** - generated 2026-12-30T13:50:23.707264+00:00

- **Endpoint:** `https://api.tiingo.com/tiingo/fx/top` via [`tools/fx_cost_sampler.py`](../../tools/fx_cost_sampler.py)
- **Session check:** weekday Wednesday 13:xx UTC inside 13:00-16:00 UTC -> `LONDON_NY_OVERLAP` (in-window: True)
- **Sampling:** 31 polls, 20.0s apart, target n>=30 plausible quotes per pair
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
| eurusd | 30 | 0.283 | 0.471 | 0.471 | 0.566 | 0.660 | 0.487 | 0.082 | 26 | 25 | 1 | 0.7 | **REPRESENTATIVE** | n=30>= 30, distinct=26, max_run=1, median=0.471bp<=8.0bp, IQR/median=0.200<=0.5 |
| gbpusd | 31 | 0.472 | 0.629 | 0.708 | 0.786 | 0.865 | 0.692 | 0.089 | 30 | 30 | 1 | 0.7 | **REPRESENTATIVE** | n=31>= 30, distinct=30, max_run=1, median=0.708bp<=8.0bp, IQR/median=0.222<=0.5 |
| usdjpy | 31 | 0.123 | 0.431 | 0.554 | 0.585 | 0.677 | 0.496 | 0.136 | 24 | 19 | 2 | 0.8 | **REPRESENTATIVE** | n=31>= 30, distinct=24, max_run=2, median=0.554bp<=8.0bp, IQR/median=0.278<=0.5 |
| audusd | 31 | 0.463 | 0.772 | 0.772 | 0.926 | 1.081 | 0.812 | 0.149 | 30 | 29 | 1 | 0.7 | **REPRESENTATIVE** | n=31>= 30, distinct=30, max_run=1, median=0.772bp<=8.0bp, IQR/median=0.200<=0.5 |
| usdcad | 31 | 0.554 | 0.624 | 0.693 | 0.762 | 1.040 | 0.702 | 0.102 | 30 | 28 | 2 | 0.6 | **REPRESENTATIVE** | n=31>= 30, distinct=30, max_run=2, median=0.693bp<=8.0bp, IQR/median=0.200<=0.5 |
| usdchf | 31 | 0.576 | 0.691 | 0.807 | 0.922 | 0.922 | 0.799 | 0.107 | 23 | 20 | 2 | 0.9 | **REPRESENTATIVE** | n=31>= 30, distinct=23, max_run=2, median=0.807bp<=8.0bp, IQR/median=0.286<=0.5 |
| eurgbp | 31 | 0.120 | 0.719 | 0.839 | 0.959 | 1.199 | 0.800 | 0.274 | 25 | 22 | 4 | 0.6 | **REPRESENTATIVE** | n=31>= 30, distinct=25, max_run=4, median=0.839bp<=8.0bp, IQR/median=0.285<=0.5 |
| eurjpy | 31 | 0.058 | 0.319 | 0.464 | 0.522 | 0.870 | 0.440 | 0.205 | 31 | 30 | 1 | 0.6 | **REPRESENTATIVE** | n=31>= 30, distinct=31, max_run=1, median=0.464bp<=8.0bp, IQR/median=0.437<=0.5 |

## Aggregate

- verdict counts: `{'REPRESENTATIVE': 8}`
- representative pairs: 8 / 8 (eurusd, gbpusd, usdjpy, audusd, usdcad, usdchf, eurgbp, eurjpy)
- **decision cost:** 0.700404 bp - median of per-pair medians over REPRESENTATIVE probe pairs (n=8) - the all-pairs basis, matching the 55-cross traded universe
- USD-major median-of-medians: 0.70040402863823 bp
- all representative pairs: median 0.70040402863823 bp, mean 0.6635452615942317 bp, range [0.46424177711809017, 0.8392530647725264] bp
- all pairs median-of-medians: 0.70040402863823 bp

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

- raw samples: `reports/cost_measurement_forex/fx_overlap_samples_20261230T1350Z.json`
- does not overwrite: reports/cost_measurement_forex/FOREX_COST_20261122.json, reports/cost_measurement_forex/FOREX_COST_20261122.md, reports/cost_measurement_forex/fx_top_of_book_samples.json, reports/cost_measurement_forex/fx_top_of_book_samples_window2.json
- kept previous artifact: no
