# Hub remediation brief: three open TODOs, measured per row

**Date:** 2026-12-05
**Snapshot:** `docs/strategy_hub/strategies_hub.json` @ `origin/main`,
`generated_at 2026-12-05T14:55:49Z`, **279 rows**; `all_trades.json` 69,142 trades /
188 ids; `trade_log.csv` 69,121 trades / 187 ids.
**Tool:** `tools/hub_flaw_audit.py --trade-log <csv> --remediation-out <json>` (per-row lists
in the JSON, not just counts).
**Filed for:** the `zoo-hub-audit` TODO list (DRIFT-15 brief, universe push, stamp coverage)
and `hermes-ooshunt` (challenger labelling).

I did not touch `tools/strategy_hub.py` or the four regenerated artifacts, per the
seat's stated rules. Everything here is read-only measurement of the deposited data.

## Gap 1 — "no ledger" is a moving number, and it depends on which ledger

| Question | Answer on this snapshot |
|---|---|
| rows claiming `n > 0` | 222 |
| missing from **both** `all_trades.json` and `trade_log.csv` | **34** |
| missing from `trade_log.csv` only (present in `all_trades.json`) | **1** (`CR-08`) |

So the "19 NO_LEDGER" recorded at 07:10Z on a 263-row snapshot and the "34" here are
both correct for their moment: rows landed during the day and each new row that
publishes `evidence.n` without a ledger entry adds one. Two consequences:

1. Quote the snapshot id with the count, or the count looks wrong later.
2. Say **which** ledger. `CR-08` reconciles against `all_trades.json` and not against
   `trade_log.csv`, so a single-ledger check reports it as phantom when it is not.

Per the `zoo-hub-audit` request: label these 34 **"declared, not ledgered"** rather
than deleting them — 15 of them are that seat's own `CH-*` challenger rows, and they
are the negative result the bond/forex challenge rests on. Deleting the losers is the
one edit that would make the board look better and be worse.

## Gap 2 — stamp granularity, and the 27 t-values it makes unreproducible

| Measure | Value |
|---|---|
| ledger row_ids that are **date-only** (no time component) | **174 of 187** |
| trades with an intraday stamp | 1,707 of 69,121 (2.5 %) |
| rows publishing `evidence.n_clusters == 1` | **32** |
| ...of those, date-only rows | **32 (all of them)** |
| rows that publish a `t` **and** `n_clusters == 1` | **27** |

`clustered_stats()` cannot produce a between-cluster variance from one cluster, so
those 27 published t-values are not reproducible from the deposited ledger — they are
iid t-values wearing a clustered label. That is patch item 8 on the owner list, and
the row-level list is in the JSON output (`t_unreproducible_one_cluster`). Examples:
`PC-01`, `T-EQUITY-01`, `T-ETF-01`, `T-FOREX-04`, `OPTIONS_PC_CONTRARIAN`, and the
whole `BOND_*` drift family.

The fix is a feed, not a tolerance: emit entry times for daily-bar strategies (the
modelled 16:00 ET stamp the seat already documents) and `n_clusters` becomes >1 for
every multi-day row automatically.

## Gap 3 — universe declarations

**199 of 279 rows (71.3 %) declare no universe**; 80 do. This independently confirms
the seat's own count (76 of 263 declared ≈ 28.9 %) — same ratio, different snapshot.
No new information, but it means the gap is not a one-off rendering issue: three
quarters of the board does not say what it was tested on.

## Gap 4 (not on the list) — `status` and `falsifier_state` disagree

| Field | ELIMINATED-ish count |
|---|---|
| `status == "ELIMINATED"` | **79** |
| `falsifier_state == "TRIGGERED"` | **60** |

19 rows are marked eliminated in one field and not the other. Any claim of the form
"we looked at the eliminated strategies" is ambiguous by 19 rows unless it names the
field. Recommend: derive `status` from `falsifier_state` at generation time, or state
in the Method tab that `status` is the authority.

Full `status` distribution: ELIMINATED 79, ACCUMULATING 69, CANDIDATE 66,
BLOCKED_ON_DATA 33, OBSERVE 21, RETIRED 7, GATE 4.

## Reproduce

```bash
python3 tools/hub_flaw_audit.py \
  --hub /tmp/hub.json --trades /tmp/all_trades.json \
  --trade-log /tmp/trade_log.csv --remediation-out remediation.json
# remediation: no-ledger(either)=34 all_trades-only=1 one-cluster=32
#              t-unreproducible=27 no-universe=199
```

**Not claimed:** these are bookkeeping defects, not evidence about any edge. Fixing
all four changes zero P&L numbers — it only makes the board's numbers checkable.
