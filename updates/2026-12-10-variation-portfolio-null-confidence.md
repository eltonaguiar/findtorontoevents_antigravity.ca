# `variation_portfolio_builder.py`: one null confidence killed every portfolio variant

## The crash

`multi-asset-scanner` failed 4 of its last 40 runs. Both recent failures were step 6
("Fail if any scanner step failed") naming the same step:

```
##[error]multi-asset scan steps failed: portfolio
```

Step 3's own log (run `48451988614`, 2026-12-10T01:57Z):

```
[INFO] Loaded 105 total picks from: multi_asset_picks.json(10), ...
Building 5 portfolio variants from 105 picks...
  File "copy_trader_intel/variation_portfolio_builder.py", line 176, in apply_variant_to_pick
    if confidence > 1:
TypeError: '>' not supported between instances of 'NoneType' and 'int'
  Building variant: conservative...
##[error]Process completed with exit code 1.
```

The crash happens while building the **first** variant, so no variation portfolio is produced at all - the workflow's
entire output for that run.

## Root cause

```python
confidence = pick.get("confidence", pick.get("score", pick.get("ml_score", 0.5)))
```

`dict.get(key, default)` returns the **stored value** when the key exists, even when that value is `None`. A pick with
`"confidence": null` therefore produced `confidence = None`, and the next line compared it to 1.

The neighbouring price reads had the same shape: `float(pick.get("entryPrice", ...))` raises `TypeError` on a present-but-null
price rather than falling through to the next key.

## Fix

- Null confidence falls through to `score`, then `ml_score`, then `0.5`, and is coerced with `float()` guarded by
  `try/except` so a malformed string cannot crash it either.
- Prices go through a small `_price(*keys)` helper that skips null/unparseable candidates instead of raising.

## Verification (before/after, same input)

Probe: a pick with `confidence: None` (the exact CI input) plus a pick with all prices null plus a `"72%"` string pick,
run across all 5 variants:

| version | result |
|---|---|
| `origin/main` | `TypeError: '>' not supported between instances of 'NoneType' and 'int'` |
| this branch | no exception across 15 (pick, variant) pairs |

The old side reproduces the CI error exactly, so the before/after is the same input rather than a similar one.

## Not claimed

That the resulting portfolios are profitable - that is a separate question which the corpus tracks against the closed
book. This change only stops a null field from destroying the builder's entire output.
