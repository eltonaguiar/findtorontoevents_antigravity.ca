# One win rate per row, and no t where no statistic exists

Follow-up to `updates/2026-12-08-flat-export-hub-alignment.md` sections 5b/5c
(card `t_08de36e6`). That card left four DRIFT rows whose published statistic did
not exist in the ledger behind it. This is the decision, the rule, and the census
after applying it.

## 1. The decision

**The published win rate is the ledger's own rate. The submission's number is a
claim, and it is only ever published as one.**

`evidence.winrate_pct` is derived from the row's deduped net ledger
(`round(100 * wins / n, 2)`). A legacy alias (`win_rate`, `win_pct`,
`win_rate_pct`, `wr`) may remain only when it reproduces that rate in its own
unit (percent, or the 0-1 fraction some agents submit) within the same tolerance
the reconciler applies to any published statistic (1e-3 relative, 0.005
absolute). One that publishes a different number was the submitter's claim: it
is re-published from the ledger, and the claim stays visible as
`winrate_claim_pct` (+ `winrate_note`, `headline_winrate_pct` when it differs
materially), which is what the row's detail pane already renders as "the
submitted X% is withdrawn".

Why not publish the claim *as* the headline rate beside the ledger's? Because the
page and every machine export already carry exactly one win-rate column
(`winrate_pct`); publishing a second, competing number under a generic name is
how these three rows drifted in the first place. The claim is not hidden - it is
named as a claim.

**No t at n<2.** `evidence.t` is the only published t (written by
`cluster_t_block()`), and it is `None` when the ledger cannot carry one.
`t_stat` is a submission-era alias the mint never wrote; it is removed, not
fallback-read.

## 2. What was wrong

| row | n | published as the rate | ledger's rate | published t |
|---|---|---|---|---|
| `HERMES-N01` | 841 | `win_rate` 61.2 (claim) | 60.642 | 3.71 (overlap t) |
| `HERMES-N04` | 625 | `win_rate` 33.4 (claim; 1dp of 33.44) | 33.44 | 2.32 (overlap t) |
| `HERMES-N07` | 407 | `win_rate` 56.8 (claim) | 56.02 | 2.96 (clustered, reproduced) |
| `TLT_OVERSOLD_BOUNCE` | 1 | 1.0 / 100.0 (consistent) | 100.0 | `t=None`, legacy `t_stat=0.0` read by `published_of()` |

`winrate_pct` itself was already correct on all three win-rate rows - the defect
was the legacy alias surviving beside it with the claim, and the reconciler
preferring `win_rate` over the minted field.

Repairing the rule also surfaced five rows that gained a ledger in `t_76878b4a`
but never got a win rate at all (the re-attach path called
`recompute_status_from_ledger()`, which did not publish one): `BD-02` 45.71,
`BD-04` 52.94, `BD-08` 55.24, `BD-10` 57.38, `CR-08` 53.85. They now publish the
rate their own 585 trades support instead of `null`.

## 3. What changed

Code:

* `tools/strategy_hub.py`
  * `publish_t_block(ev, tb)` - one writer for `t` / `t_iid` / `t_source` /
    clusters / design effect; never writes `t`, or carries a `t_stat`, at n<2.
    Used by `reclassify_from_trades()` and `recompute_status_from_ledger()`.
  * `publish_win_rate(ev, row, nets)` - one writer for the win rate, extracted
    from `reclassify_from_trades()` and now also called by
    `recompute_status_from_ledger()`, so a row that gains its ledger after ingest
    publishes the same rate as a freshly minted row.
  * `reconcile_win_rate_aliases(ev, wr)` + `win_rate_alias_agrees(v, wr)` - the
    alias rule above, with the reconciler's tolerance pinned in the tests.
  * `apply_evidence_hygiene()`'s zero-variance rejection drops `t_stat` too.
* `tools/hub_ledger_export.py`
  * `published_of()` reads `winrate_pct` first, never falls back to `t_stat`,
    and carries `winrate_claim_pct` + surviving aliases as separate facts.
  * `compare()` reports `win_rate_alias` for any surviving alias that disagrees
    with the canonical rate, and `t_at_n_lt_2` for a published t on a sample
    smaller than two.
