# Pod B rerun - `short_ex_luxalgo` on the committed snapshot - 2026-12-03

**Status:** read-only. No orders, no DB writes, no scanners, trainers, bots or servers. Only
[`trading_scan/pod_b_rerun.py`](../trading_scan/pod_b_rerun.py) (new, `--selftest` PASSED) was run.
It reuses the crypto scan's own classification, PnL extraction and dedupe
([`trading_scan/crypto_scan.py`](../trading_scan/crypto_scan.py)) and the metrics module
([`trading_scan/asset_class_scan.py`](../trading_scan/asset_class_scan.py)) - no metric or source
definition was re-implemented.

First run: [`updates/2026-12-03-pod-b-short-ex-luxalgo.md`](2026-12-03-pod-b-short-ex-luxalgo.md)
(INSUFFICIENT_N, n=73, because `audit_dashboard/data/dashboard_data.json` was absent).
Pre-registration: Pod B in [`updates/2026-12-03-extensive-scan-synthesis.md`](2026-12-03-extensive-scan-synthesis.md).
Input scan: [`updates/2026-12-03-extensive-scan-crypto.md`](2026-12-03-extensive-scan-crypto.md).
Protocol: [`updates/2026-12-03-extensive-scan-protocol.md`](2026-12-03-extensive-scan-protocol.md).

---

## 1. Snapshot provenance

| field | value |
|---|---|
| path | `audit_dashboard/data/dashboard_data.snapshot-2026-12-03.json` |
| branch / commit | `subq/ml-scan-2026-12-03` / `d12a4016e2f2` |
| size | 27,259,962 B |
| sha256 | `190b6118928ef7c86cebe207f6bb6c51593fb05fcbe803b3c3f023a8adbec9b8` |
| `generated_at` (payload) | 2026-12-03T22:00:26.155975+00:00 |
| rows consumed | `picks.recent_closed` = 3,500 (streamed one row at a time; `picks.active` = 17 not used) |
| repo sha in metadata | `7352b4ee52dbc9f2d368a41aa848982246b0371e` |

The file was read from the committed object with `git show` (no branch switch, no stash, no checkout
change). `ijson` is not installed, so the read is a stdlib bounded reader: 1 MB chunks, locate
`"recent_closed": [`, then `json.JSONDecoder.raw_decode` one object at a time. Peak memory was ~155 MB
RSS for the whole run (including pandas/yfinance).

---

## 2. Population - before and after the `luxalgo_confluence` exclusion

Same classification (`crypto_scan.is_crypto`), PnL extraction (`crypto_scan.pnl_of`) and dedupe key
`(symbol, direction, timestamp, source_system)` as the crypto scan. From the snapshot alone:

| step | n | original (crypto scan, 6 sources) | first Pod B run (dashboard absent) |
|---|---|---|---|
| crypto closed picks, all directions (deduped) | 1,723 | 5,432 | 3,607 |
| SHORT (deduped) | **512** | **652** | **112** |
| ... excluded `luxalgo_confluence` (as `source_system` **or** `strategy`) | **135** (377 removed) | **217** (435 removed) | **95** (17 removed) |
| distinct symbols after exclusion | 17 | - | 37 |
| distinct strategies after exclusion | 10 | - | 20 |
| distinct `source_system` values after exclusion | 7 | - | 11 |

- The 377 excluded SHORT picks are all `strategy = luxalgo_confluence` on `source_system =
  luxalgo_filters` (one strategy, one source).
- SHORT ex-luxalgo by source system: `super_signals` 48, `battleground` 45, `alpha_engine` 17,
  `copy_trader_clones` 16, `mega_mutation` 5, `mutation_lab` 3, `dna_rapid_fire_mutations` 1.
- SHORT ex-luxalgo by timeframe: SWING 70, INTRADAY 52, POSITION 13.
- No duplicate rows were removed inside the snapshot (`dupes_removed` = 0): the dashboard payload is
  already unique on that key.

