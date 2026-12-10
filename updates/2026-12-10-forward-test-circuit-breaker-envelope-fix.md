# forward_test circuit breaker read the wrong JSON shape

**Date:** 2026-12-10
**Workflow:** `.github/workflows/forward_test.yml`
**Branch:** `fix/forward_test-review-20261210`

## What was broken

The "Check circuit breakers" step loaded `alpha_engine/data/survivor_backtest_results.json`
and iterated its **top-level** keys. That file is an envelope:

```json
{"test_date": "...", "symbols_tested": 24, "results": {"<strategy>": {...}}}
```

so the loop's only dict was the `results` mapping itself, and
`data.get('win_rate', 0)` read a field that does not exist. Every run therefore
printed a bogus

```
CIRCUIT BREAKERS TRIGGERED:
 - results: WR 0.0% < 45%
```

while real strategy rows were never examined. Each row exposes `win_rate_pct`
(0-100), not `win_rate`.

## What changed

- Unwrap the envelope: `results = payload.get('results', payload)`.
- Iterate only rows that carry `win_rate_pct`.
- Compare `win_rate_pct < 45` (the old `win_rate < 0.45` was a fraction check on a missing key).

No threshold was relaxed and no gate was weakened: the breaker stays informational
(`::warning::`), it just now reports real rows.

## Verification

Replaying the corrected logic against the committed results file flags 12 real
conditions across 29 strategies (e.g. `kama_adaptive_trend: WR 26.3% < 45%`,
`volatility_anchor_fade: PF 0.67 < 1.0`) instead of the single false positive.
YAML parses (`yaml.safe_load`, one job `forward-test`).
