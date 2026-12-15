# Audit — Futures contract / roll data (read-only)

- **Date:** 2026-12-15
- **Auditor:** subagent (read-only; no repo files modified other than this report)
- **Requested by:** external quant review — precondition for new hypothesis work
- **Scope:** `data/cache/futures_roll/`, `tools/futures_rule_backtest.py`, the related
  continuous-futures inputs under `data/` and their consumers, plus the state of the
  roll-adjusted pipeline (`data/build_continuous_futures.py`).
- **Method:** streaming/summary inspection only (head/tail, line counts, per-row scalar
  checks in `python3 csv`). No backtest was executed; `smart_picks_engine.py` and
  `check_active_picks.py` were not run.

---

## 1. Inventory

### 1a. Primary cache — `data/cache/futures_roll/` (the directory `futures_rule_backtest.py` reads)

| path | size | rows (data) | first date | last date | interval |
|---|---|---|---|---|---|
| `data/cache/futures_roll/CL_CONT_1d.csv` | 111,046 B | 1,257 | 2021-12-06 | 2026-12-04 | 1d |
| `data/cache/futures_roll/GC_CONT_1d.csv` | 100,250 B | 1,258 | 2021-12-06 | 2026-12-04 | 1d |
| `data/cache/futures_roll/HG_CONT_1d.csv` | 111,233 B | 1,258 | 2021-12-06 | 2026-12-04 | 1d |
| `data/cache/futures_roll/NG_CONT_1d.csv` | 115,504 B | 1,258 | 2021-12-06 | 2026-12-04 | 1d |

Columns are exactly `Date,open,high,low,close,volume` — **no contract symbol, no
expiration, no first-notice-date, no roll flag, no multiplier**. Directory mtime
2026-12-04 07:04.

### 1b. Related futures data elsewhere

| path | size | rows | latest | interval | note |
|---|---|---|---|---|---|
| `data/cache/hub_scan/CL_F_1d.csv` | 693,528 B | 6,607 | 2026-12-15 | 1d | 2000-08-23→now; `Date,Adj Close,close,high,low,open,volume` |
| `data/cache/hub_scan/ES_F_1d.csv` | 369,561 B | 6,626 | 2026-12-15 | 1d | 2000-09-18→now |
| `data/cache/hub_scan/GC_F_1d.csv` | 604,561 B | 6,599 | 2026-12-15 | 1d | 2000-08-30→now |
| `data/cache/hub_scan/HG_F_1d.csv` | 706,259 B | 6,603 | 2026-12-15 | 1d | |
| `data/cache/hub_scan/NG_F_1d.csv` | 714,041 B | 6,604 | 2026-12-15 | 1d | |
| `data/cache/hub_scan/SI_F_1d.csv` | 690,936 B | 6,600 | 2026-12-15 | 1d | |
| `data/cache/longpanel/PL_F_1d.csv` | 455,741 B | 6,616 | 2026-12-01 | 1d | 1997-10-29→now |
| `data/build_continuous_futures.py` | 20,600 B | — | 2026-12-15 18:49 | — | new Panama back-adjust pipeline (today) |
| `tools/futures_rule_backtest.py` | 7,134 B | — | 2026-12-15 18:40 | — | consumer under audit |
| `research/theory_lab/futures_ledger.json` | 161,104 B | 483 trades | generated 2026-12-15T18:40:57Z | — | output of the tool above |
| `data/commodity_price_cache/` | 0 B (`.gitkeep` only) | 0 | — | — | empty |
| `data/cftc_cot/calendar.json` | 324 B | — | 2026-11-19 | — | calendar only, **no COT data** |
| `data/futures/`, `data/continuous_futures/` | **do not exist** | — | — | — | input/output dirs of the new pipeline |

No per-contract price files (`ESH24`, `CLK24`, …) exist anywhere in the repo, and no
roll-calendar / FND dataset exists (a `find` for `roll_calendar`, `first_notice`, `FND`
data files returns nothing but `data/audit_manifest.json`).

---

## 2. Integrity findings (numbered)

