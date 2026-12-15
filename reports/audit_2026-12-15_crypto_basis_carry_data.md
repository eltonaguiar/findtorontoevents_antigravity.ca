# Audit — Crypto basis / carry data (read-only)

- **Date:** 2026-12-15
- **Auditor:** subagent (read-only; no repo files modified other than this report)
- **Requested by:** external quant review — precondition for new hypothesis work
- **Scope:** funding-rate / basis / carry datasets under `data/`, `reports/`,
  `coinglass_strategies/data/`, `ml_battleground/`, plus the sources and refresh paths in
  `alpha_engine/funding_rate_arb.py`, `tools/funding_rate_collector.py`,
  `tools/fetch_funding_history.py`, `data/fetch_crypto_carry.py`.
- **Method:** streaming/summary inspection only (line counts, first/last row, interval and
  duplicate histograms in `python3 json/csv/sqlite3`). No backtest executed;
  `smart_picks_engine.py` and `check_active_picks.py` were not run.

---

## 1. Inventory

### 1a. Funding-rate history (the carry substrate)

| path | size | rows | first timestamp (UTC) | latest timestamp (UTC) | interval |
|---|---|---|---|---|---|
| `data/cache/funding_history/funding_BTCUSDT.csv` | 342,001 B | 7,927 | 2019-09-10 08:00 | 2026-12-04 08:00 | 8h, 0 dup, 0 gaps >9h |
| `data/cache/funding_history/funding_ETHUSDT.csv` | 331,884 B | 7,693 | 2019-11-27 08:00 | 2026-12-04 08:00 | 8h, 0 dup, 0 gaps >9h |
| `data/cache/funding_history/funding_SOLUSDT.csv` | 298,431 B | 6,894 | 2020-09-13 16:00 | 2026-12-04 08:00 | 8h mostly (6,792), 98×2h, 3×4h regime changes |
| `data/funding_rate_archive/BTCUSDT.jsonl` | 90,169 B | 910 | 2026-04-16 00:00 | 2026-12-11 00:00 | 8h, **192 near-dup pairs <60 s apart** |
| `data/funding_rate_archive/{ETH,SOL,BNB,XRP}USDT.jsonl` | 88–91 KB each | 910 each | 2026-04-16 | 2026-12-11 | same, 192 near-dup pairs each |
| `data/funding_rate_archive_ccxt/BTCUSDT.jsonl` | 666,119 B | 6,455 | 2021-01-01 00:00 | 2026-11-22 08:00 | 8h, 0 dup |
| `data/funding_rate_archive_ccxt/{ETH,BNB,XRP}USDT.jsonl` | 654–667 KB | 6,455 each | 2021-01-01 | 2026-11-22 | 8h, 0 dup |
| `data/funding_rate_archive_ccxt/SOLUSDT.jsonl` | 675,088 B | 6,530 | 2021-01-01 | 2026-11-22 | 8h + early 4h regime |
| `data/cache/funding/{BTC,ETH,SOL}USDT_funding.json` | 67–68 KB each | 500 each | 2026-07-02 08:00 | **2026-12-15 16:00** | 8h (hours 0/8/16), 0 dup |
| `data/cache/funding/BTCUSDT_8h.json` | 785,475 B | 4,000 | 2023-04-11 00:00 | 2026-12-04 00:00 | 8h klines incl. funding column |
| `coinglass_strategies/data/coinglass.db` → `ratios` | 75,608,064 B (whole DB) | 25,720 | 2026-10-12 13:42 | 2026-12-11 13:40 | ~15 min snapshots; has `funding_rate` column |
| `ml_battleground/pilots/data/funding_carry.json` | 3,390 B | snapshot | — | 2026-03-13 10:04 | point-in-time pilot result |
| `data/funding_carry_forward.jsonl` | **0 B** | **0** | — | — | H-229 forward pod ledger, empty |
| `reports/funding_carry/funding_cache.json` | **MISSING** | — | — | — | cited as `cache` by the two reports below |
| `reports/funding_carry/funding_sign_autocorr.json` | 4,316 B | n_days 2,152 | 2021-01-01 | 2026-11-22 | derived, cache gone |
| `reports/funding_carry/funding_breakeven.json` | 7,378 B | grid | — | 2026-12-03 | derived |
| `reports/funding_carry_sensitivity_2026-11-22.json` | — | days 2,152 | — | 2026-11-22 | derived |
| `alpha_engine/data/funding_rate_picks.json` | 17,381 B | 12 picks | — | scanned 2026-11-22 | picks, not a dataset |
| `alpha_engine/data/coingecko_adv_cache.json` | 24,467 B | 990 symbols | — | 2026-11-11→**2026-12-11 12:38** | CoinGecko ADV (liquidity, not basis) |

