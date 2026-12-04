# Pod B - `short_ex_luxalgo` - results - 2026-12-03

**Status:** read-only. No orders, no DB writes, no scanners, trainers, bots or servers. Only
[`trading_scan/pod_b_short_ex_luxalgo.py`](../trading_scan/pod_b_short_ex_luxalgo.py) (new, `--selftest`
PASSED) was run. It reuses the crypto scan's own collector
([`trading_scan/crypto_scan.py`](../trading_scan/crypto_scan.py)) and metrics module
([`trading_scan/asset_class_scan.py`](../trading_scan/asset_class_scan.py)) - no metric or source
definition was re-implemented.

Pre-registration: Pod B in [`updates/2026-12-03-extensive-scan-synthesis.md`](2026-12-03-extensive-scan-synthesis.md).
Input scan: [`updates/2026-12-03-extensive-scan-crypto.md`](2026-12-03-extensive-scan-crypto.md).
Pod A (which failed): [`updates/2026-12-03-pod-a-forward-trust-gate.md`](2026-12-03-pod-a-forward-trust-gate.md).

Pod A's failure mode was a **ledger-only, non-intrabar** measurement on a time split that collapsed into
two resolution days. Pod B therefore does not reuse Pod A's approach: it re-resolves every pick
intrabar-true from real OHLC bars and never treats a ledger PnL as an outcome.

---

## 1. Data used

| source | path | rows read | crypto | closed with PnL | after dedupe |
|---|---|---|---|---|---|
| dashboard | `audit_dashboard/data/dashboard_data.json` | 0 | 0 | 0 | **MISSING** |
| alpha_engine | [`alpha_engine/data/closed_picks.json`](../alpha_engine/data/closed_picks.json) | 2,229 | 1,833 | 1,831 | 1,814 |
| mercury2 | [`mercury2/data/closed_picks.json`](../mercury2/data/closed_picks.json) | 469 | 469 | 466 | 466 |
| kimi | [`KIMI_RISEOFTHECLAW/data/closed_picks.json`](../KIMI_RISEOFTHECLAW/data/closed_picks.json) | 2,454 | 1,709 | 1,709 | 1,266 |
| ml_battleground `system_a_filter` | `ml_battleground/system_a_filter/data/closed_picks.json` | 19 | 19 | 19 | 19 |
| ml_battleground `system_b_regime` | `ml_battleground/system_b_regime/data/closed_picks.json` | 19 | 19 | 19 | 19 |
| ml_battleground `system_c_deeplearn` | `ml_battleground/system_c_deeplearn/data/closed_picks.json` | 5 | 5 | 5 | 5 |
| ml_battleground `system_d_carry` | `ml_battleground/system_d_carry/data/closed_picks.json` | 0 | 0 | 0 | 0 |
| ml_battleground `system_e_momentum` | `ml_battleground/system_e_momentum/data/closed_picks.json` | 0 | 0 | 0 | 0 |
| ml_battleground `system_f_clawsofdoom` | `ml_battleground/system_f_clawsofdoom/data/closed_picks.json` | 627 | 10 | 10 | 10 |
| ml_battleground `ensemble` | `ml_battleground/ensemble_data/closed_picks.json` | 8 | 8 | 8 | 8 |
| **pooled** | | | | | **3,607** |

Same sources, classification (`crypto_scan.is_crypto`), PnL extraction and dedupe key
`(symbol, direction, timestamp, source_system)` as the crypto scan.

### The population is smaller than the crypto scan's - stated plainly

The crypto scan pooled **5,432** crypto rows; this run pools **3,607**. Two causes, both visible:

- **`audit_dashboard/data/dashboard_data.json` does not exist in this checkout.** It is an untracked
  build artefact; `audit_dashboard/data/` holds no file with a `picks.recent_closed` payload. The only
  `dashboard_data.json` anywhere in the repo is a 4 KB aggregator file
  (`signal_aggregator/data/dashboard_data.json`, 2026-11-19) with no closed-pick rows - using it would
  be substituting a different dataset, so it was not used.
- `alpha_engine/data/closed_picks.json` and `KIMI_RISEOFTHECLAW/data/closed_picks.json` were rewritten
  at 18:23 today (2026-12-03), after the crypto scan was produced.

