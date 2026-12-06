# PC-13 PENNY SEASONALITY SWEEP — 2026-12-05

_Generated 2026-12-05T21:14:00+00:00 by `scripts/run_penny_seasonality.py`._

**Status: OPT-IN RESEARCH SIDECAR. No production wiring.** No caller in `quality_gates.py`, `dashboard_generator.py`, or any pick / scoring path. Fetches free yfinance data, runs the pre-registered signal through `edge_stability_harness` (imported unmodified), writes this report.

## Pre-registered hypothesis (PC-13)

Calendar-anchored monthly seasonality across the 59-symbol penny universe. The directional sign for each calendar month and the very decision to trade it are derived **only from training years strictly before the fixed cut date**, then applied **unchanged** to the out-of-sample test years — genuinely look-ahead-free.

- train/test cut: **2020-01-01** (training = before; test = on/after).
- a month is traded iff its training-year mean daily return is >= 2.0 bps/day in magnitude.
- universe: 59 symbols from `data/penny_universe_seed.json`

## Frozen calendar learned from TRAINING years only

- **All symbols pooled**: Jan LONG (+13.3bps/d, n=10220), Feb LONG (+11.9bps/d, n=9650), Mar LONG (+13.5bps/d, n=11062), Apr LONG (+12.9bps/d, n=10663), May LONG (+2.5bps/d, n=11000), Jun LONG (+11.5bps/d, n=11084), Aug LONG (+2.7bps/d, n=11794), Sep LONG (+4.8bps/d, n=10771), Oct LONG (+3.9bps/d, n=11791), Nov LONG (+8.3bps/d, n=10934), Dec LONG (+25.3bps/d, n=11271)

## Data

- yfinance daily OHLCV for 59 penny symbols, free, no key. Cached to `tools\cache\penny_seasonality\penny_seasonality_cache.json`.
- Out-of-sample test-year resolved records: **85705**.

## Harness verdict (THE gate — harness imported UNMODIFIED)

- per-window eff (new->old): `-0.49 +0.67 +0.10 -0.08 -0.02 +0.02 +0.08 -0.03 +0.19 +0.10 +0.26 -0.37 -0.03 +0.18 -0.18 +0.22 -0.05 +0.11 -0.07 +0.07 -0.24 +0.34 +0.00 -0.04 -0.28 +0.49 -0.13 +0.30 +0.29 -0.10 -0.10 +0.02 +0.19 +0.18 +0.29 -0.24 +0.14 -0.06 +0.44 -0.25 -0.43 -0.29 +0.01 -0.10 -0.26 -0.30 +0.06 +0.23 -0.18 +0.07 -0.27 -0.06 -0.13 +0.20 -0.61 -0.17 -0.48 -0.08 +0.19 +0.22 +0.03 +0.33 +0.19 +0.22 -0.01 -0.06 +0.41 -0.27 -0.34 +0.21 -0.60 -0.09 +0.16 -0.04 +0.41 -0.03 -0.05 +0.35 -0.24 +0.38 +0.13 -0.29 +0.24 +0.11 +0.36 -0.12 +0.06 +0.22 -0.16 +0.44 -0.37 +0.40 -0.29 +0.04 +0.66 +0.26 +0.48 +0.25 +0.25 -0.33 -0.02 +0.50 +0.35 +0.49 -0.12 +0.52 +0.11 +0.08 -0.14 +0.51 +0.25 -0.23 -0.10 -0.10 -0.02 -0.56 +0.08 +0.40 +0.20 +0.31 +0.41 +0.21 -0.05 +0.28 -0.06 -0.25 -0.38 +0.04 -0.20 -0.25 +0.18 -0.42 -0.06 +0.34 -0.13 +0.20 -0.19 -0.11 -0.15 +0.48 +0.21 -0.08 +0.36 +0.49 -0.15 -0.06 -0.18 +0.12 +0.08 +0.39 -0.31 +0.40 +0.33 -0.21 -0.14 +0.28 +0.49 -0.29 -0.23 +0.47 -0.30 +0.07 -0.14 +0.42 -0.48 -0.46 +0.60 +0.00 +0.34 -0.10 +0.08`
- windows scored: 171  (strong: 50)
- sign: `mixed`  same-sign ok: False
- harness `is_admissible()`: False
- harness reason: REJECTED — strong in 50 windows but signs split (34+/16-); needs 3 same-sign

## Edge & cost survival (out-of-sample test years)

- pooled WR: 45.56%
- gross mean per-trade return: 0.000641
- net mean per-trade return (after 30bps): -0.002359
- cost-survival (|gross| > 30bps): 89.3%  (gate >= 60%: PASS)

## Monthly breakdown (OOS test years)

- **Jan**: n=7455, mean=+0.1905%, t=+2.85, WR=46.1%, LONG
- **Feb**: n=7116, mean=+0.0080%, t=+0.10, WR=44.5%, LONG
- **Mar**: n=8199, mean=-0.2098%, t=-2.73, WR=45.0%, SHORT
- **Apr**: n=7742, mean=+0.0982%, t=+1.62, WR=46.0%, LONG
- **May**: n=7855, mean=+0.2394%, t=+3.62, WR=47.6%, LONG
- **Jun**: n=7839, mean=+0.0870%, t=+1.42, WR=45.0%, LONG
- **Aug**: n=8294, mean=+0.0906%, t=+1.65, WR=46.3%, LONG
- **Sep**: n=7847, mean=-0.1302%, t=-2.48, WR=43.0%, SHORT
- **Oct**: n=8389, mean=-0.0120%, t=-0.21, WR=45.0%, SHORT
- **Nov**: n=7787, mean=+0.2591%, t=+2.87, WR=46.3%, LONG
- **Dec**: n=7182, mean=+0.1068%, t=+1.95, WR=46.3%, LONG

## VERDICT: **REJECTED**

The frozen seasonal calendar was applied out-of-sample and the harness rendered a real verdict — the monthly sign does not separate winners stably across enough 14-day windows (or fails the cost gate). Clean kill. No wiring.