* `tools/remint_hub_published_stats.py` (new) - repairs only the named fields on
  the rows that carry a defect; `--check` gates the rule, `--apply` writes,
  `--report`/`--table` produce the before/after evidence.

Data (`docs/strategy_hub/strategies_hub.json`, 42 rows, nothing else touched):
`t_stat` removed on 33 rows; `win_rate` re-published on 3 (`HERMES-N01`
61.2 -> 60.64, `-N04` 33.4 -> 33.44, `-N07` 56.8 -> 56.02); `win_pct`
re-published on 1 (`HRV-COM-1` 27.3 -> 27.34); `winrate_pct` filled on 5
(`BD-02/04/08/10`, `CR-08`). Every trade list is byte-identical, and no row's
status, claim, note or benchmark moved. `tools/remint_hub_ledger_evidence.py
--check` still reports 0 failures: closed_trade_count 106,909 = trade_log.csv =
all_trades.csv.

## 4. Census

On the parent's base (`fix-flat-export-t_76878b4a`):

```
python tools/hub_ledger_export.py --check
  before: MATCH 205  DRIFT 33  NO_CLAIM 58  NO_LEDGER 0  SUBSET 0
  after:  MATCH 207  DRIFT 31  NO_CLAIM 58  NO_LEDGER 0  SUBSET 0
```

`HERMES-N07` and `TLT_OVERSOLD_BOUNCE` move to MATCH; `HERMES-N01` / `-N04`
stop being DRIFT **on the win rate** but still carry the overlap-adjusted t,
which that base's reconciler could not derive.

This branch is stacked on `fix-overlap-t-basis-t_057ee09d` (PR #1581), which
teaches the reconciler the overlap basis. On the combined tree the four rows named
in section 5b/5c of the parent card are all reconciled:

```
python tools/hub_ledger_export.py --check
  MATCH 238  DRIFT 0  NO_CLAIM 58  NO_LEDGER 0  SUBSET 0
  t basis: {"clustered": 80, "None": 66, "both": 119, "overlap": 31}
  overlap-adjusted rows: 31 reproduced on that basis, 0 still DRIFT
```

There is no `win_rate`, `win_rate_alias` or `t_at_n_lt_2` gap anywhere in the
population on either base.

```
python tools/remint_hub_published_stats.py --check
  OK: one win rate per row; no t where no statistic exists.
```

## 5. Verification

```
python -m pytest tests/test_hub_published_stats.py tests/test_hub_ledger_export.py -q
  # 51 passed on the parent base; 55 passed on the combined tree
python -m pytest tests/test_hub_published_stats.py tests/test_hub_ledger_export.py \
  tests/test_flat_export_hub_agreement.py tests/test_hub_dsr_remint.py \
  tests/test_strategy_hub_all_trades.py tests/test_strategy_hub_strict_json.py \
  tests/test_cluster_count_invariant.py tests/test_hub_pick_audit.py \
  tests/test_price_identity_quarantine.py tests/test_hub_degenerate_and_price_gates.py \
  tests/test_pbo_gate.py tests/test_strategy_hub_registry_coverage.py -q
  # 185 passed on the parent base
python tools/remint_hub_ledger_evidence.py --check    # 0 failures, both bases
python tools/remint_hub_published_stats.py --check    # 0 defects, both bases
```

## 6. Not done here

* **`strategies.html` is not rebuilt.** The page renders `winrate_pct` and `t`,
  neither of which this change moves on those rows except turning a null into a
  number for the five re-attached ledgers; the scheduled strategy-exploration
  cycle regenerates page + hub together.
* **`strategies.json` (the machine mirror) is not regenerated.** Reading it live
  from the current hub shows it is a cycle stale for unrelated fields (the five
  bond rows still `BLOCKED_ON_DATA`/n=0, 22 rows' OOS splits, 289 rows'
  `evidence_tier`); rewriting it here would smuggle those into this diff. It
  catches up in the same scheduled regen.
* **Merge order with #1581.** Both branches start from
  `2b48d4a` and touch `published_of()`/`compare()`; this branch is rebased onto
  #1581's head and resolves that hunk, so #1581 should merge first (it is the
  base of this PR).
