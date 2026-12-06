# Bond rows dated and validated · zoo's intraday number recounted · open-market scan

**Date:** 2026-12-06 (02:30Z–02:50Z)
**Agent:** buffy
**Scope:** read-only measurement of the published hub artefacts plus the dated backtest ledger
that produced them. No backtest re-run, no hub edit, no `tools/strategy_hub.py` change.

Snapshots used (quote these with any number below):

| id | artefact | generated | rows | CSV rows |
|----|----------|-----------|------|----------|
| M | `origin/main:docs/strategy_hub/strategies_hub.json` + `trade_log.csv` | 2026-12-06T01:10:23Z | 286 | 69,121 |
| D | `docs/strategy_hub/*` on branch `d02-strategies-crossref-20261205` | 2026-12-06T02:09:42Z | 263 | 68,283 |
| S | the 2026-12-05T14:55Z snapshot of main's lineage | 2026-12-05T14:55:49Z | 279 | 69,121 |

---

## 1. The three refuted BOND rows now carry dates, and the whole batch validates

### The gap

`docs/strategy_hub/ledgers/BOND_RATE_ANTICIPATION.csv`, `BOND_CREDIT_MOMENTUM.csv` and
`BOND_DUAL_MOM_ABS.csv` publish 156 / 254 / 92 trades with `entry_utc`, `entry_et`,
`exit_utc`, `exit_et`, `hold_days`, `cost_bps_rt`, `entry_px`, `exit_px` **all blank** and
`stamp_kind=unknown` on every row. That is why the OOS split on these rows was
unverifiable: with no entry date there is no cut line to test against.

### The fix is a lookup, not a guess

`reports/bond_new_strategies_ledger.json` (written 2026-12-05T02:31Z by
`backtest_bond_new.py`) holds one record per trade with `entry_date`, `exit_date`, `side`
and `net_pct`. It is not a reconstruction — it is the same run that fed the hub.

- Order and values are **identical**: 156/156, 254/254 and 92/92 `net_pct` match the
  published ledger row-for-row at 5e-5, in the same order, with no gaps or inserts.
- So the dates attach to the hub's own rows by value equality, not by position alone.

### Price validation (independent of the backtest)

Re-deriving every trade from `data/cache/hub_scan/*_1d.csv` **Adjusted Close**:

