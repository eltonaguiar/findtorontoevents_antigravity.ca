# Six scripts were posting a regime payload the endpoint rejects

## The evidence

`worldclass-intelligence` run `48482282645` (`completed success`, 05:47Z):

```
2026-12-10 05:51:56 [utils] ERROR: POST ingest_regime: Error — Missing market data
2026-12-10 05:51:56 [transfer_entropy] WARNING: API post error: Missing market data
```

A green job containing a rejected write. The endpoint `regime.php?action=ingest_regime` requires the regime object it
serves back from `get_regime`:

```json
{"market": {"hmm_regime": ..., "hurst": ...}, "macro": {"vix_level": ...}}
```

and answers `HTTP 400 {"ok": false, "error": "Missing market data"}` to anything without `market`.

## Who sends the wrong shape

`grep -rn "ingest_regime" scripts/*.py` finds **eight** callers:

| caller | shape |
|---|---|
| `hmm_regime.py` | **fixed 2026-12-10** by a peer - reads the current regime, merges, posts nested |
| `congress_tracker.py`, `cusum_detector.py`, `finbert_sentiment.py`, `hyperparam_optimizer.py`, `options_flow.py`, `regime_detector.py`, `transfer_entropy_analyzer.py` | flat payload - rejected on every run |

Each of those runs reports success, because `post_to_api` logs an error and returns a dict; nothing checks `ok`.

`update_position_sizing` had the same class of defect, but a peer already resolved it correctly in `portfolio_optimizer.py`:
the endpoint needs a `sizing` **array of per-algorithm rows**, and per-ticker weights can never satisfy it, so that script
now says so instead of posting.

## Fix: normalise once, in `post_to_api`

```python
if action == 'ingest_regime' and isinstance(data, dict) and 'market' not in data:
    current = get_regime...            # merge, don't replace
    market = dict(current.get('market') or {}); macro = dict(current.get('macro') or {})
    for key, value in flat.items():
        if key in ('vix_level', 'vix'): macro['vix_level'] = value
        else: market[key] = value
    data = {'market': market, ...}
    logger.warning("POST ingest_regime received a flat payload; wrapped it ... - fix the caller ...")
```

Two deliberate choices:

- **Merge, not wrap.** The server *replaces* `market`, so a bare wrap would blank the fields a caller did not send -
  which is exactly why the peer's `hmm_regime` fix reads the current regime first. Sending only `{transfer_entropy: 0.42}`
  would otherwise wipe `hurst`, `composite_score`, `strategy_toggles`.
- **A warning, not a silent repair.** The caller is named in the log every time, so the flat callers stay visible instead
  of being quietly papered over.

## Verified with stubs

`requests` and `call_api` stubbed; the payload that would be posted is captured:

| input | posted |
|---|---|
| flat `{hmm_regime, hmm_confidence, vix_level}` with an existing regime | `{"market": {"composite_score": 68, "hmm_confidence": 0.88, "hmm_regime": "bull", "hurst": 0.59}, "macro": {"vix_level": 17.2}}` - existing market fields preserved, VIX routed to macro |
| already nested | passed through byte-identical |
| `get_regime` returns `ok: false` | `{"market": {"transfer_entropy": 0.42}}` - no crash |
| a different action | untouched, still routed to `smart_money.php` |

`python -m py_compile` clean.

## Pending

The real proof is the next `worldclass-intelligence` run logging `POST ingest_regime: OK` where it used to log `Error —
Missing market data`. Dispatched for that check.