**Consequence:** the 652 SHORT / 217 ex-luxalgo population that triggered Pod B cannot be reproduced
here. This pod runs on **112 SHORT / 95 ex-luxalgo**. The SHORT dashboard-only cohort (495 of the
scan's 652) is entirely absent, so this is not the same sample. The verdict below is about the
ex-luxalgo SHORT effect as it exists in the available sources - it can neither confirm nor refute the
scan's n=217 slice numerically.

---

## 2. n before and after the `luxalgo_confluence` exclusion

| step | n |
|---|---|
| crypto closed picks, all directions (deduped) | 3,607 |
| SHORT (deduped) | **112** |
| ... excluded `luxalgo_confluence` (as `source_system` **or** `strategy`) | **95** (17 removed) |
| distinct symbols after exclusion | 37 |
| distinct strategies after exclusion | 20 |
| distinct `source_system` values after exclusion | 11 |

Ledger metrics for context (not the outcome measure):

| population | n | WR | PF | avg PnL | median | Wilson lo | boot CI (seed 42) |
|---|---|---|---|---|---|---|---|
| SHORT all (ledger) | 112 | 0.438 | 0.216 | -1.268 | -0.018 | 0.349 | [-1.833, -0.708] |
| SHORT ex luxalgo (ledger) | 95 | 0.390 | 0.213 | -1.492 | -0.037 | 0.298 | [-2.178, -0.849] |

On the available sources the SHORT cohort is **negative on the ledger**, with or without luxalgo.
This is the opposite sign to the crypto scan's +0.593, which is dominated by the missing dashboard rows.

---

## 3. Intrabar-true re-resolution

### Method

- Bars: free public **daily** OHLC via yfinance (`<BASE>-USD` for `<BASE>USDT`), 15 s timeout.
  A fetch failure is **UNMEASURED**, never filled with synthetic data.
- No lookahead: only bars **strictly after** the pick timestamp are used.
- Entry: the pick's `entry_price` when present, else the **next bar's open**.
- Per bar, oldest first: a gap at the open decides first (a bar opening beyond a level fills at the
  open, and the stop is assumed when both are gapped); then **SL before TP inside the same bar**
  (pessimistic); then TP; then TIME_EXIT at the horizon close.
- Horizon: the pick's own horizon (`hold_days`, else bar fields) if present, else **20 bars**.
- PnL % with the direction sign: SHORT `(entry - exit) / entry * 100`.
- Levels on the wrong side of the fill are ignored (a short cannot lose on a target above the entry).

### Coverage

| outcome | n |
|---|---|
| SHORT ex luxalgo | 95 |
| re-resolved | **73** |
| NO_BARS (no yfinance series) | 19 |
| no timestamp on the pick | 3 |

Tickers with no series: `APT-USD`, `KAT-USD`, `ROBO-USD`, `STO-USD`, `SUI-USD`, `TAO-USD`, `U-USD`
(7 of 35 tickers requested). The 19 NO_BARS picks are **UNMEASURED** - they are excluded, not counted
as wins or losses. Because only 73 of 95 resolve, the re-resolved set is a subset, and the 22 missing
picks could move the result; the direction of that bias is unknown.

### Ledger vs replay agreement

| measure | value |
|---|---|
| n compared | 73 |
| same win/loss sign | 44 |
| **agreement** | **60.3%** |
| **flips (ledger win -> replay loss)** | **10** |

The flips:

| symbol | strategy | source | ledger PnL | replay PnL | replay status |
|---|---|---|---|---|---|
| FETUSDT | clone_hl_copy_lb_None | alpha_engine | +0.013 | -1.750 | SL_HIT |
| BTCUSDT | inverse_ml_enhanced_BTCUSDT_15m_D | alpha_engine | +0.035 | -0.880 | SL_HIT |
| LINKUSDT | macd_crossover | alpha_engine | +0.030 | -2.000 | SL_HIT |
| ETHUSDT | macd_crossover | alpha_engine | +0.030 | -2.000 | SL_HIT |
| AVAXUSDT | macd_crossover | alpha_engine | +0.030 | -2.000 | SL_HIT |
| ADAUSDT | macd_crossover | alpha_engine | +0.030 | -2.000 | SL_HIT |
| DOTUSDT | macd_crossover | alpha_engine | +0.030 | -2.000 | SL_HIT |
| AAVEUSDT | macd_crossover | alpha_engine | +0.030 | -2.000 | SL_HIT |
| ZECUSDT | macd_crossover | alpha_engine | +0.030 | -2.000 | SL_HIT |
| XRPUSDT | volume_climax_reversal | mlbg_system_b_regime | +1.100 | -0.875 | SL_HIT |

Eight of the ten flips are one strategy (`macd_crossover`) whose ledger records a uniform +0.030
win and whose replay hits the stop. A ledger that is 40% wrong on sign - and wrong in the
optimistic direction - cannot be used as the outcome measure. That is the core justification for
this pod.

---

## 4. Gates on the re-resolved SHORT ex-luxalgo set

| metric | value |
|---|---|
| n | 73 |
| WR | 0.397 |
| PF | 1.391 |
| mean PnL | +0.832 |
| median | -2.000 |
| payoff | 2.110 |
| Wilson lower (95%) | 0.293 |
| bootstrap CI on mean (2,000 resamples, seed 42) | **[-0.702, +2.528]** |
| thirds (chronological, mean PnL) | [-3.231, -1.316, +6.793] -> **1/3 positive** |

| gate | requirement | measured | verdict |
|---|---|---|---|
| G1 | n >= 100 | 73 | **FAIL** |
| G2 | Wilson lower > 50% | 0.293 | **FAIL** |
| G3 | bootstrap CI excludes 0 | [-0.702, +2.528] | **FAIL** |
| G4 | >= 2/3 thirds positive | 1/3 | **FAIL** |

### Robustness gates

| check | top item | share | ex-it n | WR | Wilson | avg | boot CI (42) | thirds |
|---|---|---|---|---|---|---|---|---|
| ex-top-strategy | `macd_crossover` | 11/73 (15.1%) | 62 | 0.419 | 0.305 | +1.092 | [-0.769, +2.862] | 1/3 |
| ex-top-symbol | `BTCUSDT` | 9/73 (12.3%) | 64 | 0.328 | 0.226 | -0.386 | [-1.771, +1.087] | 1/3 |

Both robustness checks **FAIL** as well.

### Per asset class

Not applicable: every pick is CRYPTO (the population is crypto by construction). There is no second
class to compare, so no per-class table is reported.

---

## 5. Concentration

Concentration is **not** the problem this time - no strategy or symbol dominates:

- the largest strategy is `macd_crossover` at 11/73 (15.1%), the largest symbol `BTCUSDT` at 9/73 (12.3%);
- but the positive mean PnL is carried by a few large wins: `prediction_market_consensus` (n=6,
  WR 1.000, avg +16.1) and `atr_percentile_gate_scanner` (n=2, avg +19.6). Removing `BTCUSDT` flips
  the mean to -0.386. The median pick is -2.0 and the payoff is 2.11: this is a fat-tail profile on
  n=73, exactly the shape that a bootstrap CI cannot distinguish from noise at this size.

---

## 6. Benchmarks

### Crypto LONG cohort, same sources, same period

| cohort | n | WR | avg PnL | median | Wilson lo | boot CI (42) |
|---|---|---|---|---|---|---|
| LONG all | 3,495 | 0.316 | -0.506 | -2.00 | 0.301 | [-0.673, -0.339] |
| LONG ex luxalgo | 3,495 | 0.316 | -0.506 | -2.00 | 0.301 | [-0.673, -0.339] |

The LONG book is unambiguously negative (boot CI entirely below 0), so the SHORT cohort's re-resolved
mean (+0.832) is better than LONG by roughly +1.34 points. That comparison is **not** a pass for
SHORT: SHORT's own CI [-0.702, +2.528] still excludes nothing, and the LONG result says the long book
loses, not that the short book wins.

### Buy-and-hold BTC-USD over each pick's holding window

For each re-resolved pick, BTC-USD's return over the same bar window was subtracted from the pick's
PnL:

| measure | value |
|---|---|
| n | 21 |
| mean excess | +16.111 |
| median excess | +16.587 |
| boot CI (42) | [+10.676, +21.453] |

**This is a simple excess, not a full beta-adjusted test.** It compares each pick to holding BTC over
the same window, with no beta estimation, no hedge construction and no funding. It says the SHORT
cohort's replay outperformed buy-and-hold BTC over those windows - but the sample is only the 21 picks
whose windows could be aligned to BTC bars, and a short strategy in a falling BTC window will always
show a large positive excess. It is not evidence of skill.

---

## 7. Verdict

**INSUFFICIENT_N** - n=73 re-resolved SHORT ex-luxalgo picks (< 100), WR 0.397, Wilson lower 0.293,
bootstrap CI [-0.702, +2.528], 1/3 thirds positive. Every gate fails: G1, G2, G3, G4, ex-top-strategy
and ex-top-symbol.

The honest summary is **not** "the SHORT edge is real but undersampled", and not "it is dead":

- the ledger says the SHORT cohort is **negative** (-1.49 avg) on the available sources;
- the intrabar replay says the mean is **+0.83** but with a median of -2.0 and a CI spanning zero,
  carried by 8 wins out of 73;
- the ledger agrees with the replay on only **60%** of picks, with 10 win->loss flips, 8 of them one
  strategy with a suspiciously uniform +0.030 ledger win;
- the population that triggered the pod (652/217, dashboard-dominated) is **not available** in this
  checkout, so this run cannot reproduce or refute it.

**No PASS, therefore no 90-day forward paper is described or started.** If the pod is revisited, the
one change worth pre-registering first is restoring `audit_dashboard/data/dashboard_data.json` (or a
committed snapshot of it), because without the dashboard rows the SHORT cohort is 112 picks, not 652,
and no gate can be decided.

---

## Open questions

- **Missing dashboard data:** the scan's SHORT pass rests on 495 dashboard rows; none exist here. A
  committed snapshot of `dashboard_data.json` would make this pod reproducible.
- **Bar granularity:** resolution uses **daily** bars, so the pessimistic same-bar tie-break is
  applied at daily resolution - coarser than the picks' 4h/15m horizons. Intraday bars would resolve
  more picks exactly but are outside the free-daily-bars constraint of this pod.
- **Costs:** all PnL is gross. Fees/slippage were not applied; the protocol requires costs x2 before
  any promotion.
- **19 NO_BARS picks** (7 tickers with no yfinance series) are unmeasured; a different bar source
  could change n and the mean in an unknown direction.
