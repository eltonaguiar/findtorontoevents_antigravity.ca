# Class benchmark panels

Copies of the daily close series each asset class is judged against.
`data/cache/` is gitignored, so these copies are what makes a published
verdict re-derivable from the repository.

Recompute one row:

```
p0 = close[first date in the row's benchmark window]
p1 = close[last  date in the row's benchmark window]
years = (last - first).days / 365.25
bench_ann_pct = ((p1 / p0) ** (1 / years) - 1) * 100
verdict = IS_BENCHMARK  if the row id starts with BH-
          BEATS_BENCHMARK if strat_ann_pct >= bench_ann_pct
          LAGS_BENCHMARK  otherwise
```

`class_benchmarks` in `strategies_hub.json` names the file, the coverage
window and the windows the class's rows used. Classes with no buy-and-hold
series (OPTIONS) are absent here and publish a suppressed verdict.

`strategies.json -> class_performance[<CLASS>].benchmark` repeats each class's
identity (`series`, `label`) together with `ann_pct` — this panel's own
annualised return over `ann_window` — and the verdict/suppression counts, so the
summary answers "what is BOND measured against?" with no other file open. The
series and label there are read from `tools/class_benchmarks.json`, the same map
this directory is generated from.

| class | series | panel |
|---|---|---|
| BOND | TLT | TLT_1d.csv |
| COMMODITY | GLD | GLD_1d.csv |
| CRYPTO | BTC-USD | BTC-USD_1d.csv |
| EQUITY | SPY | SPY_1d.csv |
| ETF | SPY | SPY_1d.csv |
| FOREX | EURUSD=X | EURUSD_X_1d.csv |
| FUTURES | ES=F | ES_F_1d.csv |
| MEMECOIN | BTC-USD | BTC-USD_1d.csv |
| PENNY | IWC | IWC_1d.csv |
