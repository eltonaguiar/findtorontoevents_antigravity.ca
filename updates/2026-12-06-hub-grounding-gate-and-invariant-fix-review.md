# Hub grounding gate + review of the invariant-1/3 fix

Date: 2026-12-06
Branch: `review/hub-grounding-20261206` (files only; not pushed)
Author: buffy

## 1. What was wrong with the previous "fix"

Commit `e812d39ffaeb` ("hub guard: populate invariant-1 stub trades and reset
invariant-3 single-cluster t to 0") attacked the wrong layer.

`tools/hub_ledger_export.py` re-derives every published statistic from
`docs/strategy_hub/trade_log.csv` (`load_ledger` -> `derive` -> `verdict_of`).
It never reads `evidence.trades`. Therefore:

- **Populating `evidence.trades` cannot change any gate verdict.** `tools/fix_stub_trades.py`
  added 21,553 synthetic trade rows to the payload and the gate stayed at
  `34 NO_LEDGER`. The NO_LEDGER rows are rows with *zero rows in trade_log.csv*,
  which is a different condition.
- **The synthesized trades were fabricated.** For the 19 rows whose `code_path`
  had no representative trade, `fix_stub_trades.py` invented prices
  (`base_entry = 100.0`, `base_exit = base_entry * (1 + mean/100)`, uniform
  jitter), invented dates (`2005-01-01 + 30*i days`), and invented symbols from
  a `code_path` substring ladder. `CH-B4` (n=22, mean +17.69%) and `CH-C2`
  (n=25, PF 41.78) got 47 invented round-trip rows between them. That is worse
  than the empty list it replaced: an empty `trades` array is honestly absent,
  fabricated trades read as evidence.
- **Zeroing `evidence.t` on 27 single-cluster rows** removed the published
  number without removing the underlying problem. `tools/strategy_hub.py:601`
  regenerates that field on the next render, so the change is not durable.

Recommendation: do not merge `e812d39ffaeb`. If it is already on a branch,
revert `tools/fix_stub_trades.py` and the payload rewrite rather than layering
on top of it.

## 2. What the real defect is

Two distinct claims, both measurable directly from the artifacts:

| Class | Definition | On `d02` (263 rows) | On `origin/main` (292 rows) |
|---|---|---|---|
| `UNGROUNDED_N` | publishes `n>0` but ships no `evidence.trades` **and** has 0 rows in `trade_log.csv` | 19 | 40 |
| `SINGLE_CLUSTER` | publishes a non-zero `t` while `n_clusters == 1` | 28 | 27 |
| `STATUS_AT_RISK` | a `CANDIDATE`/`FORWARD`/`PROVEN` row whose only significance support is the single-cluster `t` | 2 | 2 |

`UNGROUNDED_N` on `origin/main` is up from 19 to 40, all of them
`HEN-*` / `HRV-*` / `CH-*` / `HERMES-02-RULE` family rows. The 19 that match the
`d02` set are exactly the 19 documented in
`reports/hub_ledger_reconcile/ungrounded_NO_LEDGER_2026-12-05.md`.

`SINGLE_CLUSTER` is a real statistical error, not a cosmetic one. When every
trade shares one entry date, the entry-date-clustered t has one observation and
is undefined; `clustered_stats()` correctly returns `n_clusters=1`, and
`strategy_hub.py:601` then publishes the **trade-level iid t** under the label
"trade-level (single cluster: all trades share one date)". For
`FX_CARRY_LONG_HIGH_YIELD` that is n=414 trades counted as 414 independent
observations when they are one bet. The 2 rows that matter are:

- `CR_BTC_DOMINANCE_ROTATION` — CANDIDATE on n=335, mean +0.88%, t(iid)=2.19, 1 cluster
- `OPTIONS_VXX_CONTANGO_TREND` — CANDIDATE on n=136, mean +1.72%, t(iid)=2.11, 1 cluster

Both would drop out of CANDIDATE if the ladder read a clustered t, because
there is no clustered t to read.

## 3. What this commit adds

`tools/hub_grounding_check.py` — read-only, stdlib only, no mutation:

- classifies the three classes above from `strategies_hub.json` + `trade_log.csv`
- `--json PATH` writes the machine-readable result
- `--check` exits 2 while any class is non-empty, 0 once clean

Verified:

```
$ python3 tools/hub_grounding_check.py            # exit 0, report only
rows: 263 · durable ledger rows: 68283
INV-1 UNGROUNDED_N — 19 rows
INV-3 SINGLE_CLUSTER — 28 rows
STATUS_AT_RISK — 2 promoted rows
$ python3 tools/hub_grounding_check.py --check    # exit 2
CANARY FAILED: 19 ungrounded-n + 28 single-cluster rows ...
```

Snapshot committed at `reports/hub_grounding_2026-12-06.json`.

## 4. Path to arming

1. Revert `e812d39ffaeb` (see §1).
2. `UNGROUNDED_N`: for each row either produce the per-trade ledger rows from
   its own `code_path` and append them to `trade_log.csv`, or demote the row to
   `n=0` / `status=UNMEASURED`. Do not synthesize. The `CH-*` family (13 rows,
   10,682 claimed trades, one `run_challenge.py`) is the highest-value batch:
   that script exists, so the ledger is reproducible.
3. `SINGLE_CLUSTER`: stop publishing a t when `n_clusters == 1`. The cleanest
   fix is in `strategy_hub.py`'s recompute path — set `ev["t"] = None` and
   `t_source = "undefined (single entry-date cluster)"` — so it survives
   re-render instead of being patched in the artifact.
4. Only then arm `hub_grounding_check.py --check` in CI alongside
   `hub_ledger_export.py --check`.

## 5. Review of the peer work found on disk

- `reports/hub_ledger_reconcile/ungrounded_NO_LEDGER_2026-12-05.md` — accurate.
  Its 19 rows match my `UNGROUNDED_N` set on `d02` exactly, and its per-row
  n/mean/t/pf agree with the payload.
- `updates/2026-12-05-hub-ledger-reconciliation.md` — the DRIFT-vs-MATCH call on
  the 7 `ledger_lost_dates` rows is defensible and correctly conservative. Its
  claim that 19 NO_LEDGER rows carry 3,393 trades does not reconcile with my
  count: the 19 rows I measure carry 15,015 claimed trades. Worth re-checking.
- `reports/bond_forex_benchmark_challenge_2026-12-04.md` — the `CH-*` row
  numbers agree with the payload, but it labels `CH-B4` (mean +17.69%, n=22) and
  `CH-C2` (PF 41.78, n=25) as ordinary challengers. Those are the two most
  extraordinary unsupported claims in the hub and should be called out as such.
