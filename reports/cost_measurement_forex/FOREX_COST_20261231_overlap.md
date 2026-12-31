# FOREX cost - London/NY overlap measurement (20261231)

**Status: `MEASURED_REPRESENTATIVE`** - generated 2026-12-31T13:51:27.519458+00:00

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
| eurusd | 30 | 0.284 | 0.378 | 0.378 | 0.473 | 0.567 | 0.410 | 0.080 | 29 | 28 | 1 | 0.8 | **REPRESENTATIVE** | n=30>= 30, distinct=29, max_run=1, median=0.378bp<=8.0bp, IQR/median=0.250<=0.5 |
| gbpusd | 30 | 0.551 | 0.709 | 0.709 | 0.788 | 0.866 | 0.722 | 0.088 | 29 | 27 | 2 | 0.7 | **REPRESENTATIVE** | n=30>= 30, distinct=29, max_run=2, median=0.709bp<=8.0bp, IQR/median=0.111<=0.5 |
| usdjpy | 30 | 0.430 | 0.507 | 0.553 | 0.615 | 0.738 | 0.568 | 0.082 | 26 | 24 | 1 | 0.8 | **REPRESENTATIVE** | n=30>= 30, distinct=26, max_run=1, median=0.553bp<=8.0bp, IQR/median=0.194<=0.5 |
| audusd | 30 | 0.617 | 0.771 | 0.772 | 0.925 | 1.080 | 0.828 | 0.125 | 24 | 23 | 2 | 0.8 | **REPRESENTATIVE** | n=30>= 30, distinct=24, max_run=2, median=0.772bp<=8.0bp, IQR/median=0.200<=0.5 |
| usdcad | 30 | 0.415 | 0.692 | 0.693 | 0.762 | 0.900 | 0.716 | 0.097 | 30 | 30 | 1 | 0.8 | **REPRESENTATIVE** | n=30>= 30, distinct=30, max_run=1, median=0.693bp<=8.0bp, IQR/median=0.100<=0.5 |
| usdchf | 30 | 0.574 | 0.803 | 0.918 | 0.918 | 1.033 | 0.861 | 0.141 | 28 | 28 | 1 | 0.8 | **REPRESENTATIVE** | n=30>= 30, distinct=28, max_run=1, median=0.918bp<=8.0bp, IQR/median=0.125<=0.5 |
| eurgbp | 30 | 0.120 | 0.240 | 0.420 | 0.480 | 0.960 | 0.388 | 0.206 | 26 | 23 | 2 | 0.7 | **WIDE** | IQR/median=0.572 > 0.5 (unstable) |
| eurjpy | 30 | 0.291 | 0.581 | 0.639 | 0.755 | 0.872 | 0.639 | 0.148 | 29 | 29 | 1 | 0.8 | **REPRESENTATIVE** | n=30>= 30, distinct=29, max_run=1, median=0.639bp<=8.0bp, IQR/median=0.273<=0.5 |

## Aggregate

- verdict counts: `{'REPRESENTATIVE': 7, 'WIDE': 1}`
- representative pairs: 7 / 8 (eurusd, gbpusd, usdjpy, audusd, usdcad, usdchf, eurjpy)
- **decision cost:** 0.692655 bp - median of per-pair medians over REPRESENTATIVE probe pairs (n=7) - the all-pairs basis, matching the 55-cross traded universe
- USD-major median-of-medians: 0.7008271281261671 bp
- all representative pairs: median 0.6926550857726456 bp, mean 0.6660004070653045 bp, range [0.3783042513297528, 0.9179470134421215] bp
- all pairs median-of-medians: 0.6660029851281102 bp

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

- raw samples: `reports/cost_measurement_forex/fx_overlap_samples_20261231T1351Z.json`
- does not overwrite: reports/cost_measurement_forex/FOREX_COST_20261122.json, reports/cost_measurement_forex/FOREX_COST_20261122.md, reports/cost_measurement_forex/fx_top_of_book_samples.json, reports/cost_measurement_forex/fx_top_of_book_samples_window2.json
- kept previous artifact: no
