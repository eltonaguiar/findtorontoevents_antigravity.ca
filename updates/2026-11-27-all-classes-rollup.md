# All asset classes — roll-up board (the promote / kill table)

Consolidated 2026-11-27 from the six per-class boards:

| board | file |
|---|---|
| CRYPTO | `updates/2026-11-27-crypto-quant-audit-todos.md` |
| EQUITY | `updates/2026-11-27-equity-quant-audit-todos.md` |
| FOREX | `updates/2026-11-27-forex-quant-audit-todos.md` |
| ETF | `updates/2026-11-27-etf-quant-audit-todos.md` |
| BOND | `updates/2026-11-27-bond-quant-audit-todos.md` |
| COMMODITY | `updates/2026-11-27-commodity-quant-audit-todos.md` |
| FUTURES | `updates/2026-11-27-futures-quant-audit-todos.md` |

Sources: live payload `/audit/data/dashboard_data.json` (2026-11-27T17:36Z), live ledger
`/audit3/audit3_ledger.json` (12:35Z), `ejaguiar1_stocks` (MySQL 8.4.7, 466 tables), `ejaguiar1_backtests` (10 tables).

## 1. Verdict table

| class | ledger verdict | live rows (DB) | resolved in payload | open share | duplicates | no backtest | verdict |
|---|---|---|---|---|---|---|---|
| CRYPTO | KILL (n=7,089, −0.312 %, PF 0.84) | 43,838 | 1,792 | 65 % | 3.0 % | no (19.7 M rows, 0 outcomes) | **KILL** |
| FOREX | KILL (n=295, −0.142 %, PF 0.60) | 64,650 | 236 | ~65 % | — | no (2.3 M, 0 outcomes) | **KILL** |
| COMMODITY | KILL (n=56, −2.450 %, PF 0.19) | 20,407 | 54 | 63 % | **45 %** | **0 rows** | **KILL** |
| EQUITY | WEAK (+0.085 %, need 35,533) | 14,474 | 785 | 74 % | 3.0 % | no (4.1 M, 0 outcomes) | **NO EDGE** |
| ETF | WEAK (+0.002 %, need ~29.9 M) | 1,047 | 589 | 61 % | 14.6 % | no (1.01 M, 0 outcomes) | **NO EDGE / decay bet** |
| BOND | WEAK (−0.155 %) | 1,798 | 38 | **87 %** | **47 %** | **0 rows** | **NO EDGE** |
| FUTURES | absent from ledger | 971 | 6 | 51 % | 8.4 % | no (2.31 M, 0 outcomes) | **UNMEASURABLE** |
| INDEX | absent | 3,744 | 0 | 88 % | 34 % | — | **duplicate of FUTURES** |
| PREDICTION_MARKET | absent | 452 | 0 | **100 %** | **83 %** | — | **NOT LIVE DATA** |

**Zero classes are fundable.** The `$1,000` plan (`PLAN-2026-11-27-1000`) therefore holds beta + cash and two
zero-dollar shadow slots; that decision is unchanged by this audit.

## 2. Cross-database state (the check the operator asked for)

| store | what it is | state on 2026-11-27 |
|---|---|---|
| `ejaguiar1_stocks.trading_picks` | primary live ledger | 154,166 rows, 65 % still `OPEN`, no `WON` status |
| `ejaguiar1_stocks.trading_picks_v2` | second aggregation book | 74,314 rows; **no COMMODITY class**, 4,105 FUTURES vs 971 in v1 |
| `ejaguiar1_stocks.at_signal_outcomes` | honest intrabar ledger | 51,462 rows; CRYPTO 52 % null PnL; **COMMODITY max \|PnL\| = 999,999.9999** |
| `ejaguiar1_stocks.at_pick_outcomes` | forward-check outcomes | 64,080 rows; **84–93 % zero PnL** in ETF/BOND/COMMODITY/FUTURES |
| `ejaguiar1_stocks.paper_trades` | paper book | **16,300 rows, all `open`, `return_pct` 0** — never resolved |
| `ejaguiar1_stocks.bt_backtest_trades` | backtest copy in stocks DB | 32.4 M rows |
| `ejaguiar1_backtests.bt_backtest_trades` | canonical backtest DB | 34.6 M rows; **99.8–99.9 % null `pnl_pct`, 0 wins, 0 losses**; `exit_time` frozen 2026-04-02 |
| `ejaguiar1_backtests` coverage | per class | CRYPTO 19.7 M, EQUITY 4.1 M, MEMECOIN 2.4 M, FOREX 2.3 M, FUTURES 2.3 M, ETF 1.01 M, PENNY 0.82 M — **no BOND, no COMMODITY** |
| `ejaguiar1_backtests` access | credentials | not visible to `ejaguiar1_stocks`; requires `DB_USER_BACKTESTS` / `DB_PASS_BACKTESTS` |

