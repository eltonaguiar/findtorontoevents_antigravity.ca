# Bond/Forex Benchmark Challenge — Research Plan

**Goal:** Produce one reproducible research report, `research/bond_forex_benchmark_challenge_2026-12-04.md`, that (1) tests published anomalies as challengers against the hub's own per-class leaders and BH-* baselines, and (2) writes pre-registration cards for BOND and FOREX candidates worth a forward test. PAPER ONLY.

**Architecture:** A single stdlib-only Python harness in `research/bond_forex_challenge/` loads the 48-file daily OHLC panel from `data/cache/hub_scan/`, implements each challenger as a pure function over the panel (signal on close t, fill at open t+1, costs charged round-trip), and scores every challenger with the same statistics the hub audit uses: entry-date clustered t, split-half sign stability, block bootstrap CI, and comparison against a same-class buy-and-hold baseline. A second script re-derives per-class leaders from `docs/strategy_hub/trade_log.csv`. The report generator emits the final markdown with every claim carrying window, n, mean, clustered t, win rate, split-half means, and data mtimes.

**Tech Stack:** Python 3 stdlib only (`csv`, `math`, `statistics`, `json`, `os`, `random`, `datetime`). No pandas, no numpy, no network calls.

---

## Data anchors (verified 2026-12-04, quote these in the report)

| Fact | Value |
|---|---|
| Hub payload | `docs/strategy_hub/strategies_hub.json`, generated_at `2026-12-04T14:50:22.845820+00:00` |
| Trade log | `docs/strategy_hub/trade_log.csv`, 50,432 records, sha256 prefix `cf6e8f216b959635` |
| Duplicate records | 4,382 (FUTURES alone: 4,072, mostly FU-01 replay) |
| BOND class | 1,538 trades, **2 symbols**, mean −0.0815%, clustered t −1.08, PF 0.921, WR 44.9%, 7 ELIMINATED / 2 RETIRED / 3 ACCUMULATING |
| FOREX class | 5,720 trades, 8 symbols, mean −0.0303%, clustered t −0.185, PF 0.959, WR 49.4%, 8 ELIMINATED / 4 OBSERVE / 2 ACCUMULATING / 1 CANDIDATE |
| FUTURES class | 24,269 records, clustered t 1.334 (noisiest n on the board) |
| Panel columns | `Date,Adj Close,close,high,low,open,volume` |
| Panel coverage | SPY 1993-01-29+, FX pairs 1996-10-30+, bond ETFs (TLT/IEF/LQD/SHY) 2002-07-30+, HYG 2007-04-11+ |

---

## File structure

- Create `research/bond_forex_challenge/panel.py` — CSV loader, trading-day alignment, forward/backward fill policy (fill only across missing days, never across the start), return helpers.
- Create `research/bond_forex_challenge/stats.py` — entry-date clustered t, split-half, PF, win rate, block bootstrap (by calendar month), cost application.
- Create `research/bond_forex_challenge/challengers.py` — one function per challenger, each returning a list of trade dicts (`entry_date, exit_date, symbol, side, gross_pct`).
- Create `research/bond_forex_challenge/baselines.py` — buy-and-hold per symbol and per class; BH-SPY/QQQ/GLD/BTC/NVDA/MSFT.
- Create `research/bond_forex_challenge/leaders.py` — re-derive per-class hub leaders from `trade_log.csv` (dedup by outcome key, cluster by entry date).
- Create `research/bond_forex_challenge/run_challenge.py` — runs everything, writes `research/bond_forex_challenge/results.json` with mtimes and all statistics.
- Create `research/bond_forex_challenge/render_report.py` — reads `results.json`, writes the final deliverable markdown.
- Create `research/bond_forex_benchmark_challenge_2026-12-04.md` — the deliverable (generated).
- Do NOT touch: `tools/strategy_hub.py`, `docs/strategy_hub/*`, any `submissions/*.json`, `data/cache/hub_scan/*`.

---

### Task 1: Scaffold the harness and pin the data

**Files:** Create `research/bond_forex_challenge/panel.py`, `research/bond_forex_challenge/stats.py`

