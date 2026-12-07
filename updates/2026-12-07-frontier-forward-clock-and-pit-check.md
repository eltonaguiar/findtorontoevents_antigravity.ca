# Forward clock, PIT universe check, and registration status in the digest

**Date:** 2026-12-07
**New:** `tools/forward_clock_frontier.py`, `tools/pit_universe_check.py`
**Changed:** `tools/strategy_frontier_loop.py` (digest registration section)
**Tests:** `tests/test_forward_clock_pit.py` (13) — 31 passing with the two existing suites
**Outputs:** `reports/forward/frontier_clock.{md,json}`, `pit_universe_check.{md,json}`,
`frontier_clock_log.jsonl`

Three gaps left after registering H-316…H-322:

1. a registered rule had **no clock**, so nobody could tell whether it passed or was just parked;
2. the six equity momentum entries ran on a **2026-selected universe**, so their backtest
   evidence was survivorship-biased upward;
3. the frontier digest listed survivors without saying which were **registered**.

## 1. Forward clock (`tools/forward_clock_frontier.py`)

Reads the registry, takes every entry with a `surviving_spec_id`, rebuilds the spec from
`reports/frontier/survivors.json`, and runs it through the same
`strategy_frontier_loop.run_spec` that produced the search evidence — so the clock cannot
measure a different rule than the one registered.

**Forward-only by construction.** A trade counts only if `entry_ts >= 2026-12-08` (the
day after registration) **and** `exit_ts <= as_of`. Nothing from the search window can
enter the table, even accidentally.

**Frozen gate** (mirrors the registry `kill_criteria`): `n >= 24`, mean net > 0,
raw t ≥ 2.69 **and** clustered t ≥ 2.69 at ≥ 24 entry-month clusters, PF ≥ 0.8.
Underpowered → `UNTESTED`, never a pass. Verdicts are `PASS` / `KILL` / `UNTESTED`.

Today's run: **7 UNTESTED, 0 forward trades** — correct, because the first monthly entry
after the cutoff has not happened yet. `reports/forward/frontier_clock_log.jsonl` is
append-only and idempotent on `(as_of, mode)`, so the clock has a provenance trail.

**Proof the resolver works** (not evidence): `--simulate-history` replays with
`FORWARD_START = 2020-01-01`. It produces 58 monthly trades per top-1 spec and 116 per
top-2 spec, with clustered t computed. That row is labelled
`SIMULATION (historical replay, NOT forward evidence)` in the JSON, the Markdown and the
log, because on that window the specs *do* pass — which is exactly the survivorship-biased
sample the next section is about.

## 2. Point-in-time universe check (`tools/pit_universe_check.py`)

The registered `xs_momentum` specs rank a **fixed** AAPL/MSFT/NVDA set chosen in 2026.
This tool re-runs the identical rule against **every US-listed symbol in the cached panel
that was eligible at each entry date** — eligibility from data availability only
(≥ `lookback + 2` bars before the month-end, traded within the last 21 bars), so no 2026
knowledge enters the ranking.

| spec | fixed-3 clustered t | PIT n | PIT mean | PIT clustered t | median eligible | verdict |
|---|---|---|---|---|---|---|
| `lb21_top1` | 8.93 | 488 | 6.29 | 5.90 | 11 | HOLDS_ON_PIT_UNIVERSE |
| `lb21_top2` | 8.08 | 810 | 4.95 | 6.29 | 11 | HOLDS_ON_PIT_UNIVERSE |
| `lb63_top1` | 9.25 | 486 | 7.67 | 7.18 | 11 | HOLDS_ON_PIT_UNIVERSE |
| `lb63_top2` | 8.31 | 806 | 5.93 | 7.23 | 11 | HOLDS_ON_PIT_UNIVERSE |
| `lb126_top1` | 8.66 | 483 | 7.23 | 6.67 | 10 | HOLDS_ON_PIT_UNIVERSE |
| `lb126_top2` | 8.17 | 800 | 6.28 | 7.85 | 10 | HOLDS_ON_PIT_UNIVERSE |

**What that does and does not mean.** The edge is not an artefact of being handed the
three future winners: with COPX, SPY, GLD, TLT, IWM and VXX as live candidates, the rule
still selects mostly AAPL/MSFT/NVDA and the clustered t stays above the gate. The
universe genuinely contains those names, and momentum finds them.

It is **not** a clean PIT test. `data/cache/hub_scan` holds only symbols that still exist,
so delisted names never appear — delisting bias is untouched. The report says this where a
reader will see it, and the clock's status string is
`PIT_HOLDS_DELISTING_BIAS_REMAINS`, not `CLEAN`.

**Wiring:** the clock now reads this file. A forward `PASS` is `promotion_allowed` only if
the spec's PIT verdict is not `MISSING` or `UNIVERSE_DEPENDENT`; a single-instrument spec
(GLD) is `N/A_SINGLE_INSTRUMENT` and is not blocked by a universe it does not have.

## 3. Registration status in the digest (`write_digest`)

New `_registered_specs()` maps `surviving_spec_id -> H-*` from
`reports/hypothesis_registry.json` (returns `{}` if the file is missing or unreadable
rather than guessing). The digest's survivor section now ends with:

```
## Registration (M-107)

7 of 7 live survivors are pre-registered for a forward test: H-316, …, H-322
```

With any unfiled survivors it prints them by spec id (first 10, with a count), so a
survivor cannot silently sit in the digest as a candidate without a forward clock.

## Verification

| check | command | result |
|---|---|---|
| Compile | `py_compile` on both new tools + the loop | OK |
| Tests | `pytest tests/test_forward_clock_pit.py tests/test_strategy_frontier_gate.py tests/test_audit_survivor_overlap.py -q` | **31 passed** |
| Clock, real | `forward_clock_frontier.py --as-of 2026-12-07` | 7 UNTESTED, 0 trades (expected) |
| Clock, resolver proof | `forward_clock_frontier.py --simulate-history --as-of 2024-12-31` | 58/116 trades per spec, clustered t computed, labelled SIMULATION |
| PIT check | `pit_universe_check.py` | 16 US listings, 6/6 specs HOLDS with clustered t 5.90–7.85 |
| Digest | `strategy_frontier_loop.py --report` | Registration section: 7 of 7 |
| Idempotency | clock run twice | one log row per `(as_of, mode)` |

## Limitations

* The clock cannot produce evidence until monthly entries occur; the first honest read is
  roughly 2028 at 24 clusters. Until then every row is `UNTESTED` and must be described
  that way.
* H-316 (GLD) signals rarely (6 trades in a 5-year replay), so it may reach the 36-month
  data-gap limit before 24 trades — that outcome is `UNTESTED`, not a pass or a kill.
* PIT eligibility is availability-based. A symbol added to the panel yesterday is
  ineligible today, which is right, but a symbol that was delisted in 2015 is simply
  absent — the remaining bias is named in the report, not corrected.
* The simulation path exists to test the resolver. Its PASS verdicts must never be quoted
  as forward evidence; three places label it.

PAPER ONLY. No capital, no orders.
