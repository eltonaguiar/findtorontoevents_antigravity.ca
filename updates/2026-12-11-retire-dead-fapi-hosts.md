# 2026-12-11 - two of the three Binance futures "failovers" are not API hosts

## What was measured

`alpha_engine/funding_rate_arb.py` carried three futures bases:

```python
FAPI_BASES = ["https://fapi.binance.com", "https://fapi1.binance.com", "https://fapi2.binance.com"]
```

Querying `/fapi/v1/premiumIndex?symbol=BTCUSDT` on each, 2026-12-11:

| host | status | content-type | body |
|---|---|---|---|
| `fapi.binance.com` | **200** | `application/json` | `{"symbol":"BTCUSDT","markPrice":"46892.19...","lastFundingRate":...}` |
| `fapi1.binance.com` | **202** | `text/html; charset=UTF-8` | empty |
| `fapi2.binance.com` | **202** | `text/html; charset=UTF-8` | empty |

`202` + `text/html` + empty body is a catch-all, not the USD-M futures API. Also relevant: the code only `continue`s on
`451`/`403`, so a `202` passes `raise_for_status()`, then `resp.json()` throws, and the exception is caught and logged as a
failed base. It failed safely, but it cost a request every scan and made "all Binance sources failed" ambiguous - two of the
three "sources" were never sources.

## What changed

```python
# Only the documented USD-M futures base. fapi1/fapi2 were carried as extra
# failovers but are not documented hosts: measured 2026-12-11 they answer
#     HTTP 202, content-type: text/html, empty body
FAPI_BASES = ["https://fapi.binance.com"]
```

The Bybit fallback stays exactly as it was - it is real, and it is attributed in the log line (`premiumIndex fallback: Bybit
<base> (N rows)`), which is the correct way to keep a cross-exchange substitute honest.

## Verified

```
$ python -c "... f._fetch_premium_index(requests.Session()) ..."
rows 968
sample {'symbol': 'IDUSDT', 'markPrice': '0.01808500', 'lastFundingRate': '0.00005000'}
```

968 rows with a populated `lastFundingRate` from the single documented base, so the two retired hosts contributed nothing.

Spot is untouched and was checked separately - `api.binance.com`, `api1.binance.com` and `data-api.binance.vision` all answer
`200 application/json` to `/api/v3/klines`, so `SPOT_BASES` stays at three entries.

## Not done
Whether to keep Binance in the chain at all from US-hosted runners is a separate question: `fapi.binance.com` answered 200
from a Canadian workstation, and the code comments record `451`/`403` from GitHub runners. That is the same egress question as
the price-fetch defect and is not settled by this change.
