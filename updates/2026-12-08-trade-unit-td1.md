# TD-1: the hub gate now defines one trade (2026-12-08)

## What was broken

`docs/strategy_hub/kyt_preregistrations.json` fixed every threshold in the entry gate
(`min_closed_trades: 100`, `min_net_pct`, `min_pf`, `min_t: 2.24`) and never defined what
one trade is. Three implementations of the same three rule texts then reported counts
differing by up to 4x on the same committed CSVs
(`docs/review_2026-12-08/strategy_candidates.json` -> `corroboration`):

| candidate | this seat | subagent | ratio | what it changed |
|---|---|---|---|---|
| C1 XS-MOM-7 | 528 | 532 | 0.99x | agreement, but 528 was a LEG count (4 legs per rebalance) |
| C2 TSMOM-200 | 135 | 95 | 1.42x | subagent failed `min_closed_trades`, this seat passed it |
| C3 SPY-DIP-5D | 224 | 56 | **4.0x** | subagent failed `min_closed_trades` **and** `min_dsr` |

`n >= 100` was therefore a statement about the trade definition, not about the sample,
and `t = mean/(sd/sqrt(n))` moved with it. Same class as an undeclared Bonferroni
denominator: a statistic that reads objective but depends on a convention nobody filed.

## What changed

* **`docs/strategy_hub/kyt_preregistrations.json`** — new `trade_definition` block `TD-1`,
  and `promotion_rule` now reads as the definition instead of pointing at one. Five
  clauses: (1) one trade = one round trip, entry to exit, no overlap, a signal while
  already in that position is **ignored**; (2) a **timeout exit is a closed trade**;
  (3) an episode **open at the sample end is censored** and enters no statistic;
  (4) a multi-leg rule counts **one round trip**, legs reported as `n_legs`;
  (5) a round trip's return is the **sum** of simultaneous legs on different symbols and
  the **compounded** return of one held position, with cost charged **once per instrument
  round trip**, not per leg. Every `tests[]` row now carries `"trade_definition": "TD-1"`.
* **`tools/trade_unit.py`** — the one implementation of TD-1: `round_trips()` (grouping,
  censoring, aggregation), `overlaps()` (reports overlapping episodes as violations
  instead of counting them), `summarize()` (the `n_round_trips`/`n_legs`/
  `n_open_censored` block) and `validate_registry()` (the schema the runner enforces).
* **`tools/trade_unit_fixture.py`** — a fixed sample (705 deterministic bars) and two rule
  texts written out in full, plus the misreadings of each, so the pinned counts can be
  reproduced without network or luck.
* **Conformance pins** — `trade_definition.conformance` stores the count a conformant
  implementation must produce for that sample (73 round trips for the dip-with-timeout
  rule; 11 round trips / 44 legs for the 4-leg rebalance; 32 round trips through the live
  runner) **and** the count each misreading produces (301 taking in-position signals, 56
  dropping timeout exits, 44 counting legs as trades, 282 overlap violations, -47.9035
  compounding simultaneous legs). Two implementations can no longer diverge silently.
* **`tools/hub_prereg_forward.py`** — `load_defs` refuses a registry that is not TD-1
  conformant; `measure()` and `measure_kyt()` count round trips through `trade_unit` and
  publish `n_round_trips`, `n_legs`, `n_open_censored`, `legs_per_trip` and
  `trade_unit_violations`; the verdict compares `min_closed_trades` to **round trips** and
  says so. A generator that names its own instrument now keeps it (overwriting the symbol
  would merge a multi-leg rule's legs into one instrument).
* **`tools/hub_forward_progress.py`** — every forward card shows
  "closed forward round trips (TD-1): N of 100 - N legs - N censored", and the JSON
  carries both counts. An older `prereg_forward.json` without the new fields still
  renders (falls back to `n`, which for a single-leg rule is the same number).
* **`tests/test_trade_unit_conformance.py`** — 17 tests. Six mutation checks were run
  against them (legs-as-trades, no censoring, compound-everything, sum-everything,
  dropped episode ids, and the runner reading `n_legs`): every one turns the suite red.
* **`tools/hub_trade_unit_rescore.py`** — a third implementation, written against TD-1,
  that re-scores the three candidates from the committed CSVs and writes
  `docs/review_2026-12-08/trade_unit_rescore.{json,md}`.

## What the re-score found

| candidate | TD-1 round trips | legs | evidence: seat | evidence: subagent | verdict |
|---|---|---|---|---|---|
| C1 XS-MOM-7 | 139 | 556 | 528 | 532 | FAIL |
| C2 TSMOM-200 | 135 | 1222 | 135 | 95 | FAIL |
| C3 SPY-DIP-5D | 224 | 224 | 224 | 56 | FAIL |

C3 is reproduced **exactly** (224 round trips, +0.8352% mean, PF 1.971, t 3.607, holdout
t 1.400 over 67 round trips): TD-1 is not a new reading of C3, it is the reading that was
already in use, written down. C2's count is reproduced exactly at 135. C1's 528 and 532
were **leg counts**; on round trips it is 139, which passes full-sample `min_t` for the
first time (2.316) and still fails on the holdout (1.789). All three verdicts stay FAIL,
as in the evidence - what becomes deterministic is the failed-requirement LIST.

No threshold, rule, parameter, universe, cost or `forward_start` moved. The definition was
not chosen to make a candidate pass: C1 gains a pass on one line under TD-1 and C2/C3 gain
nothing.

## Re-run

```
python3 tools/hub_prereg_forward.py --check      # registry is TD-1 conformant
python3 tools/hub_prereg_forward.py              # counts round trips, writes prereg_forward.json
python3 tools/hub_forward_progress.py            # renders both counts
python3 tools/hub_trade_unit_rescore.py          # re-scores C1..C3 under TD-1
python3 -m pytest tests/test_trade_unit_conformance.py -q
```

Registry changes dispatch `fte-registry-changed` to the review repo, which repairs its
mirror from this file; the mirror carries `promotion_rule`, so its gate picks the new
wording up on the next sync.
