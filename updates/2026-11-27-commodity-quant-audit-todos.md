# COMMODITY — quant audit todo board (phase 5 of the per-asset-class programme)

Measured 2026-11-27 against the live payload (17:36Z), the live ledger (12:35Z), and
`ejaguiar1_stocks.trading_picks` (`category='COMMODITY'`, **20,407 rows**), `at_signal_outcomes` (542),
`at_pick_outcomes` (5,882), and `ejaguiar1_backtests.bt_backtest_trades` (**0 rows**).

Legend: `[x]` passing · `[!]` **failing** · `[ ]` not yet checked.

## Phase 0 — Feeds, universe, provenance

- [x] Payload fresh; COMMODITY DB latest `closed_at` 2026-11-27T07:07Z (fresh, intraday).
- [!] **Zero COMMODITY rows in `bt_backtest_trades`.** The second-largest class by live volume has no backtest
      coverage at all, so every claim rests on the one live resolver.
- [!] **The class leaks across labels.** `at_signal_outcomes` has a **`SHIBUSDT` row filed as COMMODITY** with
      `pnl_pct = 999,999.9999` and `outcome = SL_HIT` — a crypto symbol, a clamp artifact, and a self-contradictory
      outcome in one row. It alone lifts the class average to **+1,844.96 %**.
- [!] `trading_picks_v2` has **no COMMODITY class at all** (0 rows) while it has ETF 423, BOND 90, FUTURES 4,105 —
      the v2 aggregator silently drops this class. Cross-DB coverage is broken.
- [!] Universe is 44 symbols but concentrated: `GC=F` 6,690 (33 %), `SI=F` 2,602, `CL=F` 2,112, `ZC=F` 1,669,
      `HG=F` 1,615. Precious metals + energy + grains are three different edges sharing one win rate.
- [ ] Split metals / energy / ags / softs into sub-classes; publish a per-complex rate, never a blended one.

## Phase 1 — Row-level integrity

- [!] **12,426 of 20,407 rows (60.9 %) have null `pnl_pct` and 12,919 (63.3 %) have null `closed_at`.**
- [!] **801 rows carry `pnl_pct = 0`**, only 281 `EXPIRED` — most zeros are unlabelled.
- [!] **3,016 duplicate `(symbol, direction, entry_price)` groups and 9,215 extra rows — 45 % of the table is
      duplicate emission.** This is the worst duplication in the estate after BOND.
- [!] **19 stops on the wrong side of entry; 339 closes on a weekend** (futures close Friday; a Saturday close is
      impossible).
- [!] 16 rows missing a TP or SL leg; 2 rows with `|pnl| > 50` (one is the `SHIBUSDT` 999,999.9999 clamp).
- [!] `direction` carries `LONG` 7,340, `SHORT` 13,061 plus **4 empty, 1 `SELL`, 1 `BUY`** — normalisation leak.
- [!] **`at_pick_outcomes` COMMODITY: 4,960 of 5,882 (84 %) are `pnl_pct = 0`** — the honest ledger is 84 % non-events.
- [!] `at_signal_outcomes` COMMODITY: 63 wins / 87 losses on 150 resolved rows; `closed_at` stops 2026-09-28
      (`at_pick_outcomes`) — the honest ledger for this class is **two months stale**.
- [!] Payload slice is only 54 rows with `SL_HIT` 42 / `TP_HIT` 12 and `WON` 14 / `LOST` 40 — a 26 % win rate on a
      sample that cannot support any claim.

## Phase 2 — Brackets, sizing, cost

- [!] **Modal bracket TP −5 % / SL +3 % on 2,634 rows** and the mirror **+5 % / −3 % on 1,247** — two hard-coded
      brackets applied to gold, crude, corn and copper alike. No ATR scaling.
- [ ] Model **roll cost and contango/backwardation carry** for every `=F` contract. A 60 % null-PnL table cannot
      tell us whether the "edge" is roll yield.
- [ ] Model contract multipliers and margin — percentage PnL on a futures contract hides the leverage.
- [ ] Charge commission + half-spread + impact per contract; state the constant.
- [!] `RESOLVE_FAILED_MAX_RETRIES` appears on 192 rows — the resolver gave up; those rows should be quarantined,
      not left open.

## Phase 3 — Signal & statistics

- [!] **The two biggest emitters both lose**: `futures_momentum` **−0.368 %** (n=2,374) and
      `cta_cross_asset_tsmom` **−0.346 %** (n=967). `futures_momentum` is already on
      `emitter_discipline.HARD_KILL_STRATEGIES`, yet it still accounts for **2,374 rows in the live COMMODITY table** —
      either they predate the kill or enforcement is not reaching this path; the table does not record which.
- [!] `cta_commodity_momentum_term` is **+0.281 %** (n=2,037) and `non_crypto_consensus` **+0.920 %** (n=737) — the
      only two positives, and `non_crypto_consensus` is an aggregator, not a strategy.
- [!] In the honest ledger, `cta_cross_asset_tsmom` is 1 win / 40 losses (n=41) — a near-total loss record.
      `commodity_momentum` is 22W/27L with +0.914 % average, driven by a single CL=F cluster on 2026-06-23/24.
- [!] ledger verdict: **KILL, n=56, net −2.450 %, PF 0.19** — the worst class in the tribunal.
- [ ] Dedupe (45 % duplicates!) → expectancy → bootstrap → DSR → PBO. Undeduped numbers are meaningless here.

## Phase 4 — Forward gate

- [ ] Zero commodity cells qualify. Pre-register `commodity_momentum` on a clean contract set or retire the class.
- [ ] Add a hard gate: any strategy averaging < 0 over n ≥ 500 is blocked at emit, not just labelled.

## Phase 5 — Ops

- [!] `OPEN` is 12,908/20,407 (63 %) — past the alert threshold.
- [!] The resolver's `RESOLVE_FAILED_MAX_RETRIES` (192) and `PRICE_RESOLVED [RECONCILED_PNL…]` (367) reasons show a
      reconciliation layer rewriting PnL after the fact; log which rule fired per row.
- [ ] Verdict to publish: **KILL — −2.45 %/trade, PF 0.19, 45 % duplicates, 61 % unresolved, no backtest. Do not fund.**

## Re-run

```sql
select count(*), sum(pnl_pct is null), sum(pnl_pct=0) from trading_picks where upper(category)='COMMODITY';
select symbol, round(pnl_pct,2), outcome from at_signal_outcomes where upper(asset_class)='COMMODITY' order by pnl_pct desc limit 3;
select count(*) from trading_picks_v2 where upper(asset_class)='COMMODITY';  -- 0
select count(*) from ejaguiar1_backtests.bt_backtest_trades where asset_class='COMMODITY';  -- 0
```

_Numbers read 2026-11-27 from the live payload, the live ledger, and both MySQL databases._