### 1b. Basis-specific

| path | status |
|---|---|
| `data/crypto_carry_1h.csv` (default `--out` of `data/fetch_crypto_carry.py`) | **DOES NOT EXIST** (checked repo-wide) |
| `data/fetch_crypto_carry.py` | 7,770 B, mtime **2026-12-15 18:52** (written today), never run to output |
| Perp-leg daily prices | `data/cache/funding_history/ohlc_{BTC,ETH,SOL}USDT.csv` — Binance USD-M perp `fapi /klines 1d` (2,645 / 2,565 / 2,273 rows, 2019-09-08 → 2026-12-04) |
| Spot-leg daily prices | `data/cache/hub_scan/{BTC,ETH}-USD_1d.csv` — Yahoo composite, → 2026-12-15 |
| Stored basis series (any horizon) | **none found** — no `*basis*.csv/json` of perp−spot premium exists |
| CoinPaprika cache | none found |

---

## 2. Integrity findings (numbered)

1. **`data/funding_carry_forward.jsonl` is 0 bytes — the H-229 forward carry pod has
   zero observations.** The file is tracked in git; `git show
   origin/main:data/funding_carry_forward.jsonl | wc -l` = **0**, so upstream is empty
   too. Inception is `2026-11-22` (`reports/forward_pod_carry_h229.json`), i.e. 23 days
   ago, and `tools/funding_carry_forward.py --run` is invoked by **no workflow** (grep of
   `.github/workflows/` returns nothing). The pod's own judgment gate needs
   `min_n_days = 20` — at the current rate it will never open. The frozen spec and kill
   criteria exist; the data accumulation does not.

2. **`reports/funding_carry/funding_cache.json` is missing but is the declared input of
   the published carry reports.** `tools/funding_carry_breakeven.py:50` and
   `tools/funding_carry_sign_autocorr.py:116` both default to it, and
   `funding_sign_autocorr.json` records
   `"cache": ".../reports/funding_carry/funding_cache.json"` with `n_days: 2152`,
   `window: ["2021-01-01","2026-11-22"]` — a window that matches the ccxt archive
   exactly. The file is not in `git ls-files reports/funding_carry/`, so it was a
   local-only artifact that has since been deleted. **The carry breakeven / sign-
   autocorrelation reports are currently not reproducible on this machine** without
   regenerating the cache from `data/funding_rate_archive_ccxt/`.

3. **The long-history ccxt archive is 23 days stale (ends 2026-11-22) and is a manual
   one-shot, not a pipeline.** `tools/fetch_funding_history.py` is invoked by no
   workflow; its docstring says it is pulled "once". Any carry hypothesis registered
   today against this file would silently have a November cut-off, and month-boundary
   buckets (the repo's own scoring unit, 8 monthly buckets per
   `fetch_funding_history.py:6`) would be incomplete for December.

