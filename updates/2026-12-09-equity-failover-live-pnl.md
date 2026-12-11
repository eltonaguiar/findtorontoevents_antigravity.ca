# Equity/ETF price failover in live_pnl_tracker — 2026-12-09

## What was broken

`qa-market-validation` (hourly) kept failing loud on critical
`PRICE_DIVERGENCE`/`STALE` flags for EQUITY and ETF picks (15:12Z run:
EQUITY stale=19 demoted=6, ETF stale=28; `tools/qa_ledger.py` exits 1 by
design on criticals). Root cause: the snapshot producer
`tools/live_pnl_tracker.py::fetch_price()` relied **exclusively on
yfinance** for equity/ETF asset classes, and yfinance intermittently
returns None/0 or a `previousClose`-stale tick on GitHub Actions
ubuntu runners. The multi-source chain already existed in
`alpha_engine/equity_price_failover.py` (`fetch_quote()`, 7 adapters,
Stooq first/no-auth, Finnhub/Tiingo/TwelveData/AlphaVantage/FMP, yfinance
last) but the tracker never called it for equities — while FOREX already
cross-checked `forex_price_failover` since 2026-11-21.

## What changed

`tools/live_pnl_tracker.py::fetch_price()` only:

- For `EQUITY`/`ETF`/`STOCK`/`STOCKS`, fetch `equity_price_failover.fetch_quote(sym, use_cache=False)`.
- Bounded cross-check mirroring the in-file FOREX precedent:
  yfinance missing/zero → failover prices (source `equity_failover:<adapter>`);
  drift ≤0.25% → keep yfinance; drift 0.25–5% → failover wins (staleness);
  drift >5% → keep yfinance and log (implausible/mapping error is left for
  QA's MISMATCH check, never silently published).
- No new API keys required (Stooq is keyless; other adapters use existing
  env vars when present). CRYPTO, FOREX, COMMODITY, BOND paths untouched.

## Verification

- New regression tests `tests/test_live_pnl_equity_failover.py` (6 tests,
  mirroring `tests/test_live_pnl_fx_drift.py` semantics): failover prices
  when yfinance returns nothing; staleness-sized gap switches feeds;
  agreeing feeds stay on yfinance; implausible gap keeps yfinance; ETF
  uses the same path; both-feeds-fail returns `(None, reason)`.
- Local run (this machine): `py_compile` clean; pytest
  `test_live_pnl_equity_failover.py + test_live_pnl_fx_drift.py +
  test_live_pnl_tracker.py + test_equity_price_failover.py` —
  **67 passed** (plugin autoload disabled locally due to an unrelated
  seleniumbase `--browser` arg conflict).
- Post-merge proof: next hourly `picks-now-live-pnl` + `qa-market-validation`
  scheduled runs should show EQUITY/ETF stale counts collapsing; watch
  `audit_dashboard/data/picks_now_live_pnl.json` price sources for
  `equity_failover:*` entries on GHA runs.

Scope/peer-review note: mapping + verdict (IMPLEMENT-NOW-CLEAN) done by a
dispatched peer-review subagent (freellmapi/auto:reliable) on 2026-12-09;
main agent implemented + tested. COMS: notes/subq-savant-peer-review-results-2026-12-09.
