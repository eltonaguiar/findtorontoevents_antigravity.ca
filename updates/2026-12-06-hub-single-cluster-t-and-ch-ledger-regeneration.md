# Strategy hub: single-cluster `t` suppressed, CH-* ledgers regenerated (2026-12-06)

Follow-up to `updates/2026-12-06-hub-grounding-gate-and-invariant-fix-review.md`,
which withdrew a fabricated-trade patch and added the read-only classifier
`tools/hub_grounding_check.py`. This change fixes the two things that classifier
could only report.

## What was broken

**1. Single-cluster rows published a `t`.** `clustered_stats()` computes a
trade-level `t` (`t_iid`) and an entry-date clustered `t`. When every trade shares
one entry date there is exactly one cluster, so the clustered design has no
variance to test and `t_clustered` is `None` — the code then published `t_iid`
under the label "trade-level (single cluster: all trades share one date)". Two rows
were promoted off that number:

| row | n | mean | published `t` | clusters | status |
|---|---|---|---|---|---|
| `CR_BTC_DOMINANCE_ROTATION` | 335 | +0.882% | 2.19 | 1 | CANDIDATE |
| `OPTIONS_VXX_CONTANGO_TREND` | 136 | +1.723% | 2.11 | 1 | CANDIDATE |

**2. The CH-* family had no ledger.** `research/bond_forex_challenge/run_challenge.py`
scores 15 challengers (`CH-A1` … `CH-C6`) and keeps only aggregates in
`results.json`. The hub rows therefore shipped `n`/`mean`/`t` with no per-trade
rows anywhere, and `hub_grounding_check.py` classed all 15 `UNGROUNDED_N`.

## What changed

`tools/strategy_hub.py` — both recompute paths
(`reclassify_from_trades()` and `recompute_status_from_ledger()`) now set
`t = None` when `n_clusters == 1` and label the source
`"undefined (single entry-date cluster)"`. `t_iid` is still recorded for
diagnostics. `ladder()` already requires a non-`None` `t` for
PROVEN/FORWARD/CANDIDATE, so affected rows fall to ACCUMULATING rather than
keeping a promotion nobody can re-derive. A JSON-only patch was rejected: it would
desync `status` from `evidence`, and the next render regenerates both.

`falsifier_check()` gained the matching clause: when a row's falsifier tests a
`t` at an `n` that has already been reached but no admissible `t` exists, it now
reports `t clause not evaluable (no admissible t: single entry-date cluster)`
instead of `evaluated - not triggered`. Before that, suppressing the `t` silently
*fixed* three rows whose kill switch reads a clustered t:
`BOND_TIPS_BREAKEVEN_MOMENTUM`, `BOND_FOMC_RATE_DIRECTION_DRIFT` and
`FOREX_ZSCORE_REVERSION` were ELIMINATED on `main` by `t 0.42 < 1.00 at n=195`
(and two siblings) and would have read as having cleared the threshold. Their
eliminations rested entirely on the inadmissible statistic and their means are
positive (+0.03%, +0.44%, +0.01%), so they now sit at ACCUMULATING with the
clause marked not evaluable — a corrected elimination, not a promotion, and not
silent.

`research/bond_forex_challenge/export_ledgers.py` (new, stdlib only) — runs the
same `challengers.run_all()` registry over the pinned local panel snapshot and
writes each challenger's own `mk_trade()` rows into
`docs/strategy_hub/submissions/zooocode_bond_forex.json` under `evidence.trades`,
re-keyed to the field names `_trade_row()` reads. Nothing is synthesized: every
row is the trade dict `challengers.py` produced. The hub's own render then writes
`trade_log.csv`, so the page and the durable ledger cannot disagree.

`--check` reconciles the regenerated ledger against the row's declared aggregate
and exits 2 on any mismatch.

## Verification

```
python3 research/bond_forex_challenge/export_ledgers.py --check
# 15 row(s) reconcilable, 0 mismatched, 0 empty
# e.g. CH-A1 n=408 mean=+0.1817 t_cl=2.008 clusters=408 pf=1.311
#      CH-C2 n=25  mean=+8.0282 t_cl=4.232 clusters=25  pf=41.781

python3 tools/strategy_hub.py            # re-render
python3 tools/hub_grounding_check.py
```

After the render:

| measure | before | after |
|---|---|---|
| durable ledger rows | 79,365 | 90,490 |
| INV-1 `UNGROUNDED_N` | 40 | 25 |
| INV-3 `SINGLE_CLUSTER` | 27 | **0** |
| `STATUS_AT_RISK` | 2 | **0** |

Both at-risk rows now read `status=ACCUMULATING, t=None, t_iid` preserved:

```
OPTIONS_VXX_CONTANGO_TREND status=ACCUMULATING n=136 t=None t_iid=2.11 clusters=1
CR_BTC_DOMINANCE_ROTATION  status=ACCUMULATING n=335 t=None t_iid=2.19 clusters=1
```

Per-row ledger coverage in `trade_log.csv` matches the regenerated counts exactly
(`CH-A1` 408, `CH-A2` 1602, `CH-A3` 1995, `CH-B1` 1268, `CH-B2` 1338, `CH-B3` 1897,
`CH-B4` 22, `CH-B5` 1410, `CH-B6` 109, `CH-C1` 17, `CH-C2` 25, `CH-C3` 232,
`CH-C4` 237, `CH-C5` 285, `CH-C6` 280 — 11,125 rows).

Several CH rows fall from CANDIDATE to ELIMINATED after the render. That is their
own pre-declared falsifier firing on measured evidence ("the gate's
beats_class_baseline check fails"), not a new rule: the clause was simply not
evaluable while the row had no ledger.

## Still open

25 rows remain `UNGROUNDED_N` — the `HEN-*` / `HRV-*` / `HEN-TAC-*`
(`tools/ta_candle_sweep.py`, `tools/etf_momentum_sweep.py`), `HERMES-02-RULE`,
`PC-11_rsi50` and `FX-02-FULLHIST` families. Same remedy, one code path at a time;
no synthesis. `hub_grounding_check.py --check` should not be armed in CI until
that count reaches zero.

## Every status change in the render, itemised

13 rows change status against `origin/main`. All 13 are accounted for:

| rows | from → to | why |
|---|---|---|
| `CR_BTC_DOMINANCE_ROTATION`, `OPTIONS_VXX_CONTANGO_TREND` | CANDIDATE → ACCUMULATING | this fix: promotion rested on a single-cluster `t` |
| `CH-A1`, `CH-B1`, `CH-B6`, `CH-C3` | CANDIDATE → ELIMINATED | their own falsifier's `beats_class_baseline` clause fires now that the ledger exists |
| `CH-B4`, `CH-C1`, `CH-C2`, `CH-C6` | ACCUMULATING → ELIMINATED | same clause; not evaluable before the ledger existed |
| `BOND_TIPS_BREAKEVEN_MOMENTUM`, `BOND_FOMC_RATE_DIRECTION_DRIFT`, `FOREX_ZSCORE_REVERSION` | ELIMINATED → ACCUMULATING | eliminations rested on a single-cluster `t`; see above |

Status counts: ELIMINATED 81→86, ACCUMULATING 65→66, CANDIDATE 79→73, the rest
unchanged. The render's stale-ledger retire pass reports the same 8 ledgers as
before and is not responsible for any of these.