1. **The last bar of every `*_CONT_1d.csv` is an incomplete session (partial-day snapshot).**
   On 2026-12-04 (last row) the CONT series and the hub_scan series share the same
   `open` but differ on the rest of the bar, and CONT volume is a fraction of the full
   session:
   - CL: CONT close 83.84 vs `CL_F` 83.15 (−0.83 %); CONT low 83.40 vs 81.65;
     volume 15,513 vs 214,328 (7 %).
   - GC: CONT close 3,668.20 vs `GC_F` 3,783.30 (−3.04 %); CONT high 3,778.70 vs 3,821.80;
     volume 45,993 vs 196,098 (23 %).
   Every earlier date agrees with `*_F_1d.csv` to <0.2 %, so this is a fetch-time
   truncation of the final row, not a source difference. Any rule that trades the final
   bar gets a wrong close/low/high. **Drop the last row before use.**

2. **The cache is 11 days stale while fresher equivalents exist.** `futures_roll` ends
   2026-12-04; `data/cache/hub_scan/{CL,ES,GC,HG,NG,SI}_F_1d.csv` end 2026-12-15
   (same underlying series, see #3) and `PL_F_1d.csv` ends 2026-12-01. Nothing refreshes
   `futures_roll` on a schedule.

3. **`futures_roll/*_CONT_1d.csv` is byte-for-byte the same series as the Yahoo-style
   `hub_scan/*_F_1d.csv` (unadjusted nearest-contract continuous).** Sampled extreme
   moves are identical to 0.000 %: NG 2026-01-29 −47.48 %, HG 2025-07-31 −22.25 %,
   GC 2026-01-30 −10.78 %, CL 2026-04-08 −16.41 % — identical in both files. Mean
   relative close difference over 1,257 common days is 7e-06 (CL) / 2.4e-05 (GC),
   differing only on the partial final bar (#1). So the "roll" directory contains no
   roll adjustment at all; rolls are embedded as raw price jumps.

4. **The repo's own manifests disagree about this directory — and both were generated today.**
   - `data/data_inventory.json` (generated 2026-12-15T18:41): `status: QUARANTINED`,
     `reason: "unadjusted continuous contract — back-adjustment bias risk"`,
     `has_roll_metadata: false`.
   - `data/audit_manifest.json` (generated 2026-12-15T18:48): for the same four files
     `status: "OK"`, `quarantine_reason: null`, `has_roll_metadata: true`,
     `is_point_in_time: false`.
   The CSV header is `Date,open,high,low,close,volume` — there is no roll column, so
   `has_roll_metadata: true` is a false positive (the detector is almost certainly keying
   on the directory name `futures_roll`). Anyone reading the audit manifest would conclude
   roll metadata exists when it does not.

5. **Symbol mismatch in both directions.** `tools/futures_rule_backtest.py:26`
   requests `["CL", "ES", "GC", "NQ"]`; the cache holds `CL, GC, HG, NG`. ES and NQ are
   absent (silently dropped, see §3.1); HG and NG are present but never requested.
   `research/registry.json` records exactly this: *"ES,NQ entirely missing"*,
   `status: QUARANTINED`, `agent3_blocked: true`.

6. **The directory is untracked in git, so CI runs produce zero trades.**
   `docs/strategy_hub/updates/2026-12-09-strategy-review-fixes.md:717`: *"`git ls-tree
   origin/main -- data/cache/futures_roll` -> empty … the scheduled workflow never builds
   it … So in CI every variant trades zero bars."* The same update documents a submission
   published with `evidence.n = 0` as a consequence. Local results from this directory
   are therefore **not reproducible by CI or by a fresh clone**.

7. **The docstring's stated date range is wrong.**
   `tools/futures_rule_backtest.py:6` claims *"2016-11-29..2026-11-29"*; the actual
   window (and the window written into `research/theory_lab/futures_ledger.json`) is
   **2021-12-06..2026-12-04** — a 5-year sample, not 10, and already 11 days stale at
   the time of writing.

8. **No roll calendar ⇒ roll jumps cannot be separated from market moves.** There is no
   FND/expiration/multiplier data anywhere (`data/commodity_price_cache/` is empty,
   `data/cftc_cot/` holds only a 324 B calendar). Circumstantially, CL open-gaps ≥0.5 %
   cluster in the CL roll window: day-of-month 21 → 20 gaps and 23 → 24 gaps vs a
   per-day mean of 12.2 (~1.6–2.0×), and GC day 20 → 11 vs mean 5.8 (~1.9×). This is
   suggestive, not proof — but with no roll calendar it cannot be resolved either way,
   and that is precisely the gap-fill rule's input (§3.2).

9. **Minor: no Sunday-session bars.** Weekday counts are Mon 234 / Tue 260 / Wed 258 /
   Thu 252 / Fri 253, zero Sundays, in all four files. Globex Sunday opens are part of
   the real futures week, so every Monday "gap" measured here actually spans ~72 h.

10. **Positive checks (no problems found):** zero duplicate dates, zero calendar gaps
    > 5 business days, zero OHLC sanity violations (`low ≤ min(open,close) ≤ max(open,close)
    ≤ high`) across all 4 files and all 1,257–1,258 rows; 7–8 zero-volume days per file
    (exchange holidays) are the only oddity. `load()` also de-duplicates defensively
    (`tools/futures_rule_backtest.py:35`).

---

## 3. Code-review notes — `tools/futures_rule_backtest.py`

### 3.1 Contract selection: silent universe shrinkage (defect)

```python
26: SYMS = ["CL", "ES", "GC", "NQ"]
...
30: def load(sym):
31:     p = os.path.join(CACHE, f"{sym}_CONT_1d.csv")
32:     if not os.path.exists(p):
33:         return None
...
156:     frames = {s: d for s, d in frames.items() if d is not None and len(d) > 250}
157:     if not frames:
158:         raise SystemExit("no continuous series found in " + CACHE)
```

ES and NQ do not exist, so they vanish with no warning; HG and NG exist but are never
asked for. The resulting ledger declares `"universe": ["CL=F", "GC=F"]` — two symbols,
not the four named in the module docstring and in `research/registry.json`. A reader
comparing this ledger against the registry's `["CL","ES","GC","NQ"]` will over-count
coverage. `len(d) > 250` also silently drops any series under a year of data.

### 3.2 Roll convention: none, and the data is the repo's own QUARANTINED input

```python
34:     df = pd.read_csv(p, parse_dates=["Date"]).set_index("Date").sort_index()
```

There is no roll date, no contract selection, no back-adjustment, and no roll-gap
handling anywhere in the file — the "roll" is whatever jumps the unadjusted
nearest-contract series contains (finding #3). This directly contradicts
`data/build_continuous_futures.py`, which was written today and whose contract is:

```python
101: ROLL_OFFSET_BD = 5
...
154:             roll_date = business_days_before(pd.Timestamp(next_contract["first_notice"]), ROLL_OFFSET_BD)
...
193:                 # Panama adjustment: old_close - new_close at roll
194:                 adjustment = close_at_roll - next_close_at_roll
```

and which explicitly quarantines exactly the files this backtest consumes:

```python
240:             print(f"  QUARANTINED: unadjusted continuous contract source found (*_CONT_1d.csv or *_F_1d.csv)")
```

`data/build_continuous_futures.py` cannot yet help: `--data-dir data/futures` and
`--out-dir data/continuous_futures` **do not exist**, `CONTRACT_METADATA` covers only a
handful of 2024 contracts (ES/NQ ×4, CL ×3, GC ×3, ZN/6E partial), and per-contract
price files are absent. It is unit-tested against synthetic data only (pyc written
2026-12-15 18:49; no real output on disk). Same-day `updates/todos-2026-12-15.md:30`
marks AGENT 3 "COMPLETE" — that refers to the script and its 3 unit tests, **not** to a
usable roll-adjusted dataset.

### 3.3 Lookahead audit — `gap_fill` (one-bar-ahead stop sizing + mislabeled signal time)

```python
65: def gap_fill(df, sym, min_gap=0.005, max_bars=5):
67:     a, prev = atr(df), df["Close"].shift(1)
...
70:         o, pc = df["Open"].iloc[i], prev.iloc[i]
74:         gap = o / pc - 1
78:         side = "LONG" if gap < 0 else "SHORT"
79:         stop = o - 1.5 * a.iloc[i] if side == "LONG" else o + 1.5 * a.iloc[i]
...
82:         for k in range(i, min(i + max_bars + 1, len(df))):
```

- The *signal* itself is lookahead-free: `gap = Open[i] / Close[i-1] - 1` is known the
  moment the bar opens, and entry is at that same open (line 101 `out.append(trade(
  sym, side, i, o, ...))`), so no future price is used to decide.
- **But the stop is sized with `a.iloc[i]`, and `atr()` (lines 46–49) is a causal EWM
  over `High/Low/Close` — so `a.iloc[i]` includes bar *i*'s own high, low and close,
  which are not known at the open of bar *i* when the stop is set.** That is a
  one-bar-ahead information leak in position sizing (it does not pick the trade, it
  sizes the stop with the completed entry bar).
- The exit loop starts at `k = i` (line 82), i.e. the entry bar's own high/low can stop
  or target the trade that entered at that bar's open — mechanically consistent with
  entry-at-open, but combined with the ATR leak above it means the entry bar is used
  both before (stop level) and after (fill check).
- `trade()` mislabels the signal time:

```python
57:         "signal_ts": str(df.index[i - 1].date()) if i > 0 else str(df.index[i].date()),
```

  The gap decision is made at bar *i*'s open, yet the row records bar *i-1*'s date —
  the signal appears one day earlier than it was knowable in any audit that re-derives
  it. Ledger rows should read `entry_ts == signal decision time` for gap_fill.
- Cost is asserted, not measured: `COST_BPS = 6` round trip (line 27), while the same
  repo's carry work measures 42.64 bp round trip for retail takers. 6 bp round trip on
  CL/GC is plausible for a prop/maker book but is an unverified constant applied to
  every trade.

### 3.4 Lookahead audit — `trend_vol_filter` (clean)

```python
113:     sig = (c > sma) & (atrp <= med)
...
119:         j0 = i + 1
120:         entry = df["Open"].iloc[j0]
121:         stop, tgt = entry - 2 * a.iloc[i], entry + 4 * a.iloc[i]
```

Signal from close of bar *i* (`sma`, `atr`, `rolling(60).median()` are all causal),
entry at the open of *i+1*, stops from `a.iloc[i]` which is fully known by then, exit
scan from `j0`. **No lookahead.** This is the pattern `gap_fill` should follow (size the
stop from `a.iloc[i-1]`).

### 3.5 Statistics are i.i.d.-optimistic

```python
140: def stats(trades):
145:         t = mean / ((var / n) ** 0.5) if n > 1 and var > 0 else None
```

Per-trade returns are treated as independent. Trades within a symbol are sequential
(`i = j + 1`, so no overlap — good), but CL and GC trades run concurrently and share
macro risk, so the reported `t` (gap_fill t = 1.00, n = 366) understates the true
correlation-adjusted significance. Both rules are in-sample bar replays; the file is
honest about this (`"tier": "BACKTEST"`, line 9, `"note": "Bar replay on continuous
futures series; not forward paper."`, line 174).

### 3.6 Downstream consumers share the same defect

`tools/futures_param_sweep.py:34`, `tools/lab_hermes_edge.py:39` and
`tools/strategy_hub.py:8353` all read `data/cache/futures_roll/<SYM>_CONT_1d.csv`
directly. `tests/test_futures_param_sweep_guard.py` only exercises the cache with
**synthetic** rows, so no test detects the missing ES/NQ, the partial final bar, or the
untracked-directory CI failure.

---

## 4. Verdict

### **NOT USABLE as-is for hypothesis testing.** (The directory is a stale, unadjusted,
untracked snapshot with a partial final bar; the tool reading it has a sizing lookahead
and a silently shrunken universe.)

What would make it *partially* usable quickly (data already on disk, no new acquisition):

1. Delete/ignore the final row of each `*_CONT_1d.csv` (partial session, finding #1).
2. Refresh from `data/cache/hub_scan/*_F_1d.csv` (current to 2026-12-15, same series),
   or better, run `data/build_continuous_futures.py` once `data/futures/` per-contract
   files + a real FND/roll calendar exist.
3. Fix `SYMS` to match what exists and fail loudly on a missing symbol instead of
   returning `None` (§3.1), and correct the docstring date range (finding #7).
4. Fix `gap_fill`'s ATR sizing (`a.iloc[i-1]`) and `signal_ts` (§3.3) before any result
   from that rule is quoted.
5. Reconcile `audit_manifest.json` vs `data_inventory.json` (finding #4) so the next
   audit does not read `has_roll_metadata: true` as fact.

**Hard blockers before any *futures* hypothesis can be pre-registered:** per-contract
price files, an FND/roll calendar, multipliers/ticks (exactly the `data_required` list in
`research/registry.json`), plus ES/NQ coverage. Until then the futures asset class should
stay `QUARANTINED`/`agent3_blocked: true`, which is what the registry already says —
`tools/futures_rule_backtest.py` producing a 483-trade ledger today is ahead of the data
it claims to stand on.
