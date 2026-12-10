# regime_detector: `float()` on a pandas Series disabled the whole macro overlay

**Date:** 2026-12-10

## Symptom

`worldclass-pipeline` runs green, but its scheduled run 48401342749 (2026-12-09T20:45Z) logs at runtime:

```
2026-12-09 20:46:40 [regime_detector] WARNING: VIX fetch failed: float() argument must be a
                                   string or a real number, not 'Series'
2026-12-09 20:46:40 [regime_detector] WARNING: Yield curve fetch failed: float() argument must
                                   be a string or a real number, not 'Series'
```

Both warnings are runtime output (they carry the module's own timestamp, not the echoed script), so the
VIX level, VIX regime and yield-curve spread were never populated — the macro overlay was silently
disabled on every run.

## Root cause

`scripts/regime_detector.py`:

```python
vix = yf.download('^VIX', ...)
current_vix = float(vix['Close'].iloc[-1])          # line 228
spread = float(tnx['Close'].iloc[-1]) - float(t2y['Close'].iloc[-1])   # line 257
```

yfinance ≥ 0.2.51 returns **MultiIndex (field, ticker) columns even for a single ticker**, so
`vix['Close']` is a one-column DataFrame and `.iloc[-1]` is a **Series**. `float(Series)` raises — and
the surrounding `except Exception` turned it into a warning.

(The `df['Close'].values.flatten()` calls elsewhere in the file are unaffected — `flatten()` collapses
the 2-D array.)

## Change

New `_close_series(df)` helper: take the ticker column when the frame carries MultiIndex columns, then
return a NaN-dropped Series. Applied at all three scalar extractions (VIX level, VIX SMA20, 10Y−2Y spread).

## Verification — the real helper against live yfinance

```
df.columns levels: 2
raw  df["Close"].iloc[-1]  ->  Series          # this is what raised
_close_series(df)          ->  30 points, last = 20.73

10Y: 4.937   2Y: 4.85   spread: 0.087          # both legs extracted, float arithmetic OK
```

`py_compile` clean.
