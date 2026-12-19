# 2026-12-19: Apply the CRYPTO per-source demotion the test already pinned (main CI red)

## What was broken

`tests/test_crypto_demotion_2026_12_17.py` was merged on 2026-12-17 as the spec for a
CRYPTO per-source demotion: 12 strategies with negative walk-forward OOS Sharpe must be in
`audit_trail.quality_gates.BLOCKED_ASSET_STRATEGY_PAIRS`, and 4 validated keepers must not be.

The pairs were never added to `quality_gates.py`, so `test_crypto_losers_blocked` failed on
`main` itself (CI Tests shard 1/3, on both Python 3.11 and 3.12, run 50430434736 at
2026-12-19T02:15Z). The `coverage ratchet (gating)` job then failed for every branch with
"a test shard did not pass (failure); no coverage verdict is possible" - so all 3 open PRs
(#2467, #2466, #2465) were blocked by this one test, and none of it was a coverage problem.

## What changed

`audit_trail/quality_gates.py` - appended the 12 `("CRYPTO", <strategy>)` pairs at the end of
`BLOCKED_ASSET_STRATEGY_PAIRS`, with a comment block and per-row walk-forward evidence.

Ground truth: `alpha_engine/data/walkforward_results.json` (regenerated 2026-12-19T02:43Z).
All 12 carry verdict FAILING and PF < 1 where measured; 9 have negative `wf_oos_sharpe`
(`crypto-bb-squeeze-scout` -91.4 is the worst), `rsi-divergence-scalp-scout` is +3.6 but still
FAILING at PF 0.74, and `crypto_signal_engine` / `macd_rsi_m048` are absent from the export.
The keepers (`prediction_market_consensus` STRONG PF 5.07, `clone_hl_copy_lb_None` STRONG
PF 12.48, `vwap_deviation_reversion_eth_v1`, `luxalgo_confluence` +0.21) are untouched.

## How verified

- `python -m pytest tests/test_crypto_demotion_2026_12_17.py -q` in a sparse worktree of
  `origin/main` + this change: `2 passed`.
- Cross-check that no other test asserts these strategies are *not* blocked: grep of the 10
  other test files that mention them found only unrelated assertions (alert alias mapping,
  probation size multiplier, momentum-flavored classifier, dashboard normalisation).
- The PR's own CI Tests shards and the coverage ratchet are the end-to-end check.
