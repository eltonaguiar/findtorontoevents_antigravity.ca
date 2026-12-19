# Money-ready verdict: quarantine backfill rows in the T2+ sleeve query

**What was broken.** `_top_sleeves_from_outcomes` (alpha_engine/money_ready_verdict.py)
fed a money-ready verdict from `at_pick_outcomes` filtered only on WON/LOST +
non-NULL pnl. Retroactive `backfill_*` resolutions and NULL-`resolved_at` rows were
included. The only mitigation was a hand-patched single-strategy exclusion
(`prediction_market_consensus  # backfill WR≈0% artifact`), i.e. one known artifact
named, the class unnamed.

**Evidence.** `tools/build_pf_registry.py` (2026-06-06) documents 68-100% of resolved
rows carrying a `backfill_*` label and a 4-6x PF spread by resolver version. Measured
live on 2026-12-19 (read-only): 7,669 of 36,388 resolved WON/LOST rows (21.1%) have a
`backfill_*` resolver_version or NULL `resolved_at` - CRYPTO 4,005, FOREX 2,394,
COMMODITY 828, EQUITY 119.

**What changed.** The query now carries the same quarantine as the PF registry:
`apo.resolved_at IS NOT NULL AND (apo.resolver_version IS NULL OR
apo.resolver_version NOT LIKE 'backfill%%')`. The hand-patched exclusion stays as
belt-and-braces.

**Verification.** New test `test_outcomes_query_quarantines_backfill_rows` pins the
clauses. `pytest tests/test_money_ready_verdict.py`: 2 failed, 63 passed - the same 2
failures exist on origin/main without this change (62 passed), so no regression.
