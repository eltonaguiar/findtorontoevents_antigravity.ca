# Isolated signal integrator now honours `BLOCKED_SOURCE_SYSTEMS`

**Date:** 2026-12-25
**Issue:** Refs #2629 (PR #2650 closed it; this is the residual gap)

## What was broken

`audit_trail/quality_gates.py::BLOCKED_SOURCE_SYSTEMS` (32 members, includes
`genome_mutation_lab` and `quan_engine`) is enforced by `is_blocked_source_system`,
`is_emission_allowed` and `passes_active_gate`. `alpha_engine/isolated_signal_integrator.py::integrate_isolated_signals`
never consulted it. Staging a mutation-lab pick in `genome/data/mutation_lab_picks.json`
and calling `integrate_isolated_signals([])` returned 1 pick and logged:

```
genome_mutation_lab: 1 loaded -> 1 passed (0 filtered, 0 dupes)
```

i.e. a `BLOCKED_SOURCE_SYSTEMS` member was integrated as if it were allowed.

## What changed

`alpha_engine/isolated_signal_integrator.py`

- Imports the existing helper `audit_trail.quality_gates.is_blocked_source_system` (repo
  root inserted on `sys.path` so script-mode `python alpha_engine/isolated_signal_integrator.py`
  works too). The list is not duplicated.
- New `_blocked_source_reason(name) -> str`: returns `""` when allowed, otherwise
  `f"BLOCKED_SOURCE_SYSTEMS: {name}"`. Folding of case/separators comes from the helper.
  If the helper could not be imported, warns once
  (`[INTEGRATOR] WARNING: BLOCKED_SOURCE_SYSTEMS gate unavailable ...`) and fails open.
- `integrate_isolated_signals`:
  - before loading each `SOURCES` entry, refuses blocked source names:
    `[INTEGRATOR] Skipping source <name> (<rel_path>): BLOCKED_SOURCE_SYSTEMS: <name>`;
  - after normalization, refuses picks whose normalized or raw `source_system` is blocked
    (defense-in-depth for passthrough normalizers):
    `[INTEGRATOR] Blocked pick <symbol> from <name>: BLOCKED_SOURCE_SYSTEMS: <name>`;
  - `src_stats` carries a `blocked` counter; the summary prints `, N blocked` when non-zero.

`tests/test_isolated_signal_integrator_blocked_sources.py` (new, 6 tests)

- `test_blocked_mutation_lab_source_is_skipped` — the exact residual: a `genome_mutation_lab`
  pick is refused (`out == []`) and the log names the source and `BLOCKED_SOURCE_SYSTEMS`.
- `test_guard_uses_the_quality_gates_helper` — the integrator uses the same function object
  as `audit_trail.quality_gates.is_blocked_source_system`; reason strings for
  `genome_mutation_lab`, folded `QuanEngine`, and allowed `genome`.
- `test_removing_the_guard_lets_the_blocked_pick_through` — monkeypatches
  `is_blocked_source_system` to `lambda _name: False`; the pick then passes. Proves the guard
  is the refusal.
- `test_blocked_raw_source_system_refused_from_allowed_file` — an unblocked `genome` file
  containing a raw pick with `source_system: "quan_engine"`; only the clean pick passes.
- `test_blocked_normalized_source_system_refused` — normalizer relabels a pick to
  `genome_mutation_lab`; refused.
- `test_unblocked_source_loads_normally` — negative control: `genome` pick loads with
  `source_system == "genome"`, `original_source == "genome"`, `status == "ACTIVE"`.

`tests/test_quan_engine_concurrency_cap.py` (adapted)

`quan_engine` is itself a `BLOCKED_SOURCE_SYSTEMS` member, so 8/9 of these tests failed once
the guard was added (they staged picks under the `quan_engine` source name). The test's purpose
is the per-symbol concurrency cap and entry_time backfill, not `quan_engine` admission, so the
fixture now stages under an unblocked synthetic source name
(`TEST_SOURCE_NAME = "integrator_cap_test_source"`, file `genome/data/active_picks.json`) and
registers a wrapper normalizer that stamps `source_system = TEST_SOURCE_NAME`.

## Other ingest paths checked (separate root causes, NOT fixed here)

These were audited while checking for the same bypass and reported for separate follow-up;
none were changed in this PR beyond the isolated integrator.

1. `audit_trail/dashboard_generator.py`: `JSON_PICK_SOURCES` registers
   `("mutation_lab", "genome/data/mutation_lab_picks.json", None)` and `_EXTERNAL_SOURCES`
   contains `"mutation_lab"`. `_normalize_pick` yields `source_system="mutation_lab"` while
   `BLOCKED_SOURCE_SYSTEMS` only has `"genome_mutation_lab"`, so
   `is_blocked_source_system("mutation_lab")` is `False`. `_apply_external_source_gate` has no
   blocked-source check. `audit_trail/edge_filters.py` lists `mutation_lab` in
   `TOXIC_SOURCES` and `ml_consensus/consensus.py` gives it weight 1 — neither is an admission gate.
