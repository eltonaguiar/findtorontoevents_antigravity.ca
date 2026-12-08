# Panel freshness: the 01:23Z regen moved six rows' latest exit backwards

**Status:** fixed in this change — a regen that would move any row's latest exit
backwards now exits non-zero, and every regen publishes a per-symbol panel
max-date table. Paper only. No orders, no capital.

## What happened

Between hub commits `6c1ab587d` (generated `2026-12-08T00:01:02Z` by the run that
started 18:12Z on 2026-12-07) and `55c23c2d0` (generated `2026-12-08T01:22:32Z`
by the run that started 01:00:31Z on 2026-12-08), one regen moved six rows' latest
exit date BACKWARDS while FX advanced a day:

| row | symbol | latest exit 00:02 -> 01:23 | trades |
|---|---|---|---|
| `BD-06` | TLT | 2026-12-07 -> 2026-12-04 | 293 -> 293 |
| `BD-07` | TLT | 2026-12-07 -> 2026-12-04 | 350 -> 350 |
| `EQ-08` | SPY | 2026-12-07 -> 2026-12-04 | 406 -> 406 |
| `ET-03` | SPY | 2026-12-07 -> 2026-12-04 | 113 -> 113 |
| `ET-05` | SPY | 2026-12-07 -> **2026-11-30** | 407 -> **406** |
| `ET-12` | SPY / GLD | 2026-12-07 -> 2026-12-04 / 2026-12-01 | 1106 -> **1105** |

Two closed trades vanished and five were re-dated:

* **lost** — `ET-05` SPY `2026-12-01..2026-12-07` `MONTH_PNL` `net=-0.64%`;
  `ET-12` GLD `2026-12-07..2026-12-07` `TIME`.
* **re-dated backwards** — the same trade, an older close:
  `BD-06` TLT entry 12-04 -> 12-03 exit 12-07 -> 12-04; `BD-07` TLT exit
  12-07 -> 12-04; `EQ-08` SPY entry 11-27 exit 12-07 -> 12-04; `ET-03` SPY
  entry 12-02 exit 12-07 -> 12-04; `ET-12` SPY entry 12-04 exit 12-07 -> 12-04.
* the same regen also dropped 455 trades from `BD-02`/`BD-04`/`BD-08`/`BD-10`
  (the `unblock_rules.py` silent drop, fixed separately). The gate below catches
  that too: `n 105/85/143/122 -> 0`.

The rows that held (`NG=F`, `GC=F`, `SI=F`, `CL=F`, `FU-*`) and the rows that
advanced (`FX-02`, `FX-09`, `FX-10` -> 2026-12-08) prove the pipeline was healthy.
Only the US equity/bond ETF panels went back, and the run looked green.

## What was missing

Nothing compared this regen's row histories with the previous regen's. The hub
JSON is the only record of what each row measured, and the exploration log kept
just the last 20 lines of the yfinance refresh — exactly the nine ETF/bond lines
(SPY, QQQ, IWM, GLD, TLT, HYG, LQD, IEF, SHY) that matter here were dropped.

## What changed

1. **`tools/panel_freshness_gate.py`** (new). Two invariants per regen:
   * **monotonic max exit** — for every row, and for every symbol inside a row,
     `max(exit_ts)` may never decrease. Row- and symbol-level checks both run:
     a row whose FX leg advanced while its SPY leg went back still fails, and the
     message names the row AND the symbol. `row_missing` and `row_emptied` are
     fatal too (a row that loses all dated trades is a history loss, not a
     refresh).
   * **panel max-date table** — per CSV in `data/cache/hub_scan/`: rows, first/last
     bar, column convention (`ohlc` / `close_only` / `missing`), sessions behind
     the newest bar in the panel, and what `panel_file()` resolves vs the freshest
     candidate (the resolver picks by row count, so it can pick the staler file).
   It writes `docs/strategy_hub/panel_freshness.json` (table + verdict + the trade
   incident: lost / re-dated backwards / re-dated forwards) and exits
   `0` pass, `1` regression, `2` cannot evaluate. A deliberate history rewrite
   needs `--allow 'ROW:SYMBOL=<written reason>'`; a reasonless allowance is
   refused.
2. **`tools/cron_explore_strategies.py`**: step `6c` runs the gate against
   `git:HEAD` before the summary, logs every line of the yfinance refresh
   (`tail=0`) instead of the last 20, and appends a
   `### Data incident — panel freshness` section (regressions, lost trades,
   re-dated trades). `main()` returns 1 when the gate fails and the script exits
   with it.
