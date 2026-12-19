# 2026-12-19: Review of the pasted diagnostic toolkit (contrarian flip / leakage / importance / walk-forward / regime / cost)

Source: an external chat draft (Xiaomi MiMo Studio), pasted in full with each file duplicated.
Verdict: good DIAGNOSTIC CONCEPTS, not runnable against our stack as pasted, and two P0 tools
have real defects. Do not deploy before fixing them.

## Blocking defects (verified by reading the pasted source)

1. `feature_importance_cull.py` does not parse: `cols = [desc[0] for desc in cur.description)`
   has an unmatched paren. The file cannot be imported, so step 3 of the orchestrator dies.
2. `contrarian_flip_audit.analyze_group` miscounts wins for SHORT: it counts a short as a win
   when `pnl < 0`. If `pnl` is the signed trade return (as everywhere else in our system),
   a short wins when `pnl > 0`. As written, shorts are double-counted by direction.
   It also divides by `n` including NEUTRAL rows while NEUTRAL never counts as a win -
   the WR denominator is wrong.
3. The SQL is SQLite-flavoured: `?` placeholders and `conn.execute(...)`. Our fleet DBs are
   MySQL - `%s` placeholders and `cursor.execute`. `db_env.get_connection()` must also be
   checked against the real `tools/db_env.py` API before this can connect at all.
4. `cost_reality_check` compares a gross price return (fraction of entry) with `pnl` in
   unknown units when counting "costs flipped the outcome". Without a pinned pnl convention
   the count is meaningless.
5. `binomial_p_value` for n>=100 is the Chernoff approximation `2*exp(-2nD)`, which is a
   BOUND, not an exact p-value. It should be labelled as approximate (the exact enumeration
   path is correct but O(n) only for small n).

## What is sound
- Wilson CI (correct and preferred over the normal approximation).
- The priority ORDER is defensible; PSI on a time-ordered reference/current split is the
  right shape for drift; the degradation-ratio idea is the right first cut for overfit.
- The action-plan aggregation keeps evidence attached to each action.

## What today's evidence says about the priority order
This session's bond trial is the strongest argument against tuning-first workflows:
ma_20_100 passed DSR (0.993 at N=5), PBO (0.143), 100bp stress, bootstrap (p=0.003) and beat
both EW (0.68 vs 0.58) and B&H (0.53) full-sample - and still died at OOS PF 1.004 (flat since
2021). So OOS/regime diagnostics are the binding constraint, not the flip audit:
- P0: walk-forward + regime change (already where the failure shows)
- P1: leakage (only if features exist and are suspicious)
- P1: contrarian flip (cheap, but only fires when a class is significantly below 50%)
- P2: feature culling and cost sanity (need the real pnl convention first)

## Schema adaptation (our stack)
- predictions -> `at_raw_picks` / `trading_picks`; resolutions -> `at_signal_outcomes` /
  `forward_observations`; never feed `at_strategy_stats` (empty), `__class__` rollups, the
  legacy `backtest_results`, or `at_large_backtest_results` without an OOS flag.
- Timestamp governance: split on `signal_timestamp`, never `recorded_at`/`entry_time`.
- All DDL/read credentials: owner-gated; MySQL access needs approval.

## Recommendation
Do not build 8 files before validating 2 queries against the real schema. Start with the
walk-forward + regime tools adapted to MySQL and the golden-path view, because that is where
today's evidence says the failure lives.
