# FUP-10 — asset-class routing: replace the equity allowlist with a positive venue test

**Date:** 2026-12-01
**File:** `audit_trail/universal_pick_resolver.py`
**Branch:** `fix/asset-class-routing`
**Workqueue item:** cross-cutting #20 ("delete `_EQUITY_ETF_TICKERS` once the registry exists"), unblocked early because the defect is actively losing resolutions.

## What was broken

Routing between the crypto venue (Binance/Bybit) and the stock venue (yfinance) was
decided by one boolean:

```python
_YFINANCE_SUFFIXES = {"=F", "=X"}
_EQUITY_ETF_TICKERS = { ...64 hardcoded tickers... }

def _is_non_crypto_symbol(sym):
    if any(sym.endswith(s) for s in _YFINANCE_SUFFIXES):
        return True
    base = sym.replace("=F", "").replace("=X", "")
    return base in _EQUITY_ETF_TICKERS
```

The default was **crypto**. Any equity, ETF, bond or spot-FX name that was not one
of those 64 tickers fell through to `_fetch_binance_klines_ohlcv()`, where it could
never resolve. The failure raised inside the OHLC pre-fetch loop and was caught by
`log.debug(...)` — so the only visible symptom was picks that silently never
resolved, with no WARNING anywhere.

## Measurement (not estimated — measured)

Read-only census over all 97 live `SYSTEM_SOURCES` payloads, 5,286 pick rows,
comparing the current decision against an asset-class-aware decision derived from
each row's own `asset_class` plus symbol shape:

| Bucket | Rows | Distinct symbols |
|---|---|---|
| Correct | 4,622 | — |
| **Misrouted to Binance** | **646** | **46** |
| Malformed (unroutable until normalised) | 7 | 6 |
| Total | 5,286 | |

**12.22% of the corpus was misrouted.** Breakdown of the 646:

- **329 rows** spot-FX / currency-ETF proxies: `UUP` 74, `FXA` 63, `FXC` 56,
  `FXY` 26, `FXF` 26, `CEW` 25, `FXE` 24, `UDN` 19, `FXB` 16.
- **95 rows** hyphenated fiat pairs carrying no `asset_class`: `GBP-USD` 26,
  `EUR-USD` 23, `USD-JPY` 18, `AUD-USD` 15, `USD-CHF` 13.
- **~200 rows** ordinary US equities absent from the allowlist: `LIN` 42,
  `ADBE` 30, `ACN` 21, `COST` 21, `AVGO` 19, `CRM` 17, `TMO` 5, `MCD` 5, plus
  penny/equity names (`PATH`, `DNA`, `JOBY`, `CRIS`, `JAGX`, `SKLZ`, `ATER`,
  `WKHS`, `WKSP`, `ANY`, `EBON`, `CTRM`, `GREE`, `BNGO`).
- **1 row** bond ETF `SHY`.
- **4 rows** prediction-market instruments (`KXCPI-26NOV`, `KXFEDDECISION-26DEC`,
  `KXGDP-27JAN28`, `WILL-CHINAS-...`) that belong to neither venue.

## What changed

Routing is now a positive venue decision, `_resolve_venue(symbol, asset_class)`,
resolved in fixed priority order:

1. `=F` / `=X` suffix → `YFINANCE`
2. crypto shape (`*USDT`, `*BUSD`, `*USDC`, `*FDUSD`, `*TUSD`, `*DAI`, `*USD`
   with a non-fiat base) → `CRYPTO`
3. six fiat letters in two halves (`GBP-USD`, `EURUSD`, `USD/JPY`) → `YFINANCE`
4. `asset_class` = prediction market → `PREDICTION_MARKET` (no OHLC venue)
5. `asset_class` ∈ {STOCK, EQUITY, PENNY_STOCK, ETF, BOND, COMMODITY, FOREX,
   FUTURES, INDEX, …} → `YFINANCE`
6. curated fallback ticker (asset-class-less rows only) → `YFINANCE`
7. otherwise → `UNROUTABLE` — **sent to no venue rather than guessed as crypto**

Two invariants now hold and are pinned by tests:

- **INVARIANT 1** a crypto-shaped symbol never reaches a stock venue
- **INVARIANT 2** a non-crypto-shaped symbol never reaches a crypto venue

### Deliberate exception: shape outranks the `asset_class` label

13 measured rows are genuine equities tagged `asset_class="CRYPTO"` because they
are crypto-*adjacent trades*: `COIN` 4, `RIOT` 3, `TSLA` 3, `AMC` 2, `MSTR` 1.
None is listed on Binance; all resolve on a stock venue. So step 2 runs before
step 5, and `_resolve_venue("COIN", "CRYPTO") == YFINANCE`. This is asserted
explicitly so a future refactor cannot "fix" it back.

## Secondary fixes in the same path

- The yfinance hand-off now sends the **normalised** symbol
  (`_normalize_symbol`) instead of the raw one, so `GBP-USD` reaches
  `_fetch_yfinance_prices` as a yfinance-legal ticker rather than being handed
  over verbatim.
- The OHLC pre-fetch loop no longer builds `set[tuple[str, bool]]` with a
  per-row boolean; it builds `dict[str, str]` (symbol → venue). This removes a
  latent bug where the *same* symbol seen under two different `asset_class`
  labels produced two conflicting entries in the set.
- Unresolved symbols are now reported: `log.warning("yfinance resolved N/M
  non-crypto symbols; K unresolved: [...]")` and the existing
  `_symbol_failure_summary()` still runs. Previously a non-crypto fetch that
  returned nothing was silent (`log.debug`).

## Verification

- `python3 -c "import py_compile; py_compile.compile(..., doraise=True)"` → OK.
- `pytest tests/test_universal_pick_resolver_venue_routing.py -q` → **89 passed**.
- The test file includes a corpus-level regression guard,
  `test_every_measured_misroute_is_now_corrected`, which replays all 39 distinct
  measured misroutes and fails if any still resolves to a crypto venue.
- Spot checks: `LIN`/`STOCKS`→YFINANCE, `GBP-USD`→YFINANCE, `UUP`/`FOREX`→
  YFINANCE, `SHY`/`BOND`→YFINANCE, `BTCUSDT`/`CRYPTO`→CRYPTO,
  `COIN`/`CRYPTO`→YFINANCE, `KXCPI-26NOV`/`PREDICTION_MARKET`→PREDICTION_MARKET,
  `"Montreal Canadiens vs Buffalo Sabres"`→UNROUTABLE.

## Not claimed

- This does **not** resolve any pick. It makes picks *reachable* by the correct
  venue. Whether they then resolve depends on live price availability.
- `_FALLBACK_NON_CRYPTO_TICKERS` still exists for the ~1% of rows that carry no
  `asset_class`. It is a fallback, not the decision mechanism. Deleting it is
  cross-cutting item #14/#16 (build the canonical symbol registry first).
- No merges, no live capital, no pick promotion.