**Why 512/135 and not 652/217:** the scan pooled six sources; the snapshot is the dashboard payload
only, and it was generated at 22:00Z today, so it is a different cut of the same book. It is larger
than the first Pod B run's dashboard-less population (112/95) but smaller than the scan's pooled one
(652/217). The ex-luxalgo SHORT fraction is similar in all three (26%, 33%, 85%) with very different
absolute sizes - the scan's pool was dominated by non-dashboard rows and the first run had no
dashboard rows at all.

Ledger metrics for context (not the outcome measure):

| population | n | WR | PF | avg PnL | median | Wilson lo | boot CI (2000, seed 42) |
|---|---|---|---|---|---|---|---|
| SHORT all (ledger) | 512 | 0.578 | 1.769 | +0.794 | +1.331 | 0.535 | [+0.493, +1.111] |
| SHORT ex luxalgo (ledger) | 135 | 0.585 | 1.488 | +0.412 | +0.858 | 0.501 | [-0.071, +0.876] |

The ledger for SHORT is positive here (the scan found +0.593 for all SHORT; the first run found
-1.27 because it had no dashboard rows). The ex-luxalgo ledger bootstrap still straddles 0.

---

## 3. Intrabar-true re-resolution

### Method

- Bars: free public **daily** OHLC via yfinance (`<BASE>-USD` for `<BASE>USDT`), 15 s timeout.
  One fetch per ticker, spanning **every** pick on that ticker (min pick - 2 days to max pick +
  40 days). A fetch failure is **UNMEASURED**, never filled with synthetic data.
- No lookahead: only bars **strictly after** the pick timestamp are used.
- Entry: the pick's `entry_price` when present, else the **next bar's open**.
- Per bar, oldest first: a gap at the open decides first (a bar opening beyond a level fills at the
  open, and the stop is assumed when both are gapped); then **SL before TP inside the same bar**
  (pessimistic); then TP; then TIME_EXIT at the horizon close.
- Horizon: the pick's own horizon (`hold_days`, `horizon_bars`, `bars_held`) if present, else
  **20 bars**. Every SHORT ex-luxalgo row in the snapshot carries none of those fields, so all 110
  resolved picks used the 20-bar default (`trade_timeframe` exists but is not a horizon).
- PnL % with the direction sign: SHORT `(entry - exit) / entry * 100`.
- Levels on the wrong side of the fill are ignored (a short cannot lose on a target above the entry).
- **Alignment guard:** a pick whose `entry_price` is more than 25% away from the first post-pick bar
  open is `MISALIGNED_BARS` (UNMEASURED), not a number. This guard was added after a first attempt
  showed a cache bug: bars were fetched from the first pick's window and reused for every pick of
  that ticker, which replayed older picks against a truncated series and produced entry-vs-open gaps
  up to +175,000%. Those numbers were discarded; nothing from that attempt is in this report.

### Coverage

| outcome | n |
|---|---|
| SHORT ex luxalgo | 135 |
| re-resolved | **110** |
| NO_BARS (no yfinance series for that window) | 12 |
| MISALIGNED_BARS (entry not on the series) | 7 |
| no timestamp on the pick | 6 |

- Tickers with no series at all: `STX-USD`, `SUI-USD` (8 of the 12 NO_BARS; 4 each). The other 4
  NO_BARS are `SOLUSDT` 2, `BTCUSDT` 1, `ETHUSDT` 1 - picks whose post-timestamp window had no bar.
- MISALIGNED_BARS: 5 JUPUSDT and 1 ARBUSDT pick from `super_signals`/`mega_mutation` whose recorded
  entry is ~10^5 % away from the Yahoo series (the ledger's JUP price is ~0.25 while `JUP-USD` on
  Yahoo trades ~0.0002 - a 1000x scale difference). These are unmeasured, not losses.
- All 25 unmeasured picks are excluded, never counted as wins or losses. The re-resolved set is a
  subset, and the direction of that bias is unknown.
