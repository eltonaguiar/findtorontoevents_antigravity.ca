# 2026-12-10 - alpha-engine-fast false success

## What was broken

Run 48523286219 (ALPHA ENGINE FAST) concluded **SUCCESS** while its log
contained:

- `##[error]All premiumIndex endpoints failed (Binance fapi + Bybit)`
  (funding_rate_arb.py `_fetch_premium_index`)
- 26 distinct swallowed strategy exceptions, e.g. `[pca_factor_rotation] ERROR: 'close'`

`scanner.run_strategies()` caught every strategy exception and printed it, but
never counted them; `funding_rate_arb` set a `FETCH_FAILED` global that nothing
read; and `production_scanner.main()` always returned 0. The workflow step runs
`python alpha_engine/production_scanner.py` with no `|| true`, so the exit code
was the only thing that could have caught it.

## What changed

- New `alpha_engine/scan_health.py`: a process-wide registry (stored on a `sys`
  attribute so the dual top-level / package-qualified imports share one state)
  for strategy failures, attempted strategies, and total data outages.
- `scanner.run_strategies()` records every strategy exception and prints **one**
  summary annotation: `::error::N of M strategies failed: ...`.
- `funding_rate_arb._fetch_premium_index()` records a data outage when every
  Binance fapi + Bybit endpoint failed (in addition to the existing message).
- `forward_validator` records an outage when no market data was fetched.
- `production_scanner` gains `_enforce_scan_health_exit()` and exits 1 when a
  total data outage occurred, or when a majority of attempted strategies failed.
  Isolated strategy errors stay non-fatal (annotated only).

## Verification

- `python3 -m py_compile` on every changed file.
- `tests/test_scan_health_honest_exit.py` covers: clean run exits 0, outage exits
  1, partial failures annotate but stay green, majority failure exits 1, state is
  shared across import aliases, premiumIndex total outage is recorded, and the
  production guard returns 0/1 correctly.
- Existing scanner/alpha_engine test selection re-run in the branch.
