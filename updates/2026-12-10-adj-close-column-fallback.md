# Two worldclass modules were silently dead on yfinance's `Adj Close` removal

**Date:** 2026-12-10

## Evidence

The daily World-Class Intelligence pipeline (worldclass-intelligence.yml) runs **green**, but
its latest scheduled run (48292246878, 2026-12-09T11:31Z) contains:

```
[portfolio_optimizer] WARNING:   Failed to fetch returns: 'Adj Close'
[portfolio_optimizer] ERROR: Cannot fetch historical returns
[transfer_entropy] ERROR: Data fetch failed: 'Adj Close'
```

Both modules returned empty results and the workflow still reported success.

## Root cause

yfinance >= 0.2.51 defaults to `auto_adjust=True`, so `yf.download(...)` carries **`Close` and
no `Adj Close` column**. Both files asked for it unconditionally:

`scripts/portfolio_optimizer.py`
```python
if isinstance(data.columns, pd.MultiIndex):
    prices = data['Adj Close']      # KeyError
```

`scripts/transfer_entropy_analyzer.py`
```python
if isinstance(data.columns, pd.MultiIndex):
    prices = data['Adj Close']      # KeyError
```

The `except Exception` around each block logged a warning and returned `None` / `{}`, so the
failure was invisible in the run status.

## Change

Both now prefer `Adj Close` when it exists and fall back to `Close` — the pattern already used
elsewhere in this repo (`alpha_engine/cross_asset_features.py:132`,
`bond_proactive_yieldtrend.py:51`):

```python
fields = data.columns.get_level_values(0) if isinstance(data.columns, pd.MultiIndex) else data.columns
price_field = 'Adj Close' if 'Adj Close' in fields else 'Close'
```

## Verification (real functions, stubbed feed — not a simulation of the fix)

`yf.download` was replaced with a stub returning genuine yfinance-shaped frames and the real
functions were called:

```
portfolio_optimizer.fetch_historical_returns(["AAA","BBB"])
  Close-only frame (yfinance >= 0.2.51):  2 tickers x 119 rows      (was: None)
  legacy frame with Adj Close:            2 tickers x 119 rows

transfer_entropy_analyzer.run_transfer_entropy()
  Close-only frame: Tickers analyzed: 15 / Pairs computed: 210 /
                    LEADERS ^VIX, NVDA, UUP, IWM, AMZN            (was: {})
```

`py_compile` clean on both files.

## Still broken in the same run (not fixed here)

`mysql.connector.errors.ProgrammingError: 1045 (28000): Access denied for user
'ejaguiar1_stocks'@'172.208.152.192'` (twice), and `POST ingest_regime: Missing market data`.
Those are credential/grant and data-availability problems — no code change can fix them.