- Every resolved pick is a daily-bar resolution: 93 resolved on bar 1, 9 on bar 2, 8 on bar 3 (the
  rest had no further bars). 8 picks had both TP and SL inside the first bar, where the pessimistic
  tie-break (SL first) decided the outcome.

### Ledger vs replay agreement

| measure | value | first run |
|---|---|---|
| n compared | 110 | 73 |
| same win/loss sign | 83 | 44 |
| **agreement** | **75.5%** | 60.3% |
| **flips (ledger win -> replay loss)** | **13** | 10 |
| reverse flips (ledger loss -> replay win) | 14 | - |

The flips:

| symbol | strategy | source | ledger PnL | replay PnL | replay status |
|---|---|---|---|---|---|
| ETHUSDT | vwap_deviation_reversion_eth_v1 | battleground | +1.928 | -1.500 | SL_HIT |
| ETHUSDT | vwap_deviation_reversion_eth_v1 | battleground | +0.906 | -1.500 | SL_HIT |
| ETHUSDT | vwap_deviation_reversion_eth_v1 | battleground | +0.467 | -1.500 | SL_HIT |
| ETHUSDT | vwap_deviation_reversion_eth_v1 | battleground | +0.087 | -1.500 | SL_HIT |
| ETHUSDT | vwap_deviation_reversion_eth_v1 | battleground | +0.969 | -1.500 | SL_HIT |
| ETHUSDT | vwap_deviation_reversion_eth_v1 | battleground | +0.983 | -1.500 | SL_HIT |
| XRPUSDT | clone_hl_bybit_copy_C_R_Y_P_T_O___K_I_N_ | copy_trader_clones | +5.000 | -3.000 | SL_HIT |
| XRPUSDT | clone_hl_bybit_copy_C_R_Y_P_T_O___K_I_N_ | copy_trader_clones | +5.000 | -3.000 | SL_HIT |
| XRPUSDT | clone_hl_bybit_copy_C_R_Y_P_T_O___K_I_N_ | copy_trader_clones | +5.000 | -3.000 | SL_HIT |
| XRPUSDT | clone_hl_bybit_copy_C_R_Y_P_T_O___K_I_N_ | copy_trader_clones | +5.000 | -3.000 | SL_HIT |
| FETUSDT | clone_hl_copy_lb_None | alpha_engine | +1.331 | -1.750 | SL_HIT |
| FETUSDT | clone_hl_copy_lb_None | copy_trader_clones | +1.380 | -1.750 | SL_HIT |
| BTCUSDT | clone_hl_copy_lb_None | copy_trader_clones | +1.380 | -1.750 | SL_HIT |

The flips are concentrated: 6 are one strategy (`vwap_deviation_reversion_eth_v1`, all a uniform
-1.5% stop) and 4 are one clone with a uniform +5.000 ledger win. The reverse flips (ledger loss ->
replay win) are 14, 9 of them `strong consensus (alpha_engine, luxalgo_filters)` - so the ledger is
wrong in **both** directions, not merely optimistic. Ledger-vs-replay status crosstab: of 35 ledger
`SL_HIT` rows, 12 replayed as `TP_HIT`; of 47 ledger `TP_HIT` rows, 8 replayed as `SL_HIT`.

---

## 4. Gates on the re-resolved SHORT ex-luxalgo set

| metric | value |
|---|---|
| n | **110** |
| WR | **0.600** (66 W / 44 L) |
| PF | 2.043 |
| mean PnL | **+0.709** |
| median | +1.380 |
| payoff | 1.362 |
| Wilson lower (95%) | **0.5066** |
| bootstrap CI on mean (2,000 resamples, seed 42) | **[+0.310, +1.088]** |
| thirds (chronological, mean PnL) | [+0.415, +0.641, +1.050] -> **3/3 positive** |

| gate | requirement | measured | verdict |
|---|---|---|---|
| G1 | n >= 100 | 110 | **PASS** |
| G2 | Wilson lower > 50% | 0.5066 | **PASS** (by 0.007) |
| G3 | bootstrap CI excludes 0 | [+0.310, +1.088] | **PASS** |
| G4 | >= 2/3 thirds positive | 3/3 | **PASS** |

