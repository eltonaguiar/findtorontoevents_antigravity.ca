# T4.4 — Forward-Test Execution Logic Validation (paper-trading-sim challenge)

Generated: 2026-12-05 12:05 UTC (subagent T4.4)
Repo: `findtorontoevents_antigravity.ca` (main, worktree `findtorontoevents_repo`)
Scope: forward tests KYT-01..07 in `docs/strategy_hub/forward_tests/` vs the live execution
  registry (`docs/strategy_hub/prereg_forward.json` + `forward_progress.json`, driven by
  `tools/hub_prereg_forward.py` over `tools/ta_candle_sweep.py`).

## Verdict

| Requirement | Result |
|---|---|
| 1. Signal generation matches backtest | PASS for live kyt_breakout family (same engine code); PARTIAL for manifests (ETF/options/forex-Z not wired; KYT-01..04 ID collision between static manifests and live crypto registry) |
| 2. Position sizing | PARTIAL — unit-notional equal-weight only; no $-weighted sizing; forex `amount` field unused |
| 3. Cost model (equity 10 / crypto 20 / forex 0.2 bps) | MIXED — crypto 20 ✓ on live registry; equity S1_mega ledger applies 20, ETF 8, options ~0.1, forex engine 3–4 (none reaching 0.2) |
| 4. Exit logic (time vs signal) | PASS for kyt_breakout (hold-bar open TIME vs intrabar ATR STOP) and z_fade (signal exit at z-cross-0); VXX options rule has no executor |
| 5. MTM for open positions | GAP — open legs are reported with entry/stop/bars_held only; no current mark, no unrealized P&L, no mark_date anywhere in the prereg pipeline |

## 1. Signal generation matches backtest

- Live `kyt_breakout` family (`hub_prereg_forward.measure_kyt`) imports
  `ta_candle_sweep` and reuses `indicators()`, `rule_specs()`, `backtest()` — the exact
  code that produced the hub evidence. Signal on bar t close, entry at t+1 **open**,
  entries restricted to bars strictly after `forward_start` (`start_i` index). Same
  code path => signal parity by construction. Reproduced locally (BTC/ETH/SOL panel
  through 2026-12-05): no forward entries since 2026-12-04 (matches registry `n=0`).
- Static manifests `docs/strategy_hub/forward_tests/KYT-*.json` are NOT what the live
  registry executes. The running registry's KYT-01..04 are crypto **kyt_breakout**
  rows (BTC/ETH/SOL, cost 20); the manifests define KYT-01/03 as `S1_mega_rsi30_20d`
  EQUITY (cost 10), KYT-02/07 as `CRYPTO_BB_BREAKOUT` (cost 20), KYT-04 as ETF
  top3-mom (cost 10), KYT-05 as forex Z_FADE (cost 0.2), KYT-06 as VXX contango
  (cost 15). Same IDs, different definitions — must be reconciled.
- `CRYPTO_BB_BREAKOUT` hub row is **ELIMINATED** (n=55, t=1.21, PF 1.71); the KYT-02/07
  manifests propose forward-testing an eliminated strategy.
- Z_FADE, ETF mom, VXX contango: no executor support in the prereg family set
  (`{z_fade, kyt_breakout}`); S1_mega_rsi30_20d also unwired.

## 2. Position sizing

- Engine records per-symbol **pct returns on unit notional** (implicit equal weight
  across the universe). KYT-04 top3 selection equal-weights the 3 picked.
- No dollar-weighted / quantity logic exists in any runner; the forex manifest's
  `forward_positions[].amount=100000` is not consumed by any executor (matters only for
  $ P&L, not for pct-gate stats).

## 3. Cost model

- Live registry KYT-01..04: `cost_bps_rt=20` — matches crypto 20 bps. Backtest ledger
  evidence confirms exact `(gross-net)*100 = 20.0` on all 289/273/246/157 trades.
- Mismatches vs the required model (equity 10 / crypto 20 / forex 0.2):
  | Strategy | Asset | Applied bps (evidence) | Required (manifest) |
  |---|---|---|---|
  | S1-MIMO / S1_mega_rsi30_20d | EQUITY | **20** (all 246 trades) | 10 |
  | ETF-SWEEP-1 / top3_mom126_skip21_hold42 | ETF | **8** (all 765 trades) | 10 |
  | CRYPTO_BB_BREAKOUT (hub row) | CRYPTO | **0.05** (`cost_bps_rt`) | 20 |
  | OPTIONS_VXX_CONTANGO_TREND | OPTIONS | **1e-05** (≈0.1 bps) | 15 |
  | Z_FADE (engine) | FOREX | default 3.0 / COST[FOREX]=4 | 0.2 |
- Engine `COST` table has no OPTIONS key; VXX (ETN) needs an explicit class mapping.

## 4. Exit logic

- kyt_breakout: TIME exit at the hold-bar **open** (hold=10) or intrabar ATR stop
  (2.5×ATR14); `busy_until` prevents overlapping legs. Identical loop in backtest and
  forward (verified in `backtest()` / `kyt_open_positions()`). PASS.
- z_fade: signal-based exit (position closes when z crosses 0). Implemented in
  `forward_state()`. PASS.
- KYT-06 VXX (contango + trend, exit 10 trading days later): no executor implements it.

## 5. MTM for open positions

- GAP: `kyt_open_positions()` returns `side / signal_ts / entry_ts / entry_px /
  stop_px / bars_held` — **no current mark, no unrealized P&L, no mark_date**. Open legs
  are correctly kept out of realized `n`, but they are never marked to market in the
  prereg pipeline. `forward_progress.json` realized blocks show `open_positions: []`
  (none open as of 2026-12-05, consistent with local panel).
- `tools/forward_book.py` (H-201) does resolve exits at bar close net of class cost, but
  is a separate pipeline, not wired to KYT tests, and refuses equity emits without a
  keyless bar source.
- Recommendation: extend `kyt_open_positions`/`forward_state` to emit a bar-close mark +
  mark_date + unrealized % per leg (honest mixed-date snapshot rule: mark per-fetch date).

## Files
- This report: `reports/kyt_forward_exec_validation_T44_20261205.md`
- COMS publications: `notes/2026-12-05/paper-trading-sim-kyt-t44`,
  `inbox/zerou/findtorontoevents_repo/paper-trading-sim`, `mentions/all` (pointer)