3. **`.github/workflows/strategy-exploration.yml`**: the gate step runs the
   freshness gate FIRST; on failure it restores the previous hub from HEAD so the
   older history is never published as the new board, and still commits
   `docs/strategy_hub/panel_freshness.json` + the run summary (the incident has to
   reach `main`). A final always-run step exits 1 when `freshness_ok != true`.
4. **`tests/test_panel_freshness_gate.py`**: 30 tests — timestamp shapes, row and
   symbol regressions, held/advanced pass, row emptied/missing, allowances, the
   lost-vs-re-dated split, per-row incident caps, the panel census (including the
   row-count tiebreak), and structural tests that the cron runner and the
   workflow keep the gate wired and fail the run.

## Which producer wrote the shorter SPY/TLT/GLD series

**Named: the exploration job's own yfinance refresh, `tools/cron_explore_strategies.py`
step 1. Its *input* was short — the download returned the full 1993..2026-12-04
series for those tickers while the same run's FX and futures downloads carried
2026-12-07/2026-12-08.** No repo producer wrote a short range.

The panel has six writers, with five different conventions:

| writer | symbols | range policy | columns | runs | can shorten the panel? |
|---|---|---|---|---|---|
| `tools/cron_explore_strategies.py` | 29 (`SPY`..`SPX`) | yfinance `period=max` | `Date,open,high,low,close,volume`, `index=False` | every 6h (strategy-exploration) | yes — writes whatever Yahoo returns, verbatim, with no monotonic guard before this change |
| `tools/eq_forward_tracker.py` | `AAPL,MSFT,NVDA,SPY,QQQ` | `period=max`; `--fetch` rewrites all five | `Date` index + lowercase OHLCV | daily 05:47Z (eq-forward-tracker) | yes — a second full rewrite of SPY/QQQ, in a different job |
| `tools/forward_tracker.py` | 18 (`NVDA`..`VXX`) | `period=max`, only when the file is missing | `Date` index + lowercase OHLCV | daily 08:51Z | no (missing-only) |
| `tools/hub_observe_scan.py` | any, sanitised spelling | **5 years** (`LOOKBACK_YEARS`) | `Date,open,high,low,close,volume` | unscheduled | yes, if it is ever scheduled |
| `bond_proactive_yieldtrend.py` | `TLT`, `TNX` | 2019+ / `END`, only when missing | `Date,Adj Close,close,high,low,open,volume` | unscheduled | yes, if TLT is missing (short, Adj Close based) |
| (workstation only) `date,close` anchor caches for `SPY,TLT,GLD,EURUSD=X,BTC-USD` | 5 | 1993/2002/2004/2003/2014 -> 2026-12-04 | `date,close` — **close only** | none in this repo | not in CI, but they win `panel_file()` on a workstation |

The card's hint pointed at `tools/hermes_etf_mom_126_21_42.py`. It is **not** a
panel writer: it caches SPY OHLC under `data/cache/hub_var/SPY_ohlc.csv`
(capitalised `Open/High/Low/Close`, start `2010-01-01`) and never opens
`data/cache/hub_scan/`. Disproved by reading the file and by grepping every
`to_csv`/`open(...,'w')` that touches `hub_scan`.

### Why the feed, and not a truncated producer

* **Only one writer ran in that job.** `data/cache/hub_scan/` is not in git (10
  unrelated CSVs plus `ACQUISITION_MANIFEST.json` are tracked), the workflow has
  no cache/restore step, and a static scan of the nine scripts the job runs finds
  exactly one write into the panel: step 1's `to_csv`. Every other step writes
  ledgers and submissions only.
* **The full history survived.** First entries are identical in both hubs —
  `ET-05` 1993-02-01, `EQ-08` 1993-02-25, `ET-03` 1993-11-16, `ET-12` 1993-08-23,
  `BD-06` 2002-08-29, `BD-07` 2002-09-04 — and the counts moved by one (407->406,
  1106->1105) or not at all. A short-range writer (5y, 2019+, close-only anchor)
  changes the start year and the count by thousands, not by one.
* **A close-only file cannot produce this failure at all.** `registry_measure.frame()`
  parses `parse_dates=["Date"]`; a `date,close` file raises and the row loses
  every trade, not its last one.