### Robustness gates

| check | top item | share | ex-it n | WR | Wilson | avg | boot CI (42) | thirds | gate |
|---|---|---|---|---|---|---|---|---|---|
| ex-top-strategy | `vwap_deviation_reversion_eth_v1` | 39/110 (35.5%) | 71 | 0.662 | 0.546 | +0.851 | [+0.354, +1.335] | 3/3 | **INSUFFICIENT_N** (n<100) |
| ex-top-symbol | `ETHUSDT` | 48/110 (43.6%) | 62 | 0.661 | 0.537 | +0.854 | [+0.322, +1.364] | 3/3 | **INSUFFICIENT_N** (n<100) |

Both robustness slices keep a positive Wilson lower bound and a bootstrap CI above 0, but both fall
below n=100, so neither is a winner. The pod's own robustness requirement (pre-registered: the pass
must hold with `BTCUSDT` removed too) is met on the metrics and not on the sample size.

### Sensitivities (post-hoc, NOT gates)

| variant | n | WR | avg | Wilson | boot CI (42) | thirds | verdict |
|---|---|---|---|---|---|---|---|
| costs 0.2% round-trip | 110 | 0.600 | +0.509 | 0.507 | [+0.110, +0.888] | 3/3 | PASS |
| costs 0.4% round-trip | 110 | 0.600 | +0.309 | 0.507 | [-0.090, +0.688] | 3/3 | FAIL (CI touches 0) |
| entry only if the first bar traded it, else that bar's open | 110 | 0.546 | +0.766 | 0.452 | [+0.211, +1.327] | 3/3 | FAIL (Wilson) |
| horizon by timeframe (INTRADAY 2 / SWING 10 / POSITION 20 bars) | 110 | 0.609 | +0.684 | 0.516 | [+0.290, +1.055] | 3/3 | PASS |

The pre-registered gates are **gross** PnL. With 0.4% round-trip the bootstrap CI no longer excludes
0, and with a conservative entry fill the Wilson lower bound drops below 50%. G2 is only 0.0066 above
its threshold, so the pass is real but narrow.

---

## 5. Benchmarks

### Crypto LONG cohort, same snapshot, same dedupe

| cohort | n | WR | avg PnL | median | Wilson lo | boot CI (42) |
|---|---|---|---|---|---|---|
| LONG all (ledger) | 1,211 | 0.307 | -0.925 | -1.722 | 0.282 | [-1.169, -0.676] |
| LONG ex luxalgo (ledger) | 565 | 0.285 | -1.579 | -2.239 | 0.249 | [-2.006, -1.139] |

The LONG book is unambiguously negative (CI entirely below 0). The SHORT ex-luxalgo replay mean
(+0.709) is better than LONG by ~1.6 points, but that is a comparison of a re-resolved SHORT set
against a ledger LONG set - not like-for-like, and not a pass for SHORT.

### Buy-and-hold BTC-USD over each pick's holding window (simple excess)

For each re-resolved pick, BTC-USD's return over the same bar window (entry bar open to exit bar
close) was subtracted from the pick's replay PnL:

| measure | value | first run |
|---|---|---|
| n | 110 | 21 |
| mean excess | +1.452 | +16.111 |
| median excess | +1.368 | +16.587 |
| boot CI (42) | [+0.893, +2.015] | [+10.676, +21.453] |

**This is a simple excess, not a beta-adjusted test.** It compares each pick to holding BTC over the
same window, with no beta estimation, no hedge construction and no funding. A short book in a falling
BTC window always shows a positive excess; this is not evidence of skill.

---

## 6. Concentration

- Strategies (re-resolved): `vwap_deviation_reversion_eth_v1` 39 (WR 0.487, avg +0.449),
  `strong consensus (alpha_engine, luxalgo_filters)` 36 (0.611, +0.946), `clone_hl_copy_lb_None` 19
  (0.789, +0.761), `prediction_market_consensus` 7 (1.000, +2.500),
  `clone_hl_bybit_copy_C_R_Y_P_T_O___K_I_N_` 4 (0.000, -3.000), 3 more with n<=3.
