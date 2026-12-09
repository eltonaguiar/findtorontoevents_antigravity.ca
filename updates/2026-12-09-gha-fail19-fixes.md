# 2026-12-09 GHA scheduled-FAIL sweep: defect fixes

Scope: the 18 scheduled `FAIL` workflows from the 2026-12-09 GHACTIONS sweep.
Many of the cited "module_not_found" lines were echoes of fix *comments* in the
workflow `run:` script (already fixed on main); the real defects fixed here:

| Workflow | Log evidence | Fix |
|---|---|---|
| ab_analysis | `pymysql.err.OperationalError: (1054, "Unknown column 'asset_class' in 'field list'")` in `audit_trail/zero_pnl_detector.py:92` | select `category AS asset_class` (trading_picks has `category`) |
| worldclass-intelligence | `ModuleNotFoundError: No module named 'mysql'` (`scripts/onchain_analytics.py:7`) | install `mysql-connector-python web3` in the step (same as worldclass-pipeline); drop its silent-baseline entry |
| meme-scanner-v2 | `TypeError: '>=' not supported between 'NoneType' and 'int'` (`scripts/meme_scanner_monitor.py:217`) | `signals_7d`/`win_rate` use `or 0` |
| backfill | `AttributeError: 'str' object has no attribute 'get'` (`audit_trail/backfill_missing_sources.py:221`) | tolerate string `strategy_dna` |
| audit3-ledger | `HTTP Error 404 ... Quote not found for symbol: XAGUSD=F` / `XPDUSD=F` | `tools/backfill_daily_ohlcv.py` maps spot metals to GC/SI/PL/PA `=F` roots |
| audit-dashboard (verify list) | `No module named 'yfinance'` in combined_confidence step | `pip install yfinance` before the prediction-market step |

Not fixed here (see `C:\Users\zerou\diag\gha_fail19_review.md`): fx-cost-overlap
(`tools/fx_meanrev_research.py` exists only on research branches), worldclass-pipeline
MySQL `Access denied` from runner IPs, ai-model-portfolios-daily stooq 404 on delisted tickers.
