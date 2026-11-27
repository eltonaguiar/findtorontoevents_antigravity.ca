# ETF — quant audit todo board (phase 3 of the per-asset-class programme)

Measured 2026-11-27 against the **live** payload (`https://findtorontoevents.ca/audit/data/dashboard_data.json`,
generated 2026-11-27T17:36Z), the **live** tribunal ledger (`/audit3/audit3_ledger.json`, 12:35Z), and the databases
`ejaguiar1_stocks.trading_picks` (`category='ETF'`, **1,047 rows**), `ejaguiar1_stocks.at_signal_outcomes` (224),
`at_pick_outcomes` (181), `trading_picks_v2` (423), and `ejaguiar1_backtests.bt_backtest_trades` **1,010,924 rows**.

Legend: `[x]` checked and passing · `[!]` checked and **failing** · `[ ]` not yet checked.

## Phase 0 — Feeds, universe, provenance

- [x] Payload fresh (0.7 h), ledger fresh (5 h), ETF DB latest `closed_at` 2026-11-26T04:00Z (daily cadence, acceptable).
- [!] **The class is not an ETF class — it is a 3× inverse leveraged-product class.** Top symbols by row count:
      `LABD` 199, `JDST` 182, `SOXS` 178, then `QQQ` 60, `SPY` 54. **559 of 1,047 rows (53 %) are three decaying
      daily-reset inverse products**; the actual investable ETF universe (SPY/QQQ/IWM/XLK/XLE…) is the minority.
      Any ETF "edge" quoted from this table is mostly a bet on volatility decay of biotech/gold/semis shorts.
- [!] The **payload slice inverts the universe**: n=589 with `SPY` 82, `QQQ` 79, `XLK` 65, `IWM` 65, `XLE` 60 and
      **only 2 SHORT rows**. The DB is 444 LONG / 603 SHORT. The dashboard is showing a different book from the table.
- [!] **`bt_backtest_trades` has 1,010,924 ETF rows and 1,009,820 null `pnl_pct` (99.89 %), 0 positive, 0 negative.**
      There is no usable backtest evidence for this class at all; `exit_time` stops at 2026-04-02.
- [!] `ejaguiar1_backtests` is **not reachable as the `ejaguiar1_stocks` user** (`show databases` returns only
      `ejaguiar1_stocks`); it needs `DB_USER_BACKTESTS`/`DB_PASS_BACKTESTS`. `ejaguiar1_backtests` also has **no BOND
      and no COMMODITY rows**, and `tools/ai_strategy_lab/council_to_forwardtest.py` already documents the split.
- [ ] Assert every ETF symbol resolves to a real listed ETF with an issuer and a stated leverage factor; publish the
      leverage mix next to every rate.

## Phase 1 — Row-level integrity

- [x] `pnl_pct` range is sane in both stores: DB −9.146 % … +24.510 %; payload −10.296 % … +13.124 %; no clamps.
- [!] **559 of 1,047 DB rows (53.4 %) have null `pnl_pct` and 647 (61.8 %) have null `closed_at`** — six in ten rows
      are open or unresolved while the payload shows a fully resolved slice (0 nulls, 0 zeros).
- [!] **92 rows (8.8 %) carry `pnl_pct = 0`** and only 3 `EXPIRED` rows — the zero-PnL mass is not even labelled.
- [!] **`at_pick_outcomes` ETF: 152 of 181 rows (84 %) are `pnl_pct = 0`** — the honest ledger says this class has
      10 wins / 19 losses and 152 non-events.
- [!] **121 duplicate `(symbol, direction, entry_price)` groups, 153 extra rows (14.6 %)**. Strict key needed.
- [!] **5 stops on the wrong side of entry** (guaranteed-win or guaranteed-loss brackets).
- [!] 7 closes land on a weekend; US ETF markets are shut (should be 0).
- [!] **Exit mix is inverted between stores**: DB `SL_HIT` 6 / `TP_HIT` 35 (TP-favoured) but the payload shows
      `SL_HIT` 275 / `TP_HIT` 163 (stop-favoured). One of the two resolvers is wrong about stops. Reconcile first.
