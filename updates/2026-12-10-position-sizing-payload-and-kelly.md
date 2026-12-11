# Three callers sent the wrong shape to `update_position_sizing` - and one of them was computing Kelly wrong

**Date:** 2026-12-10 - follow-up to #1954 (the `ingest_regime` contract)

## What the endpoint requires (probed live)

```
POST {}                    -> HTTP 400 {"ok": false, "error": "Missing sizing data"}
POST {"weights": {...}}    -> HTTP 400 same
POST {"sizing": []}        -> HTTP 200 {"ok": true, "inserted": 0}
```

`action=get_position_sizing` shows the row schema: `algorithm_name, kelly_base, vol_scalar,
regime_modifier, decay_weight, final_size_pct, dollar_amount`. Rows dated 2026-12-09 20:46:44 prove
`scripts/position_sizer.py` - the one caller that already sends `sizing` - works.

## Callers that could never succeed

| file | what it sent | result |
|---|---|---|
| `scripts/kelly_sizer.py` | flat `{algorithm_name, half_kelly, ...}` | 400 every run |
| `scripts/garch_vol.py` | flat `{algorithm_name, vol_adjusted_kelly, ...}` | 400 every run |
| `scripts/portfolio_optimizer.py` | `{weights, risk_metrics, active_views}` | 400 every run |

## Fixes

Both per-algorithm callers now wrap their row in `{"sizing": [...]}` using the schema keys
(`kelly_base`, `vol_scalar`). `garch_vol` gained `build_sizing_payload()` so the shape is a pure,
testable function rather than an inline literal.

`portfolio_optimizer` is different: its payload is **per-ticker weights**, which no endpoint in this API
accepts. Wrapping weights into sizing rows would write numbers the sizer then treats as per-algorithm
sizing - fixing a 400 by corrupting sizing. It now logs that the weights are computed locally and are
not persisted, instead of making a call that cannot succeed.

## A second, worse bug found in `kelly_sizer`

```python
avg_loss = float(row.get('avg_loss_pct', 0.01) or 0.01)
if avg_loss <= 0:
    avg_loss = 0.01          # a 1.0% loss (sent as -1.0) became 0.01%
```

`avg_loss_pct` is negative for a loss, so the guard turned a 1.0 % loss into 0.01 %, inflating `odds`
~100x and therefore the Kelly fraction. Now `abs()` is applied, with 0.01 kept only as the degenerate
floor.

Worked example (win_rate 0.60, avg_win 1.5 %, avg_loss -1.0 %): correct full Kelly = 0.6 - 0.4/1.5 =
0.3333, half = **0.1667**; the old path clamped the loss and produced ~0.25, i.e. a 50 % oversized
position.

## Verification

`tests/test_position_sizing_payload.py` - 3 tests:
- `build_sizing_payload` wraps one row in a `sizing` array with `kelly_base` / `vol_scalar`, no flat keys
- `kelly_sizer.compute_kelly` posts `{"sizing": [{algorithm_name, kelly_base, ...}]}` and the computed
  `kelly_base` equals **0.1667** for the worked example
- an empty `stats` list returns 0 without posting

All pass; all three files `py_compile` clean.

## Not done

No live write was performed to validate the new shapes: the request shape is proven by the endpoint's
own acceptance of `{"sizing": [...]}` (200) and by `position_sizer` already writing rows with it. The
first real run of `kelly_sizer` / `garch_vol` after merge is the end-to-end check.
