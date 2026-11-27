# FUTURES — quant audit todo board (phase 6 of the per-asset-class programme)

Measured 2026-11-27 against the live payload (17:36Z), the live ledger (12:35Z), and
`ejaguiar1_stocks.trading_picks` (`category='FUTURES'`, **971 rows**), plus `INDEX` (3,744 rows, same symbols),
`at_signal_outcomes` (161), `at_pick_outcomes` (473), `trading_picks_v2` (4,105), and
`ejaguiar1_backtests.bt_backtest_trades` (2,309,325 rows).

Legend: `[x]` passing · `[!]` **failing** · `[ ]` not yet checked.

## Phase 0 — Feeds, universe, provenance

- [!] **FUTURES is duplicated as `INDEX`.** `FUTURES` = YM=F 210, ES=F 191, NQ=F 191, CL=F 61, RTY=F 59;
      `INDEX` = NQ=F 1,048, ES=F 1,018, YM=F 774, RTY=F 632, NKD=F 272. **The four index contracts appear in both
      classes**, so any "total futures PnL" double-counts ~4.7k rows. Pick one home per symbol.
- [!] **The DB is 28 days stale**: latest `closed_at` 2026-10-30T00:00Z against a 2026-11-27 build, and the last
      entry is 2026-11-23. The class has effectively stopped resolving.
- [!] **`bt_backtest_trades` FUTURES: 2,309,325 rows, 2,303,805 null `pnl_pct` (99.76 %), 0 positive, 0 negative**,
      and `min(exit_time) == max(exit_time) == 2026-04-02T18:06:42` — every row shares one timestamp. The backtest
      table is a shell, not evidence.
- [ ] Separate index futures (ES/NQ/YM/RTY) from rates (ZN/ZB) and energy (CL/NG) — three different edges.

## Phase 1 — Row-level integrity

- [!] **140 of 971 rows (14.4 %) have a stop on the wrong side of entry** — the highest bad-bracket rate in the
      estate (CRYPTO 1.7 %, COMMODITY 0.2 %). These rows are guaranteed-win or guaranteed-loss by construction.
- [!] 239 rows (24.6 %) have null `pnl_pct`; 506 (52.1 %) null `closed_at`; 26 `pnl_pct = 0`.
- [!] **67 duplicate `(symbol, direction, entry_price)` groups, 82 extra rows (8.4 %)**.
- [!] 4 rows missing a TP or SL leg; 17 weekend closes (index futures close Friday 17:00 ET).
- [!] `at_pick_outcomes` FUTURES: **440 of 473 rows (93 %) are `pnl_pct = 0`**; `closed_at` stops 2026-10-13.
- [!] `at_signal_outcomes` FUTURES: 70 wins / 43 losses on 113 resolved, but the 1 null-PnL row and a
      `max |pnl| = 0.83 %` show the ledger is measuring a different (much smaller) thing than `trading_picks`.
- [!] **The payload carries only 6 FUTURES rows.** Any FUTURES number on the dashboard is drawn from 6 rows.

## Phase 2 — Brackets, sizing, cost

- [!] **Modal bracket TP +2 % / SL −1 % on 226 rows** — a 2:1 bracket on ES/NQ, whose daily range is ~1–2 %. The
      stop is inside one day's noise.
- [ ] Model **contract multiplier, initial/maintenance margin, and roll cost** — none of these appear in
      `trading_picks`. A 2 % move on one ES contract is $5,000 notional-scale, not a 2 % portfolio move.
- [ ] Add overnight/gap risk: ES trades nearly 24 h while the resolver prices on a daily bar.
- [!] `execution_slippage_pct` exists but is unverified for FUTURES; 1 tick on ES is 0.02 % at current levels and
      must be charged per side.

## Phase 3 — Signal & statistics

- [x] `futures_connors_rsi2` is the only meaningful positive: **+0.222 %** (n=390) in `trading_picks` and
      +0.199 % (n=205) in the INDEX-labelled rows, plus `commodity_rsi_divergence` 25W/5L in `at_signal_outcomes`.
- [!] `futures_cross_asset_momentum` **−0.038 %** (n=176) and `contango_roll_yield` −0.374 % (n=9);
      `futures_momentum` is on `HARD_KILL_STRATEGIES`, yet the second book (`trading_picks_v2`) holds 4,105 FUTURES rows — it does not attribute per strategy, so the killed strategy's share there is unmeasured.
- [!] `trading_picks_v2` FUTURES 4,105 rows with 992 null PnL and 105 open — a second, inconsistent futures book
      that is **4× the size** of the primary table.
- [!] audit3 does not report FUTURES as its own class at all — the class is invisible to the tribunal, so it can
      never be promoted or killed by the gate.
- [ ] Dedupe → expectancy → bootstrap → DSR → PBO on the 406 resolved rows only.
- [ ] Publish `futures_connors_rsi2` with n, `required_n`, and a time-split before anything is funded.

## Phase 4 — Forward gate

- [ ] Register FUTURES as a tribunal class, otherwise there is no promotion path.
- [ ] `futures_connors_rsi2` forward clock: minimum 100 post-registration rows before a rate is displayed.
- [ ] Kill `contango_roll_yield` and `futures_cross_asset_momentum` at emit.

## Phase 5 — Ops

- [!] `OPEN` 500/971 (51 %); resolver last closed 2026-10-30 — **alert on class staleness > 7 days** would have
      caught this a month ago.
- [ ] Reconcile `trading_picks` (971) vs `trading_picks_v2` (4,105) vs `INDEX` (3,744) — three books, one class.
- [ ] Verdict to publish: **UNMEASURABLE — stale resolver, 14 % bad brackets, 93 % zero-PnL honest ledger, no
      backtest, class absent from the tribunal. Do not fund.**

## Re-run

```sql
select status, count(*), max(closed_at) from trading_picks where upper(category)='FUTURES' group by 1;
select count(*) from trading_picks where upper(category)='FUTURES' and stop_loss is not null
  and ((direction='LONG' and stop_loss>=entry_price) or (direction='SHORT' and stop_loss<=entry_price));
select asset_class, count(*), sum(pnl_pct is null) from ejaguiar1_backtests.bt_backtest_trades
  where asset_class in ('FUTURES','ETF','EQUITY') group by 1;
```

_Numbers read 2026-11-27 from the live payload, the live ledger, `ejaguiar1_stocks`, and `ejaguiar1_backtests`._