4. **The local OKX/Binance archive is 4 days behind origin, and mixes two sources into
   near-duplicate rows.** `data/funding_rate_archive/*.jsonl` last row is 2026-12-11;
   `origin/main`'s copy reaches **2026-12-15 00:00** (collector run
   `2026-12-15T01:00:17Z`, `completed success`). The local checkout (branch
   `fix/2329-disable-stale-review`) simply has not pulled. Separately, each file
   interleaves `okx` (716 rows) and `binance` (194 rows) with **192 timestamp pairs
   <60 s apart** (e.g. 2026-06-13 08:00:00.000 then 08:00:00.007) — the same funding
   event recorded twice by the failover chain. A naive `groupby(day).sum()` (which
   `tools/per_class_edge_harness.py:200` does: `df.groupby(df.index.normalize()).sum()`)
   **double-counts the days on which both sources fired**, inflating those days' carry.
   Note `per_class_edge_harness.funding_carry_daily()` prefers the ccxt archive when
   present, which avoids this — but only by path-order accident, not by a de-dup rule.

5. **SOL funding interval is not constant in the deep history.** `funding_SOLUSDT.csv`
   has 98 two-hour and 3 four-hour intervals among 6,893 transitions (Binance changed
   SOL's funding cadence). Any "bp per day" aggregation that assumes 3 prints/day will
   mis-scale those windows. BTC/ETH are pure 8h (7,926 / 7,692 intervals, zero gaps).

6. **The 1h basis/MTM pipeline (`data/fetch_crypto_carry.py`) has never produced its
   output.** `data/crypto_carry_1h.csv` does not exist anywhere in the repo. The script
   was written **today** (mtime 2026-12-15 18:52) and `updates/todos-2026-12-15.md:29`
   already marks AGENT 2 "COMPLETE (writes CSV with basis_bps, mtm_pnl, funding_pnl,
   margin_ratio, net_equity)". The code exists and declares a QA gate
   (`QA_MISALIGN_THRESHOLD_PCT = 0.5`, fail if >0.5 % of bars are off the 1h UTC
   boundary), but **there is no data artifact** — "COMPLETE" refers to the script, not
   to a usable basis dataset.

7. **No stored basis series exists at any horizon.** Basis (perp premium over spot) can
   only be approximated by joining the Binance perp daily closes
   (`data/cache/funding_history/ohlc_*.csv`, bars *open* at 00:00 UTC) against the Yahoo
   spot daily bars (`data/cache/hub_scan/*-USD_1d.csv`, bars *ending* 00:00 UTC) — a
   one-session convention mismatch that must be resolved before any basis sign is
   trusted. 1-hour basis, which any roll-timing or intraday-carry hypothesis needs, is
   unavailable until finding #6 is fixed. `alpha_engine/basis_carry.py` (cross-exchange
   Binance-vs-Bybit spread) fetches **live snapshots only** (`_fetch_binance_funding()`,
   `_fetch_bybit_funding()`), so its history is whatever the scanner happened to log.

8. **Point-in-time files are stale by months but read as current.**
   `ml_battleground/pilots/data/funding_carry.json` (2026-03-13, 9 months old),
   `alpha_engine/data/funding_rate_picks.json` (`scanned_at: 2026-11-22`, 23 days old),
   `data/cache/funding/BTCUSDT_8h.json` (ends 2026-12-04, 11 days). None carries a
   "stale" marker in the file itself.

9. **Coinglass coverage is recent-only.** `ratios` starts 2026-10-12 — ~2 months of
   funding + long/short ratios, last row 2026-12-11 (4 days behind). Useful as a
   cross-check, useless as carry history.

10. **Positive checks (no problems found):** no duplicate timestamps in any of the three
    funding-history families (`funding_history` CSVs, `archive_ccxt`, `cache/funding`);
    `funding_BTCUSDT.csv` is gap-free at exactly 8 h for 7.25 years (7,927 prints ≈
    2,642 days × 3); `cache/funding/*_funding.json` timestamps land exactly on
    00/08/16 UTC (166/167/167 each) with zero duplicates; the daily collector workflow
    `funding-rate-collector.yml` (cron `42 0 * * *`) has **six consecutive successful
    runs** 2026-12-10 → 2026-12-15.

---

