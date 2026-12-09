# GHA scheduled silent defects, wave 3 (2026-12-08)

## Broken
- **prediction-quality-tracker**: `strong_signals.json` is absent in the checkout; `_load_json` logged a FileNotFoundError WARNING every run.
- **dashboard-pick-trader**: `audit_trail/data/dashboard_payload.json` is gitignored (~57MB) and was never fetched, so every 15-min run did "Could not load" and exited 0 with no trading.
- **forward-signal-scanner**: `LeapMomentumBreakoutStrategy` registry points at a file that never existed; other loaders crashed with `'NoneType' object has no attribute '__dict__'` (module not registered in `sys.modules` before `exec_module`, breaking `@dataclass`).
- **feature-signals-hourly**: Binance fapi (all 3 hosts) is geo-blocked on runners; `funding_rate_arb` printed "No data retrieved" and the job stayed green with no signal.
- **top-gainers-scan**: delisted ZOM, VERB, MULN, IDEX caused yfinance 404s.

## Changed
- `alpha_engine/prediction_quality_tracker.py`: absent file logs `[SKIP] ... not present` at INFO.
- `alpha_engine/dashboard_pick_trader.py` + workflow: new curl step fetches the payload from production; absent optional files print `[SKIP]`; missing payload is `::error::` + exit 1.
- `incubator/backtest_team/forward_signal_scanner.py`: register module in `sys.modules` before exec (pop on failure); missing file is a `[SKIP] stale registry entry`.
- `alpha_engine/funding_rate_arb.py`: Bybit linear tickers fallback normalised to premiumIndex shape; `FETCH_FAILED` flag.
- `tools/feature_signals/orchestrator.py`: funding sleeve reports `_error` when all sources fail, `::warning::` per failed sleeve, exit 1 if zero picks and errors.
- `STOCKS/scanners/delisted_symbols.py`: added ZOM, VERB, MULN, IDEX (scanner already filters via `filter_delisted`).

## Verified
- `py_compile` on all edited .py; `yaml.safe_load` on the edited workflow.
- `filter_delisted` drops the 4 tickers; `_load_json` on a missing file returns the default quietly; the missing Leap file loader returns None with `[SKIP]`.
- Not verified: live Bybit fallback from a GitHub runner (needs a real run); the Bybit host may also be geo-blocked.