2. `audit_trail/dashboard_generator.py::_logical_dashboard_source_system`: a CRYPTO row with
   `source_system: "genome_mutation_lab"` is relabeled to `source_system="alpha_engine"` with
   `source="genome_mutation_lab"`, and `passes_active_gate` checks only `pick["source_system"]`,
   so `is_blocked_source_system` returns False.
3. `alpha_engine/forward_validator.py::save_active_picks` does not consult
   `BLOCKED_SOURCE_SYSTEMS`/`is_emission_allowed`.
   `alpha_engine/production_scanner.py::apply_quality_gates` has no blocked-source check;
   `production_scanner.BANNED_SOURCES` (19 entries) is a separate list missing 31 of the 32
   blocked sources; `apply_source_ban_gate` does exact-case membership only.
4. `alpha_engine/emitter_discipline.py::apply_emitter_discipline` never calls
   `is_emission_allowed` or consults `BLOCKED_SOURCE_SYSTEMS`. Measured:
   `apply_emitter_discipline([genome_mutation_lab pick])` -> `passed 1, rejected 0`, while
   `is_emission_allowed("C2_inv_mom_PriceRocMeanReversio", "genome_mutation_lab")` ->
   `(False, 'BLOCKED_SOURCE_SYSTEMS: genome_mutation_lab')`.
5. `alpha_engine/feed_hygiene.py::is_valid_active_pick` returns `True` for both
   `source_system="genome_mutation_lab"` and `source_system="quan_engine"`.
6. `alpha_engine/active_picks_store.py::merge_write` only applies `audit3_gate`; staging a
   `genome_mutation_lab` row wrote 1 row.
7. `audit_trail/universal_pick_resolver.py` still maps `("mutation_lab", "genome/data/mutation_lab_picks.json")`
   with no blocked-source check in `main()`.
8. `cross_aggregation/aggregator.py`: `SYSTEMS` includes blocked names `quan_engine`,
   `incubator_gainer`, `goldmine_stocks`, `stocks_competition`; `DEMOTED_SYSTEMS` and
   `_BANNED_PURGE` are not derived from `BLOCKED_SOURCE_SYSTEMS`; `_normalize_spike_gainer_picks`
   overwrites `p["source_system"] = sys_name`.
9. `alpha_engine/copy_trader_bridge.py::_qualify_copy_pick` checks strategy blacklist and
   exchange tags, not `BLOCKED_SOURCE_SYSTEMS` (`copy_trader_intel` is itself blocked).
10. `alpha_engine/ml_predictor_merger.py` and `alpha_engine/polymarket_merger.py` write
    `alpha_engine/data/active_picks.json` directly with no blocked-source gate.

Note: `"mutation_lab"` was NOT added to `BLOCKED_SOURCE_SYSTEMS`; per
`docs/STRATEGY_INVESTIGATION_BEFORE_KILL.md` that requires the documented evidence process.

## Verification

Guard-removal check: the `if is_blocked_source_system(str(name)):` branch of
`_blocked_source_reason` was temporarily replaced with `return ""` and
`python -m pytest -q tests/test_isolated_signal_integrator_blocked_sources.py` gave
`4 failed, 2 passed in 1.92s`; the file was restored.

After the last edit:

```
python -m pytest -q tests/test_isolated_signal_integrator_blocked_sources.py
6 passed in 2.80s

python -m pytest -q tests/test_quan_engine_concurrency_cap.py
9 passed in 1.90s

python -m pytest -q tests/test_isolated_signal_integrator_blocked_sources.py tests/test_isolated_signal_integrator_pair_blocklist.py tests/test_quan_engine_concurrency_cap.py tests/test_kill_switch_leak.py tests/test_luxalgo_confluence_unblock.py tests/test_row_identity_guard.py tests/test_emitter_discipline_p0b.py tests/test_quality_gates.py tests/test_blacklist_exec_gate_enforcement.py tests/test_every_emitted_pick_has_a_timestamp.py tests/test_active_picks_store.py tests/test_active_picks_store_denylist_gate.py tests/test_feed_hygiene_additional_fixes.py tests/test_feed_hygiene_schema.py
285 passed in 16.48s
```

Before adapting the `quan_engine` fixture, that same test file gave
`8 failed, 1 passed in 2.42s` — the expected consequence of `quan_engine` being blocked.

Pre-existing unrelated failure observed:
`tests/test_code_review_apr22_bugfixes.py` (9 errors, `ModuleNotFoundError: No module named 'yfinance'`).

## Effect on live repo data

Running `integrate_isolated_signals` on the current workspace now logs:

```
Skipping source quan_engine (...)
Skipping source genome_mutation_lab (...)
Scanned 25 sources: 131 loaded, 67 passed, 24 filtered, 39 dupes, 0 blocked
```

(68 picks returned; no `genome_mutation_lab` picks.) The `0 blocked` at pick level is expected
because both blocked sources were skipped before loading.