- [ ] Load every `data/cache/hub_scan/*_1d.csv` with `csv.DictReader`, parse `Date` as `datetime.date`, keep `open/high/low/close/volume` as floats.
- [ ] Record each file's `mtime` (UTC ISO) in a dict; the report must print it per dataset used.
- [ ] Implement `align(series_by_symbol)` on the union of dates; assert no symbol has a gap longer than 10 trading days without recording it.
- [ ] Implement in `stats.py`:
  - `clustered_t(values_by_entry_date)` — mean of entry-date cluster means, divided by `sd/sqrt(n_clusters)` (same definition as `tools/hub_pick_audit.py:stats()`).
  - `split_half(values_by_entry_date)` — split on median entry date, return first/second mean, t, and `sign_stable`.
  - `pf`, `win_rate`.
  - `block_bootstrap_ci(values_by_month, reps=2000, seed=20261204)` — resample months with replacement, return 2.5/97.5 percentiles of the mean.
- [ ] Sanity check: feed the harness the SPY daily returns and confirm mean daily return ≈ 0.04%/day over 1993–2026 and that the bootstrap CI covers it.

### Task 2: Re-derive the hub's per-class leaders

**Files:** Create `research/bond_forex_challenge/leaders.py`

- [ ] Read `docs/strategy_hub/trade_log.csv`; group by `row_id`; drop exact duplicate records using the same outcome key as `hub_pick_audit.DUP_FIELDS` (`row_id, symbol, entry_utc, exit_utc, side, gross_pct, net_pct, exit_reason, hold_days`).
- [ ] For each row compute: n, n_dedup, clusters, mean net %, clustered t, PF, WR, split-half means.
- [ ] Join `asset_class` from `strategies_hub.json` (read only, no writes).
- [ ] Output the per-class leaderboard sorted by clustered t after dedup, plus the top row per class. Expected leaders to confirm: FU-01 (FUTURES), FX-10 (FOREX), ET-12 (ETF), MC-08 (MEMECOIN), OP-10 (OPTIONS).
- [ ] Assert the recomputed BOND/FOREX class aggregates match `audit_summary.json` (1,538 / 5,720 trades; clustered t −1.08 / −0.185) within rounding; abort if not, and print the mismatch.

### Task 3: Baselines

**Files:** Create `research/bond_forex_challenge/baselines.py`

- [ ] Buy-and-hold each symbol over the challenger's exact sample window (same first/last date), long-only, no costs (it is the benchmark, not a strategy).
- [ ] Class baselines: BOND = 50/50 TLT+IEF (or the 2 symbols the hub actually trades, taken from the trade log); FOREX = equal-weight long the 8 pairs in the panel (document that this is a USD-short basket, not a neutral baseline).
- [ ] BH-SPY, BH-QQQ, BH-GLD, BH-BTC, BH-NVDA, BH-MSFT over their full panel history.
- [ ] Report each baseline with window, n days, annualised %, and its own clustered t of monthly returns (so the challenger is compared on the same statistic).

### Task 4: Challenger batch A — calendar/event anomalies

**Files:** Create `research/bond_forex_challenge/challengers.py`

Each challenger is pre-declared with ONE parameter set (no sweeps). Signal on close t, fill at next open, fixed horizon exit, cost charged round-trip.