* **What the download contained.** The 18:12Z Dec 7 run captured a 2026-12-07 bar
  for SPY/TLT/GLD (the market was open, so yfinance served the live/partial bar).
  By 01:00Z Dec 8 that bar was gone from the payload for those tickers — the
  settled EOD print had not landed and the live bar had been withdrawn — while
  `EURUSD=X`/`GBPUSD=X`/`AUDUSD=X` reached 2026-12-08 and `CL=F`/`NG=F` reached
  2026-12-07, because those quote continuously. AAPL/MSFT/NVDA did gain exactly
  one row between the two runs (11,588->11,589, 10,262->10,263, 7,011->7,012), so
  Yahoo published the 2026-12-07 equity bar symbol-by-symbol and the ETF/bond
  tickers were the laggards. Yahoo's 01:00Z payload cannot be replayed now; what
  is proven is that no repo producer wrote a short range and that the series the
  job received for those tickers ended 2026-12-04.

The panel table is what makes this visible next time without a forensic diff: on
the same run it prints `SPY | 8521 | 1993-01-29 | 2026-12-04 | 2 sessions behind`
next to `EURUSD=X | ... | 2026-12-08 | 0`.

## How it was verified

Reproduced on the two real commits (the current hub on `main` is still the 01:22Z
regen, so `55c23c2d0` is also the current board):

```
$ python tools/panel_freshness_gate.py --previous git:6c1ab587d \
      --current /tmp/hub_55c23c2d0.json --panel-dir data/cache/hub_scan \
      --table-out /tmp/panel_freshness_incident.json
REGRESSION row=BD-06 symbol=TLT kind=symbol latest_exit 2026-12-07 -> 2026-12-04 (n 293 -> 293)
REGRESSION row=BD-07 symbol=TLT kind=symbol latest_exit 2026-12-07 -> 2026-12-04 (n 350 -> 350)
REGRESSION row=EQ-08 symbol=SPY kind=symbol latest_exit 2026-12-07 -> 2026-12-04 (n 406 -> 406)
REGRESSION row=ET-03 symbol=SPY kind=symbol latest_exit 2026-12-07 -> 2026-12-04 (n 113 -> 113)
REGRESSION row=ET-05 symbol=SPY kind=symbol latest_exit 2026-12-07 -> 2026-11-30 (n 407 -> 406)
REGRESSION row=ET-12 symbol=GLD kind=symbol latest_exit 2026-12-07 -> 2026-12-01 (n 150 -> 149)
REGRESSION row=ET-12 symbol=SPY kind=symbol latest_exit 2026-12-07 -> 2026-12-04 (n 279 -> 279)
REGRESSION row=BD-02|BD-04|BD-08|BD-10 kind=row_emptied latest_exit ... -> None
data incident: 457 closed trade(s) lost, 5 re-dated backwards, 7 re-dated forwards
  lost by row: BD-02 x105, BD-04 x85, BD-08 x143, BD-10 x122, ET-05 x1, ET-12 x1
  re-dated by row: BD-06 x1, BD-07 x1, EQ-08 x1, ET-03 x1, ET-12 x1
FAIL: 11 latest-exit regression(s) across 10 row(s) - a regen may not publish a shorter history
$ echo $?
1
```

* 457 = the sibling card's 455 (`BD-02/04/08/10`) plus **the two this card is
  about**; 5 re-dated backwards; the 7 forward re-dates are the FX rows advancing
  (2026-12-07 -> 2026-12-08) and are counted separately so they are not reported
  as rewritten history.
* `--previous git:55c23c2d0 --current docs/strategy_hub/strategies_hub.json`
  exits 0 (the two blobs are identical — `main` still carries the 01:22Z hub).
* `python -m pytest tests/test_panel_freshness_gate.py -q` -> `30 passed`.
* `python tools/check_panel_filename_resolution.py` is unchanged (the new module
  resolves names through `panel_paths.candidates`, it never builds one).

The rendered `panel_freshness.json` from that run is kept as
`updates/panel_freshness_incident_2026-12-08.json`. Its `panel` section is the
**workstation** panel, which is stale and close-only — included to show the table
shape and the `close_only` warnings, not as evidence about the CI run.

## Follow-ups (not in this change)

* The workstation panel's `SPY_1d.csv` / `TLT_1d.csv` / `GLD_1d.csv` are
  `date,close` anchor caches that no tracked tool writes, and a local regen would
  make `registry_measure.frame()` raise on them (it needs `Date` + OHLC). The
  table now flags every `close_only` file; the local cache should be re-fetched
  with the OHLC writer.
* `tools/eq_forward_tracker.py --fetch` rewrites SPY and QQQ in its own daily job.
  It is the second full-rewrite writer, so a stale Yahoo payload there can shorten
  the panel too — the next regen's gate catches it, but the writer should
  eventually refuse a shorter series itself.
