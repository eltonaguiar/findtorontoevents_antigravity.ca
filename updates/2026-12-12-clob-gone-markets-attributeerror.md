# CLOB client raised AttributeError on the 410 path it was meant to fix

## What was wrong

PR #2201 added a 404/410 branch to `PolymarketClobClient._get`. That branch
records the dead market id in `self.gone_markets`, but `gone_markets` was only
created in `PolymarketGammaClient.__init__`. A `PolymarketClobClient` never had
the attribute, so the new branch raised:

```
AttributeError: 'PolymarketClobClient' object has no attribute 'gone_markets'
```

That is worse than the code it replaced. Before, a 410 was retried three times
and then returned `None`. After, it raised on the first response, inside the
scanner, for every delisted market.

Reproduced against the code on main before the fix:

```
EXCEPTION: AttributeError 'PolymarketClobClient' object has no attribute 'gone_markets' | http calls: 1
```

## What changed

- `PolymarketClobClient.__init__` now sets `self.gone_markets: set[str] = set()`.
- New file `tests/test_clob_410_gone.py` covers: the attribute exists, 410 returns
  `None` after one call and records the id, 404 does the same, 500 still retries
  `_MAX_RETRIES` times and records nothing, and a 200 returns the body.

## How it was checked

The patched module was exercised locally with a fake `session.get`:

```
PASS  410 -> out=None calls=1 gone=['A']
PASS  404 -> out=None calls=1 gone=['B']
PASS  500 -> out=None calls=3 gone=[]
PASS  200 -> out={'ok': True} calls=1
```

The 500 case uses 3 calls, so the retry policy is unchanged.

## Lesson

A fix that adds a reference must add the attribute in the same edit. The missing
line was invisible in review because the name existed on a sibling class.
