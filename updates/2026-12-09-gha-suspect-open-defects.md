# 2026-12-09 GHA suspect open defects

Branch `fix/gha-suspect-defects-20261209` (from origin/main 4b036a35fa4).

## Fixed
1. `.github/workflows/alpha-engine-daily-picks.yml`: top-level `concurrency.cancel-in-progress` true -> false. A scheduled writer must not be cancelled mid-run by an overlapping run; the overlapping run now queues.
4. `tools/picks_now_professional.py`: `fetch_ohlcv_failover` only calls `tk.info` (yfinance quoteSummary) for `equity`-class symbols, and `fetch_analyst_info_failover` returns `{}` for crypto as well as forex/commodity (matching its own comment). `-USD`/`=X`/`=F` symbols have no quoteSummary and produced HTTP 404s. Equity picks are unchanged (same calls, same fallbacks). Not changed: ETF/delisted equity-class symbols still go through the equity path; no delisted list exists in this file.

## Skipped
2. `tools/etf_forward_tracker.py`: not changed. The REGRESSION-FAIL gate is working as designed (refuses forward emit when replay != hub backtest evidence). ET-05 is listed in the hub's price-identity quarantine (`docs/strategy_hub/price_identity_quarantine.json`, 2026-12-07), and the hub row n has since moved (hub dedupe note now shows ET-05 n=407), so the mismatch is data drift in the hub row, not a tracker bug. Needs a hub/panel re-baseline, not a code change. No `tests/*etf_forward*` test exists.
3. `scripts/healthcheck_news_videos.py`: does not exist on origin/main (only `scripts/validate_news_videos.py`, which uses oEmbed with channel-based `embed/live_stream?channel=` URLs, not static watch URLs). Nothing to fix.
5. `tools/smart_money_tracker.py`: does not exist on origin/main (`smart_money/scanner.py` and `alpha_engine/arkham_smart_money.py` contain no sec.gov URLs). Nothing to fix.

## Verification
py_compile, yaml.safe_load, silent_continue_on_error --verify, and pytest lint gate / action pin baseline: see commit report.

Results: py_compile OK; yaml.safe_load OK; pytest lint gate + action pin baseline 22 passed; silent_continue_on_error --verify exits 1 with 235 findings identically on clean origin/main (pre-existing, none in alpha-engine-daily-picks.yml; also needs PYTHONUTF8=1 on Windows cp1252).