## 3. Code-review notes — source and refresh paths

### 3.1 `alpha_engine/funding_rate_arb.py` — live snapshot only, not a dataset

```python
16: Data source: Binance Futures public API (premiumIndex endpoint, no auth needed)
213: def _fetch_funding_rate_history(session: requests.Session,
366:         history = _fetch_funding_rate_history(session, symbol, limit=5)
```

The scanner reads the *current* premium index plus `limit=5` recent prints (5 × 8 h ≈
40 h of history) to decide "persistently extreme". That is enough to fire a pick and
**nowhere near enough to test a carry hypothesis** — it is a signal source, not
evidence. Refresh cadence: it runs inside `audit-dashboard.yml`
(`python -m alpha_engine.funding_rate_arb`, 3-hourly cron). It writes
`alpha_engine/data/funding_rate_picks.json` (last scanned 2026-11-22).

### 3.2 `tools/funding_rate_collector.py` — daily archive, source failover, no de-dup

```python
 5: z-score x basis). This module is run DAILY VIA CRON
 6: (`.github/workflows/funding-rate-collector.yml`) and does nothing but fetch
 7: recent perp funding rates and append them to a per-symbol JSONL archive.
...
22:   1. Binance USD-M mirrors  fapi -> fapi1 -> fapi2 -> fapi3   /fapi/v1/fundingRate
23:   2. Bybit v5                /v5/market/funding/history (category=linear)
24:   3. OKX                     /api/v5/public/funding-rate-history (BASE-USDT-SWAP)
```

Cadence is right (daily cron, 6/6 recent successes, `SYMBOLS` = BTC/ETH/SOL/BNB/XRP,
`INTERVAL_LIMIT = 200`). The defect is #4 above: rows from different legs of the
failover chain are appended without an exchange key on the *time* axis, so the same
funding event lands twice (192 near-dup pairs per symbol). The docstring's own claim
that the archive "cannot score a carry cell" for depth reasons is accurate — 7.2 months
locally.

### 3.3 `tools/fetch_funding_history.py` — correct, deep, but manual

```python
4: The OKX archive in data/funding_rate_archive/ holds ~9 months, which cannot
5: score a carry cell (8 monthly buckets). ccxt is already a dependency and ...
...
52:         cursor = last + 1        # pagination terminates on short page
```

