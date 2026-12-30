# FOREX cost - London/NY overlap measurement (20261230)

**Status: `MEASURED_REPRESENTATIVE`** - generated 2026-12-30T15:01:12.731224+00:00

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
| eurusd | 30 | 0.283 | 0.377 | 0.424 | 0.471 | 0.471 | 0.408 | 0.071 | 26 | 24 | 2 | 0.5 | **REPRESENTATIVE** | n=30>= 30, distinct=26, max_run=2, median=0.424bp<=8.0bp, IQR/median=0.222<=0.5 |
| gbpusd | 30 | 0.472 | 0.629 | 0.629 | 0.708 | 0.786 | 0.655 | 0.086 | 27 | 26 | 2 | 0.6 | **REPRESENTATIVE** | n=30>= 30, distinct=27, max_run=2, median=0.629bp<=8.0bp, IQR/median=0.125<=0.5 |
| usdjpy | 30 | 0.370 | 0.431 | 0.493 | 0.554 | 0.739 | 0.513 | 0.105 | 29 | 26 | 2 | 0.9 | **REPRESENTATIVE** | n=30>= 30, distinct=29, max_run=2, median=0.493bp<=8.0bp, IQR/median=0.250<=0.5 |
| audusd | 30 | 0.617 | 0.617 | 0.772 | 0.926 | 1.080 | 0.807 | 0.155 | 24 | 20 | 1 | 1.1 | **REPRESENTATIVE** | n=30>= 30, distinct=24, max_run=1, median=0.772bp<=8.0bp, IQR/median=0.400<=0.5 |
| usdcad | 30 | 0.416 | 0.624 | 0.624 | 0.763 | 0.833 | 0.659 | 0.101 | 25 | 22 | 2 | 0.6 | **REPRESENTATIVE** | n=30>= 30, distinct=25, max_run=2, median=0.624bp<=8.0bp, IQR/median=0.222<=0.5 |
| usdchf | 30 | 0.692 | 0.836 | 0.922 | 1.038 | 1.153 | 0.953 | 0.135 | 28 | 25 | 1 | 0.7 | **REPRESENTATIVE** | n=30>= 30, distinct=28, max_run=1, median=0.922bp<=8.0bp, IQR/median=0.219<=0.5 |
| eurgbp | 30 | 0.599 | 0.599 | 0.719 | 0.839 | 0.959 | 0.731 | 0.115 | 24 | 20 | 3 | 0.8 | **REPRESENTATIVE** | n=30>= 30, distinct=24, max_run=3, median=0.719bp<=8.0bp, IQR/median=0.333<=0.5 |
| eurjpy | 30 | 0.464 | 0.580 | 0.638 | 0.696 | 0.813 | 0.642 | 0.099 | 29 | 28 | 1 | 0.6 | **REPRESENTATIVE** | n=30>= 30, distinct=29, max_run=1, median=0.638bp<=8.0bp, IQR/median=0.182<=0.5 |

## Aggregate

- verdict counts: `{'REPRESENTATIVE': 8}`
- representative pairs: 8 / 8 (eurusd, gbpusd, usdjpy, audusd, usdcad, usdchf, eurgbp, eurjpy)
- **decision cost:** 0.633688 bp - median of per-pair medians over REPRESENTATIVE probe pairs (n=8) - the all-pairs basis, matching the 55-cross traded universe
- USD-major median-of-medians: 0.6267486121335513 bp
- all representative pairs: median 0.6336878920376376 bp, mean 0.652670253231257 bp, range [0.42396371873121813, 0.9223709546615371] bp
- all pairs median-of-medians: 0.6336878920376376 bp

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

- raw samples: `reports/cost_measurement_forex/fx_overlap_samples_20261230T1501Z.json`
- does not overwrite: reports/cost_measurement_forex/FOREX_COST_20261122.json, reports/cost_measurement_forex/FOREX_COST_20261122.md, reports/cost_measurement_forex/fx_top_of_book_samples.json, reports/cost_measurement_forex/fx_top_of_book_samples_window2.json
- kept previous artifact: no
