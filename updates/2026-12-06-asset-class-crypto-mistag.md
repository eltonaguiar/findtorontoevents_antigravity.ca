# asset_class='CRYPTO' mislabelling — producer fix, label repair, OHLCV backfill

**Date:** 2026-12-06
**Scope:** `audit_trail/backfill_local_sources.py`, `tools/repair_crypto_mistag_asset_class.py` (new),
`tools/refresh_crypto_ohlcv.py`, live MySQL `ejaguiar1_stocks`
**Related:** issue #1389, PR #1518 (intrabar lane starvation), PR #1516 (asset-class label normalization)

---

## 1. What was broken

`audit_trail/backfill_local_sources.py::derive_asset_class()` honoured an upstream
`asset_class` label verbatim:

```python
if row_asset_class is not None:
    rac = str(row_asset_class).strip().upper()
    if rac not in _UNKNOWN_TOKENS:
        return rac          # <- CRYPTO on an ETF wins over the symbol
```

That is right for *non-crypto* labels (a strategy tagging IEF as "bond" and one
tagging it "etf" are both describing a real bond ETF). It is wrong for `CRYPTO`,
because "crypto" is the one label a symbol can *disprove*: `=F`, `=X`, a 6-char
fiat pair, a stablecoin suffix, or a known ETF/BOND ticker cannot be crypto.

So a buggy emitter stamping `CRYPTO` on GLD / VTI / SPY / SMH / IEF / TLT / ES=F /
NQ=F / ZW=F / NZDUSD=X / EUR-USD put those rows into the **CRYPTO book**, where
their PnL entered the crypto win-rate, PF and DSR. Mislabelled rows were still
being minted as recently as **2026-12-03** (`forex_zscore_200d_fade` / `NZDUSD=X`).

Live counts measured 2026-12-06 08:1xZ:

| book | column | rows labelled CRYPTO with a provably non-crypto symbol |
|---|---|---|
| `at_signal_outcomes` | `asset_class` | 103 |
| `trading_picks` | `category` | 361 |

(The much larger population of *bare* crypto tickers — `ADA`, `SOL`, `BTC` on
`ml_battleground_system_f_clawsofdoom`, 23,336 rows — is correct and untouched:
the canonical symbol classifier explicitly returns "unknown" for bare codes, so
their CRYPTO label is never vetoed.)

## 2. The fix

`derive_asset_class()` now asks the canonical classifier
(`alpha_engine.asset_class.asset_class_from_symbol` — the same source of truth
`audit_trail/dashboard_generator._derive_asset_class` uses) and applies a single,
narrow veto:

* label is `CRYPTO` **and** the symbol proves a different non-crypto class →
  trust the symbol, log the correction, return the symbol's class.
* any other upstream label → honoured exactly as before.
* no label → canonical symbol class first, then the existing legacy heuristics
  (memecoin set, bare-crypto set, forex bases) for the cases the classifier
  calls "unknown".

`asset_class_from_symbol` was chosen over `alpha_engine.config.detect_asset_class`
deliberately: `detect_asset_class` says **equity** for bare `ADA`/`SOL` and
**forex** for `ZZZZZZ`, so using it as the veto authority would have flipped real
crypto rows *out* of the CRYPTO book — the opposite failure.

Residual gap: symbols the canonical classifier has never heard of (`EWG`, `EWU`)
return "unknown" and keep their upstream label. Fixing those means extending
`ETF_SYMBOLS`, which is out of scope for this change.

## 3. Historical repair

New tool `tools/repair_crypto_mistag_asset_class.py` (dry-run by default,
`--apply` to write, `--book` to scope). It recomputes the label with the *same*
function the writer now uses and rewrites only rows where the symbol resolves to
a different non-UNKNOWN class. Both books, batched by 500 ids.

Applied 2026-12-06 08:2xZ — **464 corrections**:

| target | at_signal_outcomes | trading_picks |
|---|---|---|
| FOREX | 22 | 159 |
| FUTURES | 45 | 133 |
| ETF | 20 | 30 |
| EQUITY | 7 | 23 |
| BOND | 9 | 12 |
| COMMODITY | 0 | 4 |

