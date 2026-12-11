# Both forward trackers died on a 2023 yfinance pin

**Date:** 2026-12-10

## Failure

`EQ forward tracker (EQ-04/EQ-05)` (run 48482559083) and `ETF forward tracker (ET-02/03/04/05/07)`
(run 48482204900) failed today on the same step, `Replay rules, fill panel, emit forward observations`:

```
Failed to get ticker 'AAPL' reason: Expecting value: line 1 column 1 (char 0)
['AAPL']: Exception('%ticker%: No timezone found, symbol may be delisted')
yfinance returned no data for AAPL
##[error]Process completed with exit code 1.
```

## Root cause

Both workflows pinned **`yfinance==0.2.30`** (released 2023). That client can no longer complete a
handshake with Yahoo's current endpoints — the response body is empty, which surfaces as the JSON
decode error above rather than an HTTP error.

## Change

`.github/workflows/eq-forward-tracker.yml` and `.github/workflows/etf-forward-tracker.yml`:

```
yfinance==0.2.30  ->  yfinance>=0.2.54
```

Other workflows in this same repo already run `yfinance>=0.2.30` (installing 1.8.0) successfully —
`etf-trend-forward-month-end.yml` and `regime-detector.yml` both passed today — so 1.x is proven in
this CI.

## Verification — both trackers run end-to-end locally with yfinance 1.8.0

```
$ python tools/eq_forward_tracker.py --fetch --write        (rc 0)
  fetched AAPL: 11591 bars | MSFT: 10265 | NVDA: 7014 | SPY: 8524 | QQQ: 6982
  EQ-04: replay n=218 (hub 218) end=2026-11-25 OK
  EQ-05: replay n=405 (hub 405) end=2026-11-12 OK

$ python tools/etf_forward_tracker.py --fetch --write       (rc 0)
  fetched SPY: 8524 | QQQ: 6982 | IWM: 6674 | GLD: 5549 | TLT: 6131
  ET-02 n=753 | ET-03 n=113 | ET-04 n=273 | ET-05 n=407 | ET-07 n=405   all OK
```

Before the bump the same commands exited 1 with `yfinance returned no data`.

Both scripts already flatten the MultiIndex columns yfinance 1.x returns
(`if getattr(df.columns, "nlevels", 1) > 1: df.columns = [c[0] for c in df.columns]`), so no code
change was needed.
