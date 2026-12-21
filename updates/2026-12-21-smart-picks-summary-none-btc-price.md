# 2026-12-21 — Smart Picks Tracker: `__main__` summary crashes on a missing BTC price

## What was broken

`Smart Picks Tracker` run `50768601402` (10:58Z) failed in step
**Run smart picks engine + tracker** with:

```
INFO | per_source_volume_cap: 1 -> 0 picks
INFO | Saved 0 smart picks to .../alpha_engine/data/smart_picks.json
Traceback (most recent call last):
  File ".../alpha_engine/smart_picks_engine.py", line 2603, in <module>
TypeError: unsupported format string passed to NoneType.__format__
```

Line 2603 was the summary banner:

```python
print(f"SMART PICKS | Regime: {result['regime']} | F&G: {result['fear_greed']} | BTC: ${result['btc_price']:,.0f}")
```

`result['btc_price']` was `None` (the live-price fetch returned no BTC price),
and the ``:,.0f`` format spec raises `TypeError` on `None`.

## Why it matters beyond the traceback

The crash happens **after** `run()` has written `smart_picks.json`. The job
exits 1 even though the engine completed and produced its (empty) output, so
the run is reported as a failure of the tracker, and the real state — zero
picks because of `per_source_volume_cap` — is buried under a formatting error.

## What changed

`alpha_engine/smart_picks_engine.py`: the banner now formats BTC through a
small module-level helper:

```python
def _fmt_btc_price(value):
    """``$96,543`` for a price, ``n/a`` for anything unmeasurable."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not value:
        return "n/a"
    return f"${value:,.0f}"
```

The banner line is the only caller changed. No engine behaviour, scoring or
output-file content changes. The file is CRLF and stays CRLF.

## How this was verified

- New test `tests/test_smart_picks_summary_none_btc.py` (5 parametrized cases:
  `None`, `0`, `0.0` → `n/a`; `96543.21` → `$96,543`; `1_000_000` → `$1,000,000`).
- Run against the pre-fix formatting the same test reports **3 failed** (the
  `None`/`0`/`0.0` cases), i.e. it catches the original defect; with the fix,
  **5 passed**.
- `tests/test_smart_picks_vol_target_wireup.py` (the engine's existing tests)
  still passes alongside it: **11 passed** total.