Re-run reports `0 row(s) to move` for both books — idempotent.

## 4. OHLCV backfill for the starved lane

The intrabar resolver can only replay a pick if `crypto_ohlcv` / `stock_ohlcv`
hold 1h bars covering the pick's `[opened_at, opened_at + 168h]` window. Two
distinct gaps were measured against the 804 unresolved `at_signal_outcomes` rows:

**a. Symbol exists in neither table (the reported "57"; measured 72 symbols /
202 rows).** Fetched with the project's own refreshers:

* 66 crypto symbols → `refresh_crypto_ohlcv.py --execute --days 200` →
  61 success / 5 unavailable, **256,902 rows**
* 6 non-crypto symbols (`CHPT,PLUG,SNAP,SOUN,EWU,6J=F`) →
  `refresh_stock_ohlcv.py --execute --period 200d` → 6 success, **10,749 rows**
* result: 4 symbols / 9 rows still have no bars —
  `ARB11841-USD` + `ARB11841USDT` (malformed symbol, no such ticker),
  `EOS-USD` (EOS was renamed to Vaulta / `A` and delisted from Binance),
  `HNT-USD` (not listed on Binance; KuCoin failover returns nothing)

**b. Symbol present but coverage had ended (the bigger bucket).** 90 CRYPTO
symbols / 469 rows had bars that stopped at **2026-06-10** (`UUSDT`, `ERAUSDT`,
`PROMUSDT`, `THEUSDT`, `DODOUSDT`, …) because the hourly refresh only covers
`--top-symbols 150` plus a capped unresolved tail. Re-fetched with
`--days 200` (83 success / 7 delisted, **348,933 rows**) and 22 equity/ETF/futures
symbols with `--period 200d…730d` (**59,457 rows**).

**Measured effect on resolvability** (same query, before vs after):

| | before | after |
|---|---|---|
| unresolved rows with usable bars | 308 / 804 (38%) | **732 / 804 (91%)** |
| rows with no bars in window | 496 | 46 |
| bad TP/SL geometry | 26 | 26 |

The 46 remaining no-bar rows are the delisted/malformed symbols above plus a
handful of equity rows whose 168 h window falls in a market gap; they are now
stamped with `intrabar_skip_reason` and backed off 6 h by the #1518 change
instead of being re-selected every run forever.

`tools/refresh_crypto_ohlcv.py` gained a `--symbols` override (mirroring
`refresh_stock_ohlcv.py`) so this kind of one-off backfill no longer needs an
ad-hoc script.

## 5. Verification

* `python -m pytest tests/test_backfill_local_sources_asset_class.py
  tests/test_backfill_local_sources_batch.py tests/test_asset_class.py -q`
  → **129 passed**. New cases pin: CRYPTO tag corrected on ETF/BOND/FUTURES/
  FOREX/EQUITY symbols; genuine crypto (`BTCUSDT`, `ETH-USD`, `ADA-USD`) and bare
  codes (`ADA`, `SOL`) keep CRYPTO; non-crypto labels keep their existing
  precedence.
* `py_compile` clean on all three changed/new Python files.
* Repair tool: dry-run → apply (464) → dry-run (0) on live DB.
* Resolver replay (read-only) over all 804 unresolved rows, before/after the
  backfill: 308 → 732 resolvable (table above).
* Live spot counts after repair: `at_signal_outcomes` and `trading_picks` report
  0 rows matching "CRYPTO label + symbol disproves it".

## 6. Not done / follow-ups

* 26 `BAD_GEOMETRY` rows (TP/SL on the wrong side of entry) are still in the
  book; they are skipped, not repaired. Repairing geometry changes outcomes, so
  it needs its own decision.
* The `ARB11841-USD` symbol is a producer artifact (`ARB` + a numeric id). The
  emitter that mints it should be found and fixed.
* `ml_battleground_system_f_clawsofdoom` writes bare tickers (`ADA`, `SOL`) —
  correct as CRYPTO today, but fragile: any classifier change that starts
  guessing on bare 3-letter codes would silently move 23k rows.
