# 2026-12-22 — CR-08 "19 lost trades": the ledger says they were never a history

## The claim being tested

`strategy-exploration` run 50936082899 failed the panel-freshness gate with:

```
REGRESSION row=CR-08 symbol=BTCUSDT kind=symbol latest_exit 2026-12-08 -> 2026-11-24 (n 21 -> 217)
FAIL: 1 latest-exit regression(s) across 1 row(s) [CR-08] - a regen may not publish a shorter history
```

Read as "19 closed trades were lost". Two follow-up claims were made: that the hub still holds a
shorter history than it should, and that the fix is to restore a July-August 2026 window in the
upstream source.

## What the ledger actually contains

`tools/cr08_acceptance_query.py` against `docs/strategy_hub/all_trades.json` on main:

```
row:    CR-08/BTCUSDT
trades: 217
exits:  2021-12-09 .. 2026-11-24
window: [2026-11-25, 2026-12-08)  ->  0 trade(s)
```

- 217 trades spanning **five years**, ending 2026-11-24.
- **Zero** trades closing in the disputed window 2026-11-25 .. 2026-12-08.
- Only 3 exits since 2026-11-01.

## Verdict

`n 21 -> 217` is not a truncation, it is the repair. The *previous* build held 21 trades for a
five-year, 217-trade strategy — that is the broken artifact, produced from the truncated funding
cache that was fixed on 2026-12-18. Its tail happened to extend to 2026-12-08 because it was
computing from bad inputs, not because those 19 trades were ever verified.

The gate is right about the mechanism (max exit moved backwards) and the allowance is honest
about why. Nothing is recoverable by re-running the regen, because the current build already
covers everything the upstream archive holds: the archive ends at the last complete month, and
2026-11-25 .. 2026-12-08 is the still-incomplete current month.

The earlier suggestion to "restore the July-August 2026 window" was wrong on the facts: July and
August 2026 are present (the ledger runs continuously to 2026-11-24). The only gap is the partial
current month.

## What would change the verdict

A source that publishes intra-month Vision archive rows. Then:
`python tools/cr08_acceptance_query.py --fail-if-empty` should flip from exit 3 to exit 0. That
command is the acceptance test — a green `strategy-exploration` run is not.

## No owner decision needed

Do not loosen the freshness gate, and do not hand-restore 19 trades that only ever existed in a
broken build.
