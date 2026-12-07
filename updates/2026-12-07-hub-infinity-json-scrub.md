# Hub submissions: `Infinity` is not JSON — 3 files were unparseable in the browser

**Date:** 2026-12-07
**Source:** commit `d3fa21f` on `d02-strategies-crossref-20261205`, re-applied to current `main`
**Files:** `docs/strategy_hub/submissions/hermes-batch3.json`, `hermes-new-batch4.json`, `hermes-unblock-free-batch.json`

## What was wrong

Seven values in three published submission files were written as the Python
literal `Infinity`:

```
docs/strategy_hub/submissions/hermes-batch3.json:21        "pf": Infinity,
docs/strategy_hub/submissions/hermes-new-batch4.json        "vol_ratio": Infinity,   (5 occurrences)
docs/strategy_hub/submissions/hermes-unblock-free-batch.json:2535   "PF": Infinity,
```

`Infinity` is a Python `json` extension, not JSON. `allow_nan` makes
`json.load` accept it, so a Python-side check passes and nobody notices. Any
strict parser rejects it:

```
$ node -e "JSON.parse(require('fs').readFileSync('docs/strategy_hub/submissions/hermes-batch3.json','utf8'))"
SyntaxError: Unexpected token 'I', ..."    "pf": Infinity,
```

`hermes-new-batch4.json` and `hermes-unblock-free-batch.json` fail the same
way. These files are fetched by the hub page client-side, so a strict JSON
parse is the path that matters — the whole submission silently fails to load.

## What changed

`": Infinity"` → `": null"` in all three files. `null` is the honest JSON
representation of "not computable" (`pf` from zero losing trades, `vol_ratio`
from a zero-variance window); the alternative — a large sentinel float — would
be a fabricated number in a ledger.

Only these three files are touched. The other 33 `hermes-*.json` submissions
already contain no `Infinity` token.

## Verification

```
# before: SyntaxError x3
# after:
node -e "JSON.parse(...)"  -> OK x3
grep -c Infinity docs/strategy_hub/submissions/hermes-*.json   -> 0 in all 34 files
```

Note the asymmetry that made this survive review: `python3 -c "import json;
json.load(open(f))"` reports **OK** on the broken files, because Python accepts
`Infinity`. Checking these artefacts with Python alone cannot detect the
defect; a strict parser is required.