### The headline defect

**34.6 million backtest rows carry no outcome.** `sum(pnl_pct > 0)` and `sum(pnl_pct < 0)` are **0** for ETF and
FUTURES and 660 / 0 for EQUITY. A backtest table with no PnL cannot support any claim, so the entire "proven"
column in every audit is standing on nothing. Fixing backfill (or deleting the table) is worth more than every other
item on these boards.

### Second defect — class labels are not a partition

`equity` and `bond` are lower-case; `INDEX` and `FUTURES` both contain ES/NQ/YM/RTY; a `SHIBUSDT` row sits in
COMMODITY; `PREDICTION_MARKET` has 100 % null PnL and 83 % duplicates. Every `group by category` in the estate is
therefore wrong in at least one direction.

## 3. What was fixed today (not just measured)

- **Kill list enforced at emit time.** `forex_zscore_200d_fade` was on `strategy_kill_list.json::auto_kill_strategies`
  and in `strategy_health/data/banned_strategies.json` yet kept emitting (12,171 rows on 2026-11-20) because
  `multi_asset_copytrader_scraper.save_results()` gates on `strategy_blocklist.is_blocked_pick()`, and the strategy
  was not in `_RETIRED_STRATEGIES`. Added there (with the measured n=41, 1W/40L justification) and to
  `emitter_discipline.HARD_KILL_STRATEGIES` for defense in depth. Verified: `is_blocked_strategy` → True,
  `is_emission_allowed` → `(False, 'HARD_KILL_STRATEGIES: …')`, control strategy unaffected, 24 tests pass.
- **FLAT rows published** (`updates/2026-11-27-flat-rows-published.md`): auto-expired zero-PnL rows are now in
  `recent_closed` as `status=FLAT` / `exit_reason=EXPIRED`, capped at 15 % of the closed list, counted in
  `summary.flat_published_rows`, and still excluded from WR/PF.

## 4. Ordered action list (highest value first)

- [ ] **P0** Decide the fate of `bt_backtest_trades`: backfill PnL from `backtest_runs`, or stop quoting "proven".
- [ ] **P0** Normalise `category` to one upper-case enum (`equity`→`EQUITY`, `bond`→`BOND`) and move
      `ZN=F`/index contracts out of BOND/INDEX. Until then every per-class number double-counts.
- [ ] **P0** Quarantine `at_signal_outcomes` rows with `|pnl_pct| > 50` (4 rows, one at 999,999.9999) and the
      `SHIBUSDT` mislabel.
- [ ] **P1** Dedupe with the strict key at ingest; publish the dedupe rate per strategy (COMMODITY 45 %, BOND 47 %).
- [ ] **P1** Replace the six hard-coded brackets with ATR/realized-vol brackets (BOND 0.66 % stop is inside one day's noise).
- [ ] **P1** Resolve the 65 % `OPEN` mass: 100,475 of 154,166 rows are unresolved.
- [ ] **P2** Publish `required_n` next to every rate; hide rates below it (EQUITY 35,533 · ETF 29.9 M).
- [ ] **P2** Register FUTURES, INDEX and PREDICTION_MARKET with the tribunal or delete their tiles.
- [ ] **P2** Repair `paper_trades` (16,300 rows, all open) or retire the table.

## 5. How to re-run the whole roll-up

```bash
curl -s https://findtorontoevents.ca/audit/data/dashboard_data.json -o /tmp/dd_live.json
curl -s https://findtorontoevents.ca/audit3/audit3_ledger.json        -o /tmp/a3.json
python3 - <<'PY'
import json, collections
d = json.load(open('/tmp/dd_live.json'))
rc = d['picks']['recent_closed']
for c in ('CRYPTO','EQUITY','FOREX','ETF','BOND','COMMODITY','FUTURES'):
    r=[p for p in rc if (p.get('asset_class') or '').upper()==c]
    print(f"{c:10s} n={len(r):5d} exits={collections.Counter(p.get('exit_reason') for p in r).most_common(3)}")
print('summary', {k:d['summary'].get(k) for k in ('flat_published_rows','auto_expired_excluded')})
PY
```

_No number in this file is estimated. Where a figure comes from only one store it is attributed to that store;
where two stores disagree the disagreement is stated in the per-class board rather than averaged away._
