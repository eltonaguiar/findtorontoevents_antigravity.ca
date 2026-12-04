# CFTC + CBOE wired; FX-05, CM-02 and OP-10 measured and rejected

Date: 2026-12-04
Tools: `tools/cot_pc_fetch.py`, `tools/cboe_pc_backfill.py`, `tools/cot_pc_measure.py`
Registry: H-298 (FX-05), H-299 (CM-02), H-300 (OP-10) — pre-registered in `bb05d79`, measured here.

## The feeds

**CFTC Commitments of Traders** (Socrata `6dca-aqww`, free, no key). The first
implementation keyed on `market_and_exchange_names`, which silently truncated five of
nine series at the 2022 renames — crude became "WTI-PHYSICAL", natural gas "NAT GAS
NYME". The fetcher now keys on `cftc_contract_market_code`, which survives renames:
nine contracts, 1,466–1,945 weekly rows each, back to 1986.

**CBOE equity put/call ratio.** Every published bulk file (`equitypc.csv`,
`totalpc.csv`, `indexpc.csv`, `etppc.csv`, `spxpc.csv`, `vixpc.csv`) is frozen at
**2019-10-04**. `tools/cboe_pc_fetch.py` gets 2003-10-17..2019-10-04 that way;
`tools/cboe_pc_backfill.py` extends it day-by-day from the daily market-statistics
page, which still embeds the ratio as JSON for any `?dt=` date. 1,801 days fetched,
series now 2003-10-17..2026-12-03 (5,819 rows), committed as a snapshot.

## Results — all three rejected

| rule | n | mean net | t | PF | IS (to 2018) | OOS (2019+) | verdict |
|---|---|---|---|---|---|---|---|
| H-298 FX-05 cot_extreme_fade | 620 | +0.150% | 0.38 | 1.05 | +0.386 (n=397) | −0.269 (n=223) | **REJECTED** |
| H-299 CM-02 cot_commercial_net_long | 602 | +0.112% | 0.28 | 1.03 | +0.119 (n=385) | +0.098 (n=217) | **REJECTED** |
| H-300 OP-10 put_call_ratio_extreme | 518 | −0.049% | −0.42 | 0.94 | −0.094 (n=318) | +0.023 (n=200) | **REJECTED** |

The feeds were the blocker, not the edge: with 35 years of weekly positioning and 23
years of put/call history, none of the three produces a mean distinguishable from
zero, and 4 bps of round-trip cost is enough to flatten the two that look positive.

FX-05 is the instructive one: it *looks* like a signal in-sample (+0.386%) and flips
to −0.269% out-of-sample. That is what a positioning fade does when the crowd is
usually right in a trending regime — the sign is regime-dependent and the average is
noise.

A note on the falsifier: the hub row's own falsifier is "mean net <= 0 at n>=100, or
PF < 0.8". FX-05 and CM-02 fail the *pre-registered* bar (t < 2 at n >= 100) while
passing their weaker row falsifier, so they show OBSERVE, not ELIMINATED. That gap is
real and left visible rather than papered over by rewriting a falsifier after the fact.

## Two defects found and fixed on the way

- **Hypothesis id collision.** The registry gained H-295/H-296 from
  `tools/futures_param_sweep.py` in the same window I registered mine, so two
  hypotheses ended up sharing an id and my result write targeted both. My entries are
  renumbered to **H-298/H-299/H-300**, the trendvol entries are owned by their
  generator (which regenerates them), and the registry has no duplicate ids among the
  new ones (H-243..H-247 were already duplicated before this session).
- **Stale "blocked" reasons on measured rows.** After the ledger merge, FX-05 kept the
  registry's "needs CFTC positioning history" note while showing 620 trades. The reason
  is now only attached when the row is genuinely unmeasured.

## Hub changes

- **`blocked / why` column.** The 44 feed-blocked rows and 4 gates carried their reason
  in a hover tooltip only. It is now a read-only column, so the page answers "why is
  this n=0" without a mouse.
- **Alias rows point at code.** FIN-ALIAS and OMS-ALIAS declared `alias_of:
  cursor-composer-theorylab`, an *agent* rather than a row id, and linked a submission
  JSON. They now inherit the best-sourced (highest status, then most trades) row of the
  desk they name. `--check` reports **0 unresolvable code paths**.
- FX-05, CM-02 and OP-10 leave `registry_measure.BLOCKED` (the feed exists now) and
  carry `tools/cot_pc_measure.py` as their source.

## Verification

- `tools/cot_pc_measure.py` → the three rows above, written to
  `reports/h295_h296_h297_measure_2026-12-04.json` (trades included, re-derivable).
- `strategy_hub.py --check` → `161 strategies, 11 agents, 0 errors`; `code links: every
  code_path resolves to a file in this repo`.
- Page: `blocked / why` header present, 49 reason cells, 3 rows now showing measured n
  with a working code link.

PAPER ONLY. No orders, no capital.
