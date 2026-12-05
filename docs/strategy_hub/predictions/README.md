# R6-T5 Prediction Tracker (r7_pred_tracker)

**Generated:** 2026-12-05
**Horizon:** 2026-12-05 → 2026-12-10
**Source:** `r6_t5_class_predictions/class_predictions.md`

## Files

| File | Purpose |
|------|---------|
| `tracker.json` | Machine-readable prediction tracker (schema v1.0) |
| `verify_tracker.py` | Standalone verification script (stdlib only) |
| `README.md` | This file |

## Structure

- **classes[]** — 10 asset class entries with stance, candidate, prediction, falsifier
- **signals[]** — 8 symbol-level signals with trigger/action
- **verification.rubric[]** — Per-class check procedure (data source + comparison logic)
- **baselines{}** — 10 baseline prices fetched via yfinance at generation time

## Verification

```bash
# On 2026-12-10, with horizon prices:
python verify_tracker.py tracker.json prices.json
```

`prices.json` format: flat key-value map of symbol → close price. Each entry returns FALSIFIED, SURVIVED, or UNCHECKED.

## Core caveat (from source)

> All directional predictions <50% certainty. Robust signal is magnitude only. Any falsification reinforces magnitude-only finding.
