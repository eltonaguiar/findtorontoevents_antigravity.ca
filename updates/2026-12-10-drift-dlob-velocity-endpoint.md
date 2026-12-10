# Drift DLOB moved to Velocity — the source is restored, not retired

**Date:** 2026-12-10 · closes #1947

## What the docs say

`docs.drift.trade` now redirects to `docs.velocity.exchange`: Drift rebranded to **Velocity**. The
order-book page documents the same endpoint set at a new host:

```
GET https://dlob.velocity.exchange/l2?marketName=SOL-PERP&depth=10
GET /batchL2, /batchL2Cache, /l3, /topMakers, /priorityFees, /health ...
```

and explicitly keeps the older parameter style — *"Alternatively, pass `marketIndex` and `marketType`
(`perp`/`spot`) directly"* — which is exactly what `drift_scraper.py` already sends.

## Verified live before changing anything

| check | result |
|---|---|
| `dlob.velocity.exchange` DNS | 18.67.17.18 |
| `/health` | HTTP 200, body `OK` |
| `/l2?marketIndex=0&marketType=perp` | **HTTP 200 in 0.13 s**, bids + asks present |
| `/l3?marketIndex=0&marketType=perp` | HTTP 200, entries carry `maker` + `orderId` |
| `/topMakers?marketIndex=0&marketType=perp&side=bid&limit=5` | HTTP 200, maker pubkeys |

## Change

`DLOB_BASE` → `https://dlob.velocity.exchange`; docstring corrected (it still claimed the old host was
"VERIFIED WORKING 2026-03-19"). No other code changed — the request shapes were already right, which is
why the DNS guard added in #1946 matters: it would have caught this in one line instead of ten.

## Verification through the module's own functions

```
get_l2_orderbook(0)          -> 100 bids / 100 asks
get_top_makers(0, 'bid', 5)  -> 2 makers (F2KmCGy8S7b3…)
dlob_unavailable_reason()    -> None
```

`tests/test_drift_dlob_unavailable.py` still passes (2 tests) — the guard remains, and now it will only
fire if the **new** host ever disappears.
