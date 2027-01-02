# FOREX cost - London/NY overlap measurement (20261231)

**Status: `MEASURED_REPRESENTATIVE`** - generated 2026-12-31T15:56:43.517362+00:00

- **Endpoint:** `https://api.tiingo.com/tiingo/fx/top` via [`tools/fx_cost_sampler.py`](../../tools/fx_cost_sampler.py)
- **Session check:** weekday Thursday 15:xx UTC inside 13:00-16:00 UTC -> `LONDON_NY_OVERLAP` (in-window: True)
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
| eurusd | 30 | 0.284 | 0.379 | 0.473 | 0.568 | 0.662 | 0.473 | 0.099 | 28 | 26 | 2 | 0.8 | **REPRESENTATIVE** | n=30>= 30, distinct=28, max_run=2, median=0.473bp<=8.0bp, IQR/median=0.400<=0.5 |
| gbpusd | 30 | 0.394 | 0.571 | 0.669 | 0.788 | 0.866 | 0.669 | 0.137 | 30 | 28 | 1 | 0.5 | **REPRESENTATIVE** | n=30>= 30, distinct=30, max_run=1, median=0.669bp<=8.0bp, IQR/median=0.324<=0.5 |
| usdjpy | 30 | 0.246 | 0.369 | 0.491 | 0.553 | 0.676 | 0.467 | 0.108 | 30 | 28 | 1 | 0.5 | **REPRESENTATIVE** | n=30>= 30, distinct=30, max_run=1, median=0.491bp<=8.0bp, IQR/median=0.375<=0.5 |
| audusd | 30 | 0.462 | 0.616 | 0.616 | 0.770 | 1.078 | 0.688 | 0.155 | 27 | 25 | 1 | 1.0 | **REPRESENTATIVE** | n=30>= 30, distinct=27, max_run=1, median=0.616bp<=8.0bp, IQR/median=0.250<=0.5 |
| usdcad | 30 | 0.416 | 0.503 | 0.624 | 0.624 | 0.763 | 0.596 | 0.094 | 29 | 25 | 1 | 0.4 | **REPRESENTATIVE** | n=30>= 30, distinct=29, max_run=1, median=0.624bp<=8.0bp, IQR/median=0.195<=0.5 |
| usdchf | 30 | 0.344 | 0.687 | 0.859 | 1.003 | 1.146 | 0.836 | 0.213 | 30 | 27 | 1 | 0.7 | **REPRESENTATIVE** | n=30>= 30, distinct=30, max_run=1, median=0.859bp<=8.0bp, IQR/median=0.367<=0.5 |
| eurgbp | 30 | 0.481 | 0.721 | 0.841 | 0.961 | 1.322 | 0.841 | 0.167 | 25 | 23 | 2 | 0.7 | **REPRESENTATIVE** | n=30>= 30, distinct=25, max_run=2, median=0.841bp<=8.0bp, IQR/median=0.286<=0.5 |
| eurjpy | 30 | 0.465 | 0.697 | 0.756 | 0.799 | 0.988 | 0.732 | 0.123 | 30 | 29 | 1 | 0.5 | **REPRESENTATIVE** | n=30>= 30, distinct=30, max_run=1, median=0.756bp<=8.0bp, IQR/median=0.134<=0.5 |

## Aggregate

- verdict counts: `{'REPRESENTATIVE': 8}`
- representative pairs: 8 / 8 (eurusd, gbpusd, usdjpy, audusd, usdcad, usdchf, eurgbp, eurjpy)
- **decision cost:** 0.64665 bp - median of per-pair medians over REPRESENTATIVE probe pairs (n=8) - the all-pairs basis, matching the 55-cross traded universe
- USD-major median-of-medians: 0.6201664838387907 bp
- all representative pairs: median 0.6466500771029747 bp, mean 0.6662534884852203 bp, range [0.4730503248823119, 0.8593753216950388] bp
- all pairs median-of-medians: 0.6466500771029747 bp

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

- raw samples: `reports/cost_measurement_forex/fx_overlap_samples_20261231T1556Z.json`
- does not overwrite: reports/cost_measurement_forex/FOREX_COST_20261122.json, reports/cost_measurement_forex/FOREX_COST_20261122.md, reports/cost_measurement_forex/fx_top_of_book_samples.json, reports/cost_measurement_forex/fx_top_of_book_samples_window2.json
- kept previous artifact: no