Pagination and the `--since 2021-01-01` default are sound; output is 6,455 rows/symbol
(≈2,152 days × 3 prints, exactly consistent across BTC/ETH/BNB/XRP → no missing
windows). **The gap is operational: nothing schedules it** (finding #3).

### 3.4 `data/cache/funding_history/backtest_funding_specs.py` — conventions are stated correctly

```python
5: - Daily funding series = LAST funding rate of each UTC day (16:00 UTC settlement).
6: - z_t = (r_t - mean(r_{t-21..t-1}))/std(r_{t-21..t-1}); needs >=10 prior obs.
7: - Signal at close of day t: z crosses above +1.5 (short) / below -1.5 (long);
8:   entry at OPEN of day t+1 (no lookahead).
```

No lookahead in the spec, and the 21-day rolling window is causal. This is the cleanest
convention statement in the funding stack — worth mirroring in any new hypothesis.

### 3.5 `data/fetch_crypto_carry.py` — correct design, unexecuted

```python
36: TAKER_FEE_BPS_ROUND_TRIP_MIN = 16  # 16 bps round-trip minimum per leg pair
37: QA_MISALIGN_THRESHOLD_PCT = 0.5  # fail if >0.5% bars are off the 1h UTC boundary
148:     parser.add_argument("--days", type=int, default=30,
150:     parser.add_argument("--out", default="data/crypto_carry_1h.csv",
```

Default window is only **30 days** — even once run, a 30-day 1h basis file cannot carry
a hypothesis (the repo's own standard needs ≥8 monthly buckets). It would need
`--days 365+` and a committed output to be evidence.

---

## 4. Is the data sufficient to test a carry hypothesis?

| requirement | depth available | where | verdict |
|---|---|---|---|
| Funding history ≥ 12 monthly buckets (repo's own minimum, per `fetch_funding_history.py:4`) | **7.25 y / 7,927 prints, gap-free** (BTC, ETH); 6.0 y (SOL) | `data/cache/funding_history/` | ✅ sufficient (BTC/ETH/SOL only) |
| Funding history ≥ 5 y across 5 coins (the H-228 precedent: `n_days 2152`) | **5.9 y / 6,455 prints ×5** | `data/funding_rate_archive_ccxt/` | ✅ sufficient but **23 days stale** |
| Funding history ≥ 5 y, fresh | — | — | ❌ no source is both deep and current |
| Recent funding, same-day fresh | 166 days ×3/day | `data/cache/funding/*_funding.json` | ✅ fresh, ❌ too shallow |
| Basis (perp−spot premium) history, daily | reconstructible only with a convention fix (finding #7) | `funding_history/ohlc_*` + `hub_scan/*-USD` | ⚠️ partial |
| Basis history, 1h | none | output of `fetch_crypto_carry.py` absent | ❌ |
| Cross-exchange funding spread history | none (live snapshots only) | `alpha_engine/basis_carry.py` | ❌ |
| Forward observations for the carry pod | 0 rows since 2026-11-22 | `data/funding_carry_forward.jsonl` | ❌ |

**Depth verdict:** the *funding-rate* leg is more than adequate — 7.25 years of gap-free
8h prints is well past the "8 monthly buckets" bar the repo itself set, and the H-228
2,152-day sample is reproducible from `data/funding_rate_archive_ccxt/` (modulo the
missing `funding_cache.json`, finding #2). The *basis* leg does not exist as data yet.

---

## 5. Verdict

### **PARTIALLY USABLE — funding/carry leg usable today with caveats; basis leg not usable.**

**Usable now (with stated caveats):**
- Funding-rate carry/seasonality tests over BTC/ETH/SOL, 2019-09-10 → 2026-12-04
  (`data/cache/funding_history/`): gap-free, 0 duplicates, 8h. Caveat: 11 days stale;
  SOL interval regime changes (finding #5); Binance-only (single venue).
- 5-coin carry over 2021-01-01 → 2026-11-22 (`data/funding_rate_archive_ccxt/`),
  matching the published H-228 window. Caveat: 23 days stale, must be re-fetched before
  registering anything (finding #3).
- Same-day funding prints (`data/cache/funding/*_funding.json`, last print
  2026-12-15 16:00) for live/forward checks only — 166 days is too shallow to test on.

**Missing before hypothesis work:**
1. Re-run `python3 tools/fetch_funding_history.py` (or schedule it) so the deep archive
   reaches today; and `git pull` the `funding_rate_archive` (local is 4 days behind
   origin, finding #4).
2. De-duplicate mixed-source rows in `data/funding_rate_archive/*.jsonl` by
   funding-time, or the day-sum carry series double-counts 192 events per symbol.
3. Regenerate or relocate `reports/funding_carry/funding_cache.json` (finding #2) so the
   published breakeven/autocorrelation reports are reproducible.
4. Actually run `data/fetch_crypto_carry.py --days 365` (or more) and commit
   `data/crypto_carry_1h.csv` — this is the entire basis dataset, and it does not exist
   (findings #6, #7).
5. Wire `tools/funding_carry_forward.py --run` into a workflow — the H-229 forward pod
   has 0 observations after 23 days and its judgment gate can never open (finding #1).

Until 4 is done, **no hypothesis whose predictor is *basis* or *basis×funding* can be
pre-registered** — the input does not exist on disk. A pure *funding-rate carry* hypothesis
(e.g. sign/autocorrelation/seasonality of the funding print itself) **can** be registered
today against `data/cache/funding_history/` + `data/funding_rate_archive_ccxt/`, provided
the two freshness caveats above are recorded in the registration.
