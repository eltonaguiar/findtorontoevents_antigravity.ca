# Estate-wide volatility-model identity audit

**Date:** 2026-12-01
**Tool:** `tools/research/vol_identity_estate.py`
**Report:** `research/VOL_IDENTITY_ESTATE_2026-12-01.md` (+ `.json`)
**Tests:** `tests/test_vol_identity_estate.py`

## What was broken

Nothing crashed. The problem was that the estate carried nine volatility
forecasters and no evidence that any of them forecast anything. H-266 had
already been retracted twice (a `shift(+h)` label that was a nowcast, then a
target solvable by window-rollover arithmetic), and the HAR-3 overlay behind the
vol overlay had been shown to be 94.5% today's realised vol. The remaining seven
had never been tested, and each was still wired into sizing or gating.

## What was added

`tools/research/vol_identity_estate.py` applies one instrument to every vol
model in the repo:

```
fc_t ~ 1 + b_known * RV(t-19..t) + b_fwd * RV(t+1..t+20)
nowcast_share = b_known / (b_known + b_fwd)
```

Two design points matter more than the numbers:

1. **Disjoint windows.** The original HAR test regressed on `rv20[t]` vs
   `rv20[t+1]`, which share 19 of 20 returns. The split is real but the standard
   errors are meaningless, and for one-day models the test is actively
   misleading: `rv20[t+1]` is 95% already-observed data, so a trailing-vol
   smoother scores `b_next = +0.54` and looks like a forecast. Against the
   disjoint forward window the same model scores 0.895 nowcast.
2. **Calibration at both ends.** `trailing_rv20` must score 1.000 and
   `oracle_forward_rv` (the forward vol itself) must score 0.000. The report
   computes this pass/fail itself rather than asserting it.

Every model is called through its own implementation. Models living inside a
function body or a script with import-time side effects have their source text
extracted with `ast` and executed, so the code under test is the code in the
repo. Deviations are named in each row's `note`.

## Two bugs found while building the harness

- **Positional misalignment in the HAR transcription.** `vol` is `dropna`'d and
  therefore 19 rows shorter than the price series; assigning `out.iloc[i]` put
  every forecast 19 bars before the data it was computed from, giving it
  look-ahead. It showed up as `R² = 1.000` with `b_fwd = +1.02` — a model that
  appeared clairvoyant. Fixed by assigning with `.loc[hist_idx[i]]`. The
  regression test `test_har3_does_not_read_the_future` now scrambles future
  prices and asserts earlier forecasts are unchanged.
- **BLAS thread contention.** On this 20-core box a 750-row HGB fit took 6.2s;
  with `OMP_NUM_THREADS=1` it takes 0.032s — a 200× slowdown from thread
  thrash on tiny arrays. The env vars are now set before numpy/sklearn are
  imported (setting them afterwards has no effect).

## Result

| model | nowcast share | verdict |
|---|---|---|
| `har3_rv20` | 0.997 | NOWCAST |
| `h272_hgb_level` | 0.989 | NOWCAST |
| `garch_proxy_ema30` | 0.945 | NOWCAST |
| `ewma20_fallback` | 0.941 | NOWCAST |
| `garch_mle` | 0.938 | NOWCAST |
| `h266_rf_direction` | 0.925 | NOWCAST |
| `incubator_garch60` | 0.901 | NOWCAST |
| `garch_fixed_series` | 0.894 | NOWCAST |
| `garch_sigma_30` | 0.835 | MOSTLY_NOWCAST |

**Every volatility model in the estate is at least 83% trailing information.**
None forecasts. The forward component is small but often significant, so the
honest phrasing is "90–99% nowcast with a thin forward edge", not "no forward
information".

Side findings:

- `arch` is not installed in this environment, so
  `risk_management/crypto_vol_forecaster.py` never runs its GARCH branch — the
  live crypto vol forecaster is the EWMA fallback.
- `alpha_engine/garch_volatility.py::forecast()` returns daily percent, not the
  annualised percent its docstring claims.
- `tools/ml_vol_level_forecast.py`'s feature filter (`startswith("rv")`) admits
  `rv20_today_bps`, the unshifted series its target is built from, so today's
  realised vol is literally an input.

## Verification

```
python3 tools/research/vol_identity_estate.py --step 10   # regenerates report
python3 -m pytest tests/test_vol_identity_estate.py -q
```

- Calibration: `trailing_rv20` scores b_known +1.0000 / b_fwd +0.0000, and
  `oracle_forward_rv` scores −0.0000 / +1.0000 → PASS at both ends.
- HAR transcription reproduces the published result: at step 5, n=951,
  `b_same=+0.9425`, `b_next=+0.0544` vs published `+0.9449`/`+0.0546` (drift is
  one extra day of data).
- Crypto panel replicates the conclusion on BTCUSDT daily.
