# BOND — quant audit todo board (phase 4 of the per-asset-class programme)

Measured 2026-11-27 against the live payload (17:36Z), the live ledger (12:35Z), and
`ejaguiar1_stocks.trading_picks` (`category='bond'`, **1,798 rows**), `at_signal_outcomes` (83),
`at_pick_outcomes` (154), `trading_picks_v2` (90), and `ejaguiar1_backtests.bt_backtest_trades` (**0 rows**).

Legend: `[x]` passing · `[!]` **failing** · `[ ]` not yet checked.

## Phase 0 — Feeds, universe, provenance

- [x] Payload fresh; bond DB latest `closed_at` 2026-11-26T09:00Z (fresh).
- [!] **The category is stored lower-case (`bond`) while every other class is upper-case.** `group by category`
      splits the class; `upper(category)` is required to see it. Normalise the enum.
- [!] **`bt_backtest_trades` has ZERO BOND rows.** The class has never been backtested in the backtest DB; there is
      no independent evidence at all, only the live resolver.
- [!] **Universe is 15 symbols, and 1,387 of 1,798 rows (77 %) are three instruments**: `IEF` 523, `TLT` 521,
      `ZN=F` 343. `ZN=F` is a **10-year Treasury futures contract sitting in the BOND class**, which double-counts
      against FUTURES. `HYG` (high yield, credit risk) and `MUB` (munis, tax-driven) are different risk factors
      wearing the same label.
- [ ] Separate Treasury duration, credit, and muni into sub-classes with their own brackets and benchmarks.
- [ ] Confirm every row's price source is dividend/interest-adjusted total return, not price return. Bond ETFs
      distribute monthly; an unadjusted 4 % coupon year reads as flat.

## Phase 1 — Row-level integrity

- [x] No clamps: DB `pnl_pct` range −2.000 % … +5.000 %; no missing TP/SL legs; no bad-side stops.
- [!] **1,438 of 1,798 rows (80.0 %) have null `pnl_pct` and 1,570 (87.3 %) have null `closed_at`.** This is the
      least resolved class in the estate apart from INDEX.
- [!] **`status = OPEN` is 1,565/1,798 (87 %)** — only 233 rows have ever resolved, in nine months.
- [!] **61 rows carry `pnl_pct = 0`** with no `EXPIRED` status; the zero cohort is unlabelled.
- [!] **178 duplicate `(symbol, direction, entry_price)` groups and 852 extra rows (47 % of the table).** Nearly half
      of the BOND table is duplicate emission. Dedupe before any rate is quoted.
- [!] 14 closes land on a weekend (bond markets shut).
- [!] `direction` has three values: LONG 1,227, SHORT 569, and **`BUY` 2** — a normalisation leak.
- [!] `at_signal_outcomes` BOND: 51 of 83 rows are zero-PnL; **7 wins to 25 losses** on the 32 resolved rows.
- [!] `at_pick_outcomes` BOND: **138 of 154 (90 %) are `pnl_pct = 0`**.
- [!] Payload shows only 38 BOND rows (TLT 33, HYG 5), `SL_HIT` 21 / `TP_HIT` 10 — a stop-heavy, tiny sample that
      contradicts the DB's 22 `TP_HIT` / 1 `SL_HIT`.

## Phase 2 — Brackets, sizing, cost

- [!] **Brackets are absurdly tight for bonds**: modal TP/SL is **+0.83 % / −0.66 %** (72 rows), then +0.77/−0.62 (58)
      and +0.84/−0.67 (55). On TLT (daily vol ≈ 0.8 %) a 0.66 % stop is inside one day's noise — the class is
      structurally guaranteed to stop out. Widen to ATR-scaled brackets or drop the stop entirely.
- [ ] Model carry: bond total return = price + accrued coupon. `pnl_pct` currently looks price-only.
- [ ] Model financing for the 569 shorts — shorting duration has a carry cost that is not in the table.
- [ ] Charge commission + half-spread; `ZN=F` also carries futures roll cost that is not modelled.

## Phase 3 — Signal & statistics

- [!] Strategy averages (DB, resolved only): `bond_yield_momentum` **−0.092 %** (n=74),
      `bond_yield_curve_slope` **−0.087 %** (n=73), `cta_cross_asset_tsmom` +0.060 % (n=53),
      `bond_mean_reversion` +0.073 % (n=35). Two of the three largest emitters lose money.
- [!] `bond_yield_momentum` is on `alpha_engine/strategy_kill_list.json::auto_kill_strategies` and **still emits**.
- [!] audit3 verdict **WEAK, −0.155 %/trade**. With 233 resolved rows and 87 % open, no verdict is supportable.
- [ ] Dedupe → expectancy → bootstrap CI → DSR → PBO, on 233 rows max. Expect "INSUFFICIENT".
- [ ] Report `required_n` next to any bond rate; at −0.155 % it will be in the tens of thousands.

## Phase 4 — Forward gate

- [ ] Zero bond cells qualify for a displayed rate (none has 100 forward rows).
- [ ] `bond_yield_curve_slope` must be registered and forward-clocked, or retired.
- [ ] The `$1,000` plan's `CASH_HURDLE` sleeve (SGOV) is a **cash instrument, not a strategy** — keep it out of the
      BOND strategy ledger so it cannot be counted as an edge.

## Phase 5 — Ops

- [!] `OPEN` at 87 % is far past the 60 % alert threshold — the resolver is not closing bond rows.
- [ ] Add a CI assert that a class with `OPEN > 60 %` cannot display a win rate.
- [ ] Verdict to publish: **WEAK, 87 % unresolved, no backtest coverage, structurally over-tight stops — do not fund.**

## Re-run

```sql
select status, count(*), sum(pnl_pct is null) from trading_picks where upper(category)='BOND' group by 1;
select count(*), sum(pnl_pct=0) from at_pick_outcomes where upper(asset_class)='BOND';
select count(*) from ejaguiar1_backtests.bt_backtest_trades where asset_class='BOND';  -- 0
```

_Numbers read 2026-11-27 from the live payload, the live ledger, and the two MySQL hosts._
