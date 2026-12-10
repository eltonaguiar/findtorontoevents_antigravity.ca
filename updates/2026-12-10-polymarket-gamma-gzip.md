# Polymarket Gamma returns 406 to any client that does not accept gzip

**Date:** 2026-12-10

## Symptom

`alpha-engine-live` runs green, but every run logs:

```
[pm-sync] HTTP error: HTTP Error 406: Not Acceptable
[alpha_engine.sports_edge_finder] No odds rows from DB; edges empty.
```

Confirmed in three consecutive runs (`48472928005` 04:34Z, 02:35Z, 00:52Z). The polymarket sports
sync therefore produced **zero** signals every hour.

## Root cause (reproduced outside CI)

`alpha_engine/sports_prediction_market_sync.py` requests:

```
https://gamma-api.polymarket.com/events?active=true&closed=false&limit=500&offset=0&order=liquidity&ascending=false
```

Polymarket answers **HTTP 406** with:

```json
{"error":"gzip_required","hint":"send the header Accept-Encoding: gzip. /events and /events/keyset pages with limit above 50 are served compressed only."}
```

Limit sweep from a local machine: `limit=1/5/50` → 200, `limit=100/200/300/500` → 406. So the
failure is the *query*, not the runner IP — and `urllib.request` sends `Accept-Encoding: identity`
by default and cannot decompress anyway.

## Change

`_http_get_json()` now:

- sends `Accept-Encoding: gzip`
- decompresses the body when `Content-Encoding: gzip`
- also catches `OSError` so a corrupt gzip body degrades like any other network error

## Verification — the real functions, live API

```
_http_get_json(<the exact URL>)            -> 100 events            (was: None / HTTP 406)
fetch_polymarket_sports_signals(limit=500) -> 44 sports signals     (was: 0)
```

Sample signals produced: Counter-Strike (G2 vs NIP), NFL (Vikings vs Patriots), NHL champion market.

## Noted, not fixed here

The generated `question` strings are truncated — `"Will [ beat G2?"` — so the team-name substitution
drops the first team. Separate cosmetic defect in `_build_signal`; filed as an observation rather than
widening this change.
