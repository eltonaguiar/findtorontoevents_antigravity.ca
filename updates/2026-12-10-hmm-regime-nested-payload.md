# The HMM regime has never been written: the API wanted a nested object

**Date:** 2026-12-10

## Symptom

`worldclass-intelligence` runs green and logs, at runtime, on every run:

```
2026-12-10 05:51:44 [utils] ERROR: POST ingest_regime: Error - Missing market data
2026-12-10 05:51:54 [utils] ERROR: POST update_position_sizing: Error - Missing sizing data
```

## What the endpoint actually wants

Probed the live API. A **flat** payload - exactly what `scripts/hmm_regime.py` sent - is rejected:

```
POST regime.php?action=ingest_regime
{"date": "...", "hmm_regime": "risk_on", "hmm_confidence": 0.55, "vix_level": 15.0, "created_at": "..."}
-> HTTP 400 {"ok":false,"error":"Missing market data"}
```

`GET action=get_regime` reveals the shape it serves and expects back:

```json
{"regime": {"market": {"hmm_regime": "bull", "hmm_confidence": 0.8845, "hmm_persistence": 0.0086,
                       "hurst": 0.5894, "hurst_regime": "trending", "composite_score": 68,
                       "strategy_toggles": {...}},
            "macro": {"vix_level": null, "vix_regime": "normal", "macro_score": 60}}}
```

and posting that nested object works:

```
POST {"market": {...}}  ->  HTTP 200 {"ok":true,"regime":"bull","composite":68,"hurst":0.5894,...}
```

(The probe re-sent the **current live values**, so the successful write was a semantic no-op.)

Adding `source`, `computed_at` and `spy_return` to the flat payload did **not** fix it - the
`market` object is the requirement. That also explains `update_position_sizing: Missing sizing
data` in the same run: the same family of contract mismatch.

## Change

`insert_regime()` now:

1. reads the current regime with `call_api('get_regime')`
2. merges `hmm_regime` / `hmm_confidence` into the existing `market` dict and `vix_level` into `macro`
3. posts `{"market": ..., "macro": ..., "source": "hmm_regime", "computed_at": ..., "spy_return": ...}`

Merging matters: posting only the two fields we know would blank `hurst`, `composite_score` and
`strategy_toggles`, which drive live position sizing. `spy_ret` was computed and passed into this
function but never sent - it is now transmitted. `None` VIX does not erase the existing level.

## Verification

`tests/test_hmm_regime_ingest_payload.py` - 3 tests:
- payload is nested, flat keys gone, our values land in `market`/`macro`, and `hurst`,
  `composite_score`, `strategy_toggles`, `macro_score` are preserved; `spy_return` and `source` present
- a failed `get_regime` still posts a `market` object instead of a flat payload
- `vix_level=None` keeps the key rather than dropping it

All pass; `py_compile` clean.

## Still open

`update_position_sizing: Missing sizing data` is the same class of bug in a different script and is
**not** fixed here - it needs its own contract probe rather than an assumption that it matches this one.