- [ ] `turn_of_month(k=3)` — long SPY from the open after the last trading day of the month, exit after 3 sessions, 5 bps (this is the honest full-history benchmark version of HERMES-N07; do not tune k, and note hermes's 2% stop version separately).
- [ ] `weekend_effect()` — long SPY from Friday close to Monday close (fill at Monday open is not possible with daily-only fills; use close-to-close and state the fill assumption).
- [ ] `month_end_fx()` — short GBPUSD/EURUSD on the last 2 days of the month (month-end rebalancing flow), 4 bps.
- [ ] For each: run over the full panel history AND over 2019-01-01+ (out-of-sample-ish sub-window), report n, mean, clustered t, WR, split-half, bootstrap CI, and vs BH-SPY.

### Task 5: Challenger batch B — trend/momentum

**Files:** Extend `research/bond_forex_challenge/challengers.py`

- [ ] `ts_momentum_12_1(symbols)` — long each symbol when its 12-month return skipping the last month is positive, else cash; monthly rebalance; 8 bps ETF / 4 bps FX.
- [ ] `dual_momentum()` — GEM: hold the best of SPY/IEF/GLD by 12-1 if its 12-1 > 0, else SHY; monthly; 8 bps.
- [ ] `fx_cross_sectional_momentum()` — each month, long the top-2 and short the bottom-2 of the 8 FX pairs by 3-month return; 4 bps per leg.
- [ ] `donchian_breakout(symbols, n=55)` — long on a 55-day high, exit on a 20-day low; 8 bps.
- [ ] Report every one against its own buy-and-hold and against the class baseline, with split-half stability.

### Task 6: Challenger batch C — vol/carry/relative strength

**Files:** Extend `research/bond_forex_challenge/challengers.py`

- [ ] `vxx_contango_short()` — short VXX while VIX < VIX3M (contango), flat otherwise; daily mark; 10 bps; report the 2018-02-05 vol spike separately (it is the whole tail).
- [ ] `vix_term_fade()` — long SPY when VIX/VIX3M > 1.10 (backwardation panic), exit when ratio < 0.95; 5 bps.
- [ ] `credit_risk_appetite()` (BOND) — long HYG / short IEF when HYG's 20-day return > IEF's, else the reverse; weekly rebalance; 6 bps BOND.
- [ ] `flight_to_quality()` (BOND) — long TLT when SPY 5-day return < −3%, exit after 10 sessions; 6 bps.
- [ ] `duration_momentum()` (BOND) — long TLT when TLT 12-1 > 0 else SHY; monthly; 6 bps.
- [ ] `sector_rotation_proxy()` — documented as PARTIAL: the panel has no sector ETFs, so use SPY/QQQ/IWM/GLD relative strength and state the limitation explicitly.
- [ ] `time_of_day()` / `overnight_intraday_split()` — daily bars cannot separate open→close from close→open fills for a strategy that trades intraday; implement the overnight (close→open) and intraday (open→close) decomposition as return components and mark it DESCRIPTIVE, not a tradeable challenger.

### Task 7: Apply the survival gate

**Files:** Extend `run_challenge.py`

A challenger "survives" only if ALL of:
- [ ] no duplicate records (challengers generate none by construction; assert),
- [ ] entry-date clustered t ≥ 2.0,
- [ ] split-half sign stable AND both halves' means positive,
- [ ] bootstrap 95% CI lower bound > 0,
- [ ] beats its same-class buy-and-hold baseline (excess mean > 0), not merely zero,
- [ ] survives at 2× cost.

- [ ] Print the survival table. If nothing survives, the report says so; do not promote an in-sample winner.

### Task 8: BOND/FOREX pre-registration cards

**Files:** Add the card data to `results.json`

For each candidate state: id, rule, side, horizon, cost assumption (BOND 6 bps, FOREX 4 bps per `PROTOCOL.md` §3), required n (100 minimum, matching the hub's FORWARD rung), sample window available, and a falsifier.

- [ ] BOND-1 duration carry: long TLT / short SHY when the TLT-SHY 12-1 spread > 0.
- [ ] BOND-2 credit risk appetite: long HYG / short IEF on HYG relative momentum.
- [ ] BOND-3 flight to quality: long TLT after a 5-day SPY drawdown > 3%.
- [ ] FOREX-1 trend: 55/20 Donchian on the 8 pairs.
- [ ] FOREX-2 carry: needs an interest-rate feed that is NOT in the panel; card must be `BLOCKED_ON_DATA` with the exact feed named.
- [ ] FOREX-3 mean reversion: 200-day z-score fade on the 8 pairs.
- [ ] FOREX-4 month-end rebalancing.
- [ ] Each card's falsifier must be mechanically checkable (e.g. "mean net ≤ 0 after removing the top symbol-month" or "clustered t < 2 at n = 100").

### Task 9: Render the report

**Files:** Create `research/bond_forex_challenge/render_report.py`, generate the deliverable

- [ ] Section 1: challenger table vs hub leaders + baselines (every row with window, n, mean, clustered t, WR, split-half, bootstrap CI, data file mtime).
- [ ] Section 2: BOND/FOREX pre-registration cards.
- [ ] Section 3: "What would falsify this" per claim.
- [ ] Section 4: exact reproduction commands.
- [ ] Header states hub `generated_at` and trade-log sha so the numbers are tied to a snapshot.
- [ ] Verify: re-run `python3 research/bond_forex_challenge/run_challenge.py` and confirm the report regenerates byte-identically (bootstrap seeded).

---

## Constraints checklist (every task)

- Read-only on `tools/`, `docs/strategy_hub/`, `data/cache/hub_scan/`.
- Never run `check_active_picks.py` or `smart_picks_engine.py`.
- Stdlib only; scratch code only under `research/bond_forex_challenge/`.
- Paper only; no git push; no destructive git.
- Any claim without window, n, mean, clustered t, WR, split-half, and file mtime does not go in the report.

## Out of scope

- Intraday time-of-day effects (the panel is daily; state as not testable).
- Real carry without an interest-rate feed (card stays BLOCKED_ON_DATA).
- Options strategies (no option chain in the panel).
- Promoting anything to the hub; the report is advisory only.
