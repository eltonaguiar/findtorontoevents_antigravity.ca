# 2026-12-18 — CR-08 panel freshness regression: truncated funding/klines cache

## What was broken

The Strategy Exploration runs (2026-12-18 00:12Z and 23:42Z) failed the panel
freshness gate:

```
CR-08 BTCUSDT: latest exit 2026-12-08 -> 2026-11-26 (n 21 -> 19)
FAIL: 1 latest-exit regression(s) across 1 row(s) [CR-08]
```

Cause: the Binance cache in `data/cache/funding/` was stale and short.

- `BTCUSDT_funding.json` held only 500 prints (2026-07-03..2026-12-16). fapi
  caps one fundingRate page at 500 rows even when `limit=1000` is asked for,
  so an unpaged fetch covers only ~5.5 months.
- `cron_explore_strategies.py` skipped the refresh whenever the cache file
  existed, so the paid-for history never grew and never updated.
- `BTCUSDT_8h.json` ended 2026-12-04 and was never refreshed.

With the short cache, `r_cr08()` produced 19 trades ending 2026-11-26 instead
of 21 ending 2026-12-08, which moved the row's latest exit backwards.

## What changed

`tools/unblock_rules.py`

- New `refresh_funding(sym)`: pages fapi back 6 pages (3000 prints, ~2.7y),
  merges new rows into the existing cache by `fundingTime`, sorts, writes
  atomically, and never shrinks the cache. Uses the Vision archive only when
  fapi fails and no cache exists.
- New `refresh_klines(sym, interval)`: same merge/no-shrink logic for 8h
  spot klines.

`tools/cron_explore_strategies.py`

- The "Binance funding refresh" step now calls `refresh_funding` for
  BTCUSDT/ETHUSDT/SOLUSDT and `refresh_klines` for BTCUSDT 8h, instead of
  skipping existing cache files.

`tests/test_unblock_rules_vision_fallback.py`

- New test: refresh merges old + new rows and an empty refresh keeps the
  cache intact.

Cache repaired locally with the new helpers:
BTCUSDT/ETHUSDT/SOLUSDT funding = 3000 prints each (from 2024-03-24);
BTCUSDT 8h klines = 4045 bars (to 2026-12-19).

## How it was verified

- `python3 -m py_compile tools/unblock_rules.py tools/cron_explore_strategies.py` — OK.
- `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest tests/test_unblock_rules_vision_fallback.py tests/test_unblock_rules_always_emits_every_rule.py -q` — 10 passed.
- `python3 tools/unblock_rules.py` — CR-08 n=131, mean=0.6527, t=1.09, pf=1.29, wr=51.1.
- `python3 tools/strategy_hub.py` — exit 0, hub written (296 strategies).
- `python3 tools/panel_freshness_gate.py --current docs/strategy_hub/strategies_hub.json --previous git:HEAD --panel-dir data/cache/hub_scan --table-out docs/strategy_hub/panel_freshness.json` — `PASS: every row's latest exit is >= the previous regen's`, exit 0.

Not verified: the GitHub runner. There fapi/api return HTTP 451, so the
refresh steps keep the existing cache (no shrink) and the Vision fallback is
used only when no cache exists; the next scheduled run is the end-to-end check.