- Symbols: `ETHUSDT` 48 (43.6%), `XRPUSDT` 14, `SOLUSDT` 10, `ADAUSDT` 7, then 9 more with n<=6.
- The largest strategy is 35.5% of the set and the largest symbol 43.6%. Removing either keeps the
  mean positive (+0.851 / +0.854) but leaves n below 100.

---

## 7. Verdict

**PASS on the pre-registered gates** - n=110, WR 0.600, Wilson lower 0.5066 (> 0.50), bootstrap CI
[+0.310, +1.088] excluding 0, 3/3 thirds positive. The two robustness slices are INSUFFICIENT_N
(n=71 and n=62), and two of the three post-hoc sensitivities fail at stricter assumptions (0.4%
costs, conservative entry fill).

What the evidence supports:

- On the reproducible snapshot the ex-luxalgo SHORT cohort is **positive intrabar-true**, not just on
  the ledger: the ledger average for the same 110 picks is +0.274 and the replay +0.709.
- The population that triggered the pod is reproduced in kind (512 SHORT / 377 luxalgo / 135 ex) but
  not in size (the scan pooled 652/217 across six sources).
- The ledger agrees with the replay on only 75% of picks, with 13 wins->loss and 14 loss->win flips,
  so the ledger remains unusable as the outcome measure in either direction.

What it does not support: a class-level claim. The pass sits 0.007 above the Wilson threshold, with
43.6% of the sample on one symbol, and it does not survive n>=100 after removing the top symbol or
strategy.

### 90-day forward paper (described only - not started)

If the pod is promoted, the pre-registered forward test (V1 in the crypto scan) would be: SHORT-only
crypto signals excluding `luxalgo_confluence`, flat 1 unit per pick, no leverage, every pick resolved
intrabar-true from real bars with the same pessimistic tie-break, for 90 days. Acceptance: n>=100
intrabar-true closes, Wilson lower > 50%, bootstrap CI excluding 0, all after 2x costs, plus a
positive information ratio vs BTC buy-and-hold. Kill criteria: fewer than 60 closes by day 90, or
Wilson lower <= 50% with boot upper < +0.10, or the ex-top-strategy slice NO_EDGE at n>=50, or the
net-of-costs mean turning negative. Given the 0.4% cost result above, the cost model is the first
thing that forward test would settle. Nothing was started.

---

## 8. One-line comparison with the first Pod B run

First run (no dashboard data): INSUFFICIENT_N, n=73 re-resolved, WR 0.397, avg +0.832, Wilson 0.293,
CI [-0.702, +2.528], 1/3 thirds, agreement 60.3% - this run (committed snapshot): **PASS**, n=110,
WR 0.600, avg +0.709, Wilson 0.507, CI [+0.310, +1.088], 3/3 thirds, agreement 75.5%, robustness
slices INSUFFICIENT_N.

---

## Open questions

- **Snapshot vs pooled scan:** the snapshot is dashboard-only (512 SHORT) while the scan pooled 652
  from six sources. Re-running with the other five sources at their 22:00Z state would test whether
  the pass is dashboard-specific.
- **Bar granularity:** resolution uses **daily** bars against 4h/15m picks. Intraday bars would
  resolve more picks exactly but are outside the free-daily-bars constraint.
- **Costs:** the gates are gross. At 0.4% round-trip the CI touches 0; the pre-promotion protocol
  requires costs x2.
- **Scale-mismatched symbols:** JUPUSDT/ARBUSDT entries are ~10^5 % off the Yahoo series (7 picks,
  unmeasured) - the ledger's price scale and Yahoo's differ. A same-source bar feed would measure
  them.
- **25 unmeasured picks** (12 NO_BARS, 7 MISALIGNED, 6 no timestamp) could move the result in an
  unknown direction.
