# FOREX cost - London/NY overlap measurement (20261229)

**Status: `MEASURED_REPRESENTATIVE`** - generated 2026-12-29T14:01:22.183214+00:00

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
| eurusd | 30 | 0.375 | 0.375 | 0.468 | 0.468 | 0.562 | 0.447 | 0.064 | 26 | 26 | 2 | 0.8 | **REPRESENTATIVE** | n=30>= 30, distinct=26, max_run=2, median=0.468bp<=8.0bp, IQR/median=0.200<=0.5 |
| gbpusd | 30 | 0.469 | 0.625 | 0.704 | 0.782 | 0.860 | 0.693 | 0.089 | 26 | 24 | 1 | 0.8 | **REPRESENTATIVE** | n=30>= 30, distinct=26, max_run=1, median=0.704bp<=8.0bp, IQR/median=0.222<=0.5 |
| usdjpy | 30 | 0.307 | 0.507 | 0.553 | 0.615 | 0.676 | 0.551 | 0.075 | 25 | 23 | 2 | 0.5 | **REPRESENTATIVE** | n=30>= 30, distinct=25, max_run=2, median=0.553bp<=8.0bp, IQR/median=0.194<=0.5 |
| audusd | 30 | 0.614 | 0.768 | 0.921 | 0.921 | 1.075 | 0.829 | 0.137 | 20 | 17 | 2 | 1.2 | **REPRESENTATIVE** | n=30>= 30, distinct=20, max_run=2, median=0.921bp<=8.0bp, IQR/median=0.167<=0.5 |
| usdcad | 30 | 0.626 | 0.765 | 0.800 | 0.904 | 0.974 | 0.818 | 0.108 | 27 | 24 | 2 | 0.7 | **REPRESENTATIVE** | n=30>= 30, distinct=27, max_run=2, median=0.800bp<=8.0bp, IQR/median=0.174<=0.5 |
| usdchf | 30 | 0.693 | 0.924 | 0.924 | 1.040 | 1.156 | 0.955 | 0.091 | 27 | 27 | 2 | 0.7 | **REPRESENTATIVE** | n=30>= 30, distinct=27, max_run=2, median=0.924bp<=8.0bp, IQR/median=0.125<=0.5 |
| eurgbp | 30 | 0.719 | 0.719 | 0.839 | 0.959 | 0.959 | 0.831 | 0.099 | 25 | 22 | 2 | 0.8 | **REPRESENTATIVE** | n=30>= 30, distinct=25, max_run=2, median=0.839bp<=8.0bp, IQR/median=0.286<=0.5 |
| eurjpy | 30 | 0.058 | 0.489 | 0.691 | 0.748 | 0.863 | 0.587 | 0.220 | 29 | 28 | 1 | 0.6 | **REPRESENTATIVE** | n=30>= 30, distinct=29, max_run=1, median=0.691bp<=8.0bp, IQR/median=0.375<=0.5 |

## Aggregate

- verdict counts: `{'REPRESENTATIVE': 8}`
- representative pairs: 8 / 8 (eurusd, gbpusd, usdjpy, audusd, usdcad, usdchf, eurgbp, eurjpy)
- **decision cost:** 0.751697 bp - median of per-pair medians over REPRESENTATIVE probe pairs (n=8) - the all-pairs basis, matching the 55-cross traded universe
- USD-major median-of-medians: 0.7516965228353855 bp
- all representative pairs: median 0.7516965228353855 bp, mean 0.7374700893696343 bp, range [0.46834020241433016, 0.9242197563830463] bp
- all pairs median-of-medians: 0.7516965228353855 bp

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

- raw samples: `reports/cost_measurement_forex/fx_overlap_samples_20261229T1401Z.json`
- does not overwrite: reports/cost_measurement_forex/FOREX_COST_20261122.json, reports/cost_measurement_forex/FOREX_COST_20261122.md, reports/cost_measurement_forex/fx_top_of_book_samples.json, reports/cost_measurement_forex/fx_top_of_book_samples_window2.json
- kept previous artifact: no
