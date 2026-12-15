# FOREX cost - London/NY overlap measurement (20261214)

**Status: `BLOCKED_NO_REPRESENTATIVE_SESSION`** - block reason `INSUFFICIENT_SAMPLES` - generated 2026-12-14T15:56:49.799492+00:00

- **Endpoint:** `https://api.tiingo.com/tiingo/fx/top` via [`tools/fx_cost_sampler.py`](../../tools/fx_cost_sampler.py)
- **Session check:** weekday Monday 15:xx UTC inside 13:00-16:00 UTC -> `LONDON_NY_OVERLAP` (in-window: True)
- **Sampling:** 10 polls, 20.0s apart, target n>=30 plausible quotes per pair
- **Commission:** `COMMISSION_UNKNOWN` - Tiingo top-of-book exposes bid/ask only; a retail commission cannot be determined from this feed and is NOT assumed zero. Round-trip cost here is SPREAD ONLY.
- **Strategy verdict:** `BLOCKED_NO_REPRESENTATIVE_SESSION` - no representative session -> no verdict move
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
| eurusd | 5 | 0.093 | 0.186 | 0.186 | 0.186 | 0.279 | 0.186 | 0.066 | 5 | 4 | 1 | 1.0 | **INSUFFICIENT_N** | n=5 < min_samples=30 |
| gbpusd | 5 | 0.078 | 0.078 | 0.078 | 0.155 | 0.233 | 0.124 | 0.070 | 5 | 5 | 1 | 0.1 | **INSUFFICIENT_N** | n=5 < min_samples=30 |
| usdjpy | 5 | 0.062 | 0.062 | 0.062 | 0.185 | 0.247 | 0.124 | 0.087 | 5 | 5 | 1 | 0.5 | **INSUFFICIENT_N** | n=5 < min_samples=30 |
| audusd | 5 | 0.155 | 0.309 | 0.309 | 0.309 | 0.619 | 0.340 | 0.169 | 5 | 5 | 1 | 0.8 | **INSUFFICIENT_N** | n=5 < min_samples=30 |
| usdcad | 5 | 0.069 | 0.138 | 0.138 | 0.138 | 0.138 | 0.125 | 0.031 | 5 | 5 | 1 | 0.8 | **INSUFFICIENT_N** | n=5 < min_samples=30 |
| usdchf | 5 | 0.230 | 0.461 | 0.461 | 0.576 | 0.576 | 0.461 | 0.141 | 5 | 5 | 1 | 0.6 | **INSUFFICIENT_N** | n=5 < min_samples=30 |
| eurgbp | 5 | 0.120 | 0.239 | 0.359 | 0.359 | 0.359 | 0.287 | 0.107 | 5 | 5 | 1 | 0.1 | **INSUFFICIENT_N** | n=5 < min_samples=30 |
| eurjpy | 5 | 0.172 | 0.230 | 0.230 | 0.287 | 0.345 | 0.253 | 0.066 | 5 | 5 | 1 | 0.4 | **INSUFFICIENT_N** | n=5 < min_samples=30 |

## Aggregate

- verdict counts: `{'INSUFFICIENT_N': 8}`
- representative pairs: 0 / 8
- **decision cost:** None bp
- USD-major median-of-medians: None bp
- all representative pairs: median None bp, mean None bp, range None bp
- all pairs median-of-medians: 0.2081070210012051 bp

## Chained FX mean-reversion re-run

- not run: `ABSENT`

## Strategy decision

- **verdict written: `BLOCKED_NO_REPRESENTATIVE_SESSION`**
- rule: no representative session -> no verdict move
- guard: allowlist ['NOT_INVESTABLE', 'HUMAN_REVIEW_REQUIRED', 'BLOCKED_NO_REPRESENTATIVE_SESSION', 'UNCHANGED_UNKNOWN'] enforced in `tools/fx_cost_sampler.py::guard_verdict (called before every write)`; INVESTABLE reachable: **False** - a machine that can promote a strategy to investable is a machine that can launder a bug into a position

## Programme state

- 0 INVESTABLE / 8 NOT_INVESTABLE / 6 UNKNOWN
- FX mean-reversion remains UNKNOWN until a representative weekday cost exists AND the window-clustered CI excludes zero
- none by default - a blocked run changes no verdict; a measured run may write NOT_INVESTABLE or HUMAN_REVIEW_REQUIRED, never INVESTABLE, and never edits the programme tally

## Provenance

- raw samples: `reports/cost_measurement_forex/fx_overlap_samples_20261214T1556Z.json`
- does not overwrite: reports/cost_measurement_forex/FOREX_COST_20261122.json, reports/cost_measurement_forex/FOREX_COST_20261122.md, reports/cost_measurement_forex/fx_top_of_book_samples.json, reports/cost_measurement_forex/fx_top_of_book_samples_window2.json
- kept previous artifact: /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/reports/cost_measurement_forex/FOREX_COST_20261214_overlap.json