- [!] `TIME_EXIT_MAX_HOLD` is 318 of the 392 DB exits (81 %) — this class is almost entirely resolved by timeout,
      not by bracket, so the WR is a max-hold artifact.

## Phase 2 — Brackets, sizing, cost

- [!] **The modal bracket is TP −20 % / SL +10 % on 556 rows** — a SHORT bracket with a 2:1 reward:risk applied
      regardless of the underlying. A 3× inverse biotech product and SPY cannot share one bracket.
- [!] Second bracket `+4 % / −2 %` (66 rows) and third `+2 % / −1 %` (32 rows) — three hard-coded brackets, no
      ATR or realized-vol scaling anywhere.
- [ ] Model the **daily-reset decay cost** for LABD/JDST/SOXS explicitly: a 20-day hold on a 3× inverse product
      is a path-dependent vol bet, not a directional one. Add a `leverage_factor` field and a decay-adjusted PnL.
- [ ] Charge ETF commission (0 bp at most brokers) + half-spread + impact; record the constant used.
- [!] `execution_slippage_pct` is present in the schema but nobody has verified it is populated for ETF rows.
- [ ] Borrow cost for the 603 shorts: most inverse ETFs are long-only instruments, so a "SHORT LABD" row may not
      be expressible; verify every SHORT row names a tradeable instrument.

## Phase 3 — Signal & statistics

- [x] The only strategies with positive average PnL are `etf_rsi2_pullback` (+0.283 %, n=71),
      `leveraged_etf_decay` (+0.159 %, n=69) and `etf_cross_sectional_momentum` (+0.091 %, n=28).
- [!] `etf_faber_tactical` (−0.097 %, n=56) and `etf_sector_momentum` (−0.207 %, n=48) are **negative** despite
      being on `emitter_discipline.PROVEN_STRATEGIES` — the "proven" tag is stale and is currently licensing losers.
- [!] In `at_signal_outcomes`, `cta_golden_cross` is −0.102 % (n=24, 12W/12L) and `regime_mild_bear` −0.037 % (n=20),
      while `regime_strong_bear` is +0.757 % (n=24) — a single regime label carries the whole class.
- [!] **Power**: audit3 `required_n` for ETF at the observed +0.002 %/trade is **~29.9 million trades**. Nothing can
      ever pass; the class should display "unmeasurable", not a win rate.
- [ ] Dedupe → expectancy → block bootstrap → DSR with the real trial count → PBO.
- [ ] Recompute every ETF strategy WR on unique picks only and publish the delta.
- [ ] Report concentration: LABD+JDST+SOXS are 53 % of rows; every class number must be shown with and without them.

## Phase 4 — Forward gate

- [!] Zero ETF cells have ≥100 forward rows post-registration, so **no ETF cell may display a rate**.
- [ ] Register the ETF trend clock (`SHADOW_ETF_TREND` in `PLAN-2026-11-27-1000`) so it accrues forward rows.
- [ ] Kill or re-register any cell whose only support is the 3× inverse products.

## Phase 5 — Ops

- [!] `OPEN` is 639/1,047 (61 %) — alert above 60 %.
- [ ] Add a CI assert: no ETF row may be emitted with `leverage_factor >= 2` and `max_hold_days > 10`.
- [ ] Publish the class verdict: **WEAK, unmeasurable, dominated by leveraged decay** — do not fund.

## Re-run

```bash
python3 - <<'PY'
import json, collections
d = json.load(open('/tmp/dd_live.json'))
E = [p for p in d['picks']['recent_closed'] if (p.get('asset_class') or '').upper()=='ETF']
print(len(E), collections.Counter(p['exit_reason'] for p in E),
      collections.Counter(p['direction'] for p in E),
      collections.Counter(p['symbol'] for p in E).most_common(6))
print("zeros", sum(1 for p in E if p.get('pnl_pct')==0))
PY
```

_Every number above was read from the named store on 2026-11-27; none is estimated._