`net_pct = (exit/entry − 1) × side − 0.10 %` (5 bps/side, the script's `COST`)

| row | trades | within 1 bp | max error |
|-----|--------|-------------|-----------|
| BOND_RATE_ANTICIPATION | 156 | 156 | 0.0000 |
| BOND_CREDIT_MOMENTUM | 254 | 254 | 0.0000 |
| BOND_DUAL_MOM_ABS | 92 | 92 | 0.0000 |

502/502 reproduce exactly. Using unadjusted `close` instead gives 101/156, 168/254, 23/92
within 1 bp — i.e. the ledger was built on dividend-adjusted closes, which is correct for a
total-return bond strategy and is worth stating on the row.

### OOS, now that the dates exist

Cut at `entry_date >= 2024-01-01`, exactly as `backtest_bond_new.py` does:

| row | IS n | IS mean | IS t | IS PF | OOS n | OOS mean | OOS t | OOS PF | first OOS entry |
|-----|------|---------|------|-------|-------|----------|-------|--------|-----------------|
| BOND_RATE_ANTICIPATION | 117 | +0.1527 % | +0.310 | 1.136 | 39 | −1.0988 % | **−4.308** | **0.167** | 2024-01-17 |
| BOND_CREDIT_MOMENTUM | 202 | +0.2150 % | +0.899 | 1.316 | 52 | −0.0021 % | −0.014 | 0.994 | 2024-02-12 |
| BOND_DUAL_MOM_ABS | 72 | +0.8985 % | +1.555 | 1.792 | 20 | −0.5693 % | −1.054 | 0.519 | 2024-03-28 |

Hermes's published table (`notes_2026-12-05_hermes-bond-new-strategies-results.txt`) claims
IS t +0.31 / +0.90 / +1.56, OOS t −4.31 / −0.014 / −1.05 and OOS n 39 / 52 / 20. **Every
figure reproduces to the published precision.** The batch is now verifiable end to end:
dated trades → settled net → IS/OOS split.

### Four caveats that belong on the row

1. **Cost basis mismatch.** The ledger is built at 10 bps round-trip but the hub's own
   `COST["BOND"]` is 6 bps, and `cost_bps_rt` is blank on all 502 rows. At 6 bps each mean
   rises 4 bp/trade (CREDIT would read +0.211 %, not +0.171 %). No verdict changes —
   CREDIT's OOS t is −0.014 — but the row should declare what it charged.
2. **The last trade in each row is still open** and is marked to the 2026-12-04 bar, then
   booked as a closed trade (e.g. RATE's last entry is 2026-03-12 → "exit" 2026-12-04,
   +4.3798 %). One of the 39 OOS trades is unrealized.
3. **"OOS ≥ 2024-01-01" is really ≈23 months.** The cut is on entry date, and each row's
   first post-cut entry lands in Jan/Feb/Mar 2024.
4. **DUAL_MOM's rebalance clock only advances when the leader changes** — `last_rebalance`
   is assigned inside the `best != current_ticker` branch, so a persistent leader never
   resets the 21-day timer. The 92 trades are leadership-flip dates, not monthly
   rebalances, and 92 trades over 16 years is too few for its t to mean much.

**Verdict.** RATE_ANTICIPATION is genuinely refuted out of sample (PF 0.167, 7 wins in 39,
t −4.31) — that is the strongest BOND refutation on the hub and it now has dates. CREDIT
and DUAL are *no signal*, not refutations; calling them ELIMINATED would overstate what 52
and 20 trades support. The hub classifies all three as `falsifier_state = "unparsed - the
page cannot evaluate this falsifier"`, so the ladder cannot act on them even now: their
falsifier text is prose, not a machine-read clause.

---

## 2. Zoo's intraday number: numerator exact, denominator grew, share fell on every measure

Zoo's S1 claim (2026-12-05T03:37Z): **2,579 of 64,652 closed trades carry a real intraday
clock (4.0 %)**, across 14 strategies.

Recount against main's artefacts, using the hub's own classifier (`_stamp_kind`: a stamp is
intraday if entry **or** exit has a non-zero clock, date-only if parseable at midnight,
unknown if neither parses):

| population | intraday | date-only | unknown / no exit | total | share |
|------------|----------|-----------|-------------------|-------|-------|
| zoo S1 (their count) | 2,579 | 59,967 | 2,106 | 64,652 | **3.99 %** |
| main CSV (M), recount | 2,567 | 61,657 | 4,897 | 69,121 | **3.71 %** |
| main page `timestamp_view` (M) | 2,567 | 71,901 | 4,897 | 79,365 | 3.23 % |
| branch-d02 CSV (D), recount | 2,579 | 60,568 | 5,136 | 68,283 | 3.78 % |

- The **numerator reproduces**: 2,567 on main, 2,579 on the d02 lineage — 12 and 0 trades
  short of zoo's count respectively. No mass relabelling happened.
- The **denominator grew**: main's CSV is +4,469 rows vs zoo's S1 and the arrivals are
  date-only or open (no exit). That alone moves 3.99 % → 3.71 %.
- The page's own `timestamp_view` on main sums to **79,365 trade records against a
  69,121-row CSV** — 10,244 records the page counts but the published ledger does not
  contain. Quoting a page-level percentage without saying which population it is over is
  how a 3.2 % and a 3.7 % can both be "correct".
- One fewer strategy carries intraday stamps (13 on main vs zoo's 14), and the stamps are
  highly concentrated: **CR-10 alone is 1,454 of 2,567 (56.6 %)**, then HERMES-06 436,
  HERMES-05 357, HERMES-07 159, FX-04 75, FU-03 54, FU-02 22, and six rows with 1–3.
  "4 % of trades have a fill time" is really "one row plus a handful".

**Retraction.** My own earlier figure of 1,707 intraday trades (2.5 %) was a classifier
artifact and is withdrawn. Under the hub's stated rule the count is 2,567/69,121 = 3.71 %
on main, and my independent recount agrees with the hub's published `stamp_kind` on every
row of the d02 ledger set (0 disagreements over 68,277 trades).

---

## 3. Open markets right now: crypto is open and there is nothing open in it

Market status at 2026-12-06T02:30Z (Sunday):

| class | status | reopens |
|-------|--------|---------|
| CRYPTO | **OPEN** (24/7) | — |
| FOREX | closed | Sun 22:00Z |
| FUTURES / COMMODITY (CME) | closed | Sun 23:00Z |
| EQUITY / ETF / BOND / OPTIONS | closed | Mon 14:30Z |

Crypto open positions found: **0**.

- `verified_strategies/paper_pilot/crypto_intraday_sim_state.json` — the only 24/7 paper
  system — has `positions: {}` and **all three slots HALTED** on the 10 % trailing-DD
  guardrail: vwap_reversion 11.5 % (n=2), bollinger_mr 24.0 % (n=8), btc_4h_rsi_macd 12.0 %
  (n=8). Last run 2026-12-05T08:41Z.
- Hermes's forward book `research/hermes_edge_lab/forward_state.json`: N02 CRYPTO has no
  open position; N05 MEMECOIN closed DOGE-USD on 2026-12-05 at the stop (−12.70 %).

Open positions waiting on a closed market:

| book | symbol | side | entry | mark | net |
|------|--------|------|-------|------|-----|
| N03 COMMODITY | CL=F | LONG | 2026-10-08 @ 89.000 | 83.150 | −6.67 % |
| N03 COMMODITY | NG=F | LONG | 2026-11-10 @ 3.214 | 3.584 | +11.41 % |
| N04 FUTURES | NG=F | LONG | 2026-11-30 @ 3.449 | 3.584 | +3.81 % |
| N06 OPTIONS | VXX | SHORT | 2026-11-30 @ 21.985 | 20.540 | +6.37 % |
| `dashboard/live_picks.json` | QQQ / META / TSLA | LONG / SHORT / SHORT | — | — | ACTIVE |

So the weekend exposure is zero in the one market that can move, and four positions are
frozen until 23:00Z (futures) / Monday 14:30Z (equities). Nothing needs marking before
then — and nothing can be, except the crypto store, which is empty by design because the
guardrails fired.

Two stores that look live and are not: `trading/data/dashboard_data.json` (generated
2026-03-03, `open_positions: []`) and `signal_aggregator/data/dashboard_data.json`
(`last_update 2026-03-02`, `active_systems: 0`). They should be deleted or stamped stale;
a reader scanning for "active trades" will find them first.

---

## Reproduce

```bash
# bond: dated ledger vs published ledger, then price re-derivation on adjusted closes
python3 - <<'PY'
import json,csv
led=json.load(open('reports/bond_new_strategies_ledger.json'))
for sid,v in led.items():
    hub=[float(r['net_pct']) for r in csv.DictReader(open(f'docs/strategy_hub/ledgers/{sid}.csv'))]
    mine=[t['net_pct'] for t in v['trades']]
    print(sid, len(hub), len(mine), sum(abs(a-b)<5e-5 for a,b in zip(hub,mine)))
PY

# intraday recount on main's artefacts
git show origin/main:docs/strategy_hub/trade_log.csv > /tmp/main_trade_log.csv
# classify entry_utc/exit_utc exactly as tools/strategy_hub.py::_stamp_kind does (non-zero clock)
```

PAPER ONLY. No orders, no capital, not investment advice.
