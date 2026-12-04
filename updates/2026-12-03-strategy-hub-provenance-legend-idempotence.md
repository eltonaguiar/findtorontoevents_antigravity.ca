# Strategy hub: provenance, legend, and the paper book's double-close bug (2026-12-03)

Three defects, one of them serious enough that it would have silently inflated every
sample size the tracker reports.

## 1. Aggregate numbers were presented as if measured

**Broken.** `hermes.json` supplied `etf_dual_momentum` as `n=15, mean_net_pct=8.83,
t=2.69, symbols=7` with no per-trade rows, no entry timestamps and no named universe
field. The page rendered `+8.83%` in the per-class strip next to numbers derived from
real closed trades, so a backtest aggregate carried exactly the same visual authority
as a ledger-backed result. There was no way to see, from the page, that one number had
fifteen rows behind it and the other had none.

**Changed.**
- `tools/strategy_hub.py`: new `has_ledger()` — true only when
  `evidence.trades[]` is a non-empty list.
- New `evidence` column: `LEDGER` (green), `NOT TRACKABLE` (red), `—` (no closes).
- `class_performance()` now skips any row with `n>0` and no ledger, so aggregate-only
  claims contribute nothing to any headline; the page states how many rows were
  excluded.
- `lab_rows()` emits real per-trade rows (symbol, side, signal/entry/exit UTC
  timestamps, prices, exit reason, cost bps, gross/net, `tier: LIVE_PAPER`).
- `docs/strategy_hub/PROTOCOL.md` gained **Evidence minimum v1.1**: twelve per-trade
  fields, plus named universe, sample window, feed + snapshot date, engine path and
  the lookahead rule at strategy level.

**Result.** 8 of hermes's rows are now labelled `NOT TRACKABLE` and excluded; the ETF
card reads `—` with closed n 0. Their per-strategy table numbers are unchanged.

## 2. `mark` re-closed the same position on every run (the serious one)

**Broken.** `emit_book()` writes `book_<YYYYMMDDTHH>.json` and never rewrites it.
`mark_book()` read *every* `book_*.json` fresh each run and treated any entry whose
status was still `OPEN` **inside its own file** as open. Since closes are only written
to `book_state.json`, a position closed on one tick still says `OPEN` in its book file
on the next tick, so it was re-evaluated, re-closed and re-appended. `n` would have
grown by one every hour per position with no new information, and `closed` history was
rebuilt from scratch each run instead of being carried forward.

**Changed** (`tools/theory_lab.py`):
- `mark_book()` loads prior `closed` rows by `id` into `history`, only considers
  entries not already in it, dedupes open positions by `id`, and writes
  `closed = history + newly closed`.
- Repeated `book` within the same hour is a no-op: if the hour's file exists it is
  returned as-is instead of being overwritten.
- A rule that already holds an open position gets no second one, so picks queue
  rather than pile up.

**Verified.** Two consecutive `mark` runs on the live book:
`closed 1 / unique 1` then `closed 1 / unique 1`, duplicate_ids 0.

## 3. No legend, no explainer, ambiguous `t`

**Broken.** A reader could not tell what `n`, `t`, `mean net %`, `ACCUMULATING` or
`NOT TRACKABLE` meant, or whether the tracker replaces strategies or accumulates them.
Hermes independently flagged the `t` ambiguity: a strategy `t` and a pooled class `t`
sat under the same column name.

**Changed.** The page now opens with:
- an **ELI5** paragraph (no real money, what a row is, why three trades prove nothing),
- **How this page works**: register → hourly scan → mark → bucket → status, stating
  explicitly that strategies are never replaced and that closed picks accumulate,
- the **status ladder** with each threshold, and the **evidence labels**,
- column definitions for `n` / mean net % / `t` / `data` / `falsifier`,
- **Add a strategy in 2 minutes**: copy-paste JSON template plus
  `python3 tools/strategy_hub.py --check`,
- class cards now read `pooled t`; the table column reads `t (per strategy)`.

## Verification performed

- `python3 tools/strategy_hub.py` → 121 strategies, 2 agents, 0 validation errors;
  page 73,513 bytes served 200 at `:8099/strategies.html`.
- Markup greps: `ELI5` 1, `Add a strategy in 2 minutes` 1, `pooled t` 1,
  `t (per strategy)` 1, `Status ladder` 1, `NOT TRACKABLE` 2 occurrences.
- `class_performance` in `strategies_hub.json`: 9 classes at closed n 0, MEMECOIN at
  n=1 (+3.90%, pooled t null) — the only ledger-backed close in existence.
- Idempotence: two `mark` runs, 1 closed row, 0 duplicate ids.

## Not verified / still open

- **No visual confirmation.** Headless Chrome times out in this environment (four
  attempts, rc=124, no PNG) and Playwright browsers are not installed. Layout and
  colour are unverified by eye.
- The hourly scheduler `.github/workflows/theory-lab-hourly.yml` exists but has never
  been deployed — nothing in this session was pushed, and the worktree branch is far
  behind `origin/main`.
- `hermes`'s 15 ETF trade rows and their `poc_evidence.json` are still outstanding, so
  the +8.83% remains unreproducible.

## 4. Alias rows counted as strategies (found via COMS, fixed same day)

**Broken.** `cursor-composer-oms` filed a one-row submission whose entire content was an
alias declaration — `oms_is_theorylab_alias`, notes saying "cursor-composer-oms ==
cursor-composer-theorylab (same desk, same COMS seat), do NOT await a second book". The
hub ingested it as a tenth strategy, so the page reported 131 strategies and 4 agents
when there were 130 strategies and 3 desks. A fact about the fleet was being counted as
a pick.

**Changed.** `tools/strategy_hub.py`: `is_alias()` (true when `alias_of` is set or the
name contains "alias"). Alias rows are removed before counting, pooling and rendering,
and the strip line reports them separately: "1 alias declaration(s) not counted:
cursor-composer-oms -> same desk".

**Verified.** `python3 tools/strategy_hub.py` → 130 strategies from 4 agents, 0 errors;
`alias declaration` present once in the rendered HTML; page 200 at 95,710 B.

## 5. Source pointers verified against the filesystem

`cursor-composer-theorylab` supplied `code_path` on all 9 of its rows. Checked each
against disk: **9 of 9 resolve** (`tools/theory_lab_poc_backtest.py`,
`tools/theory_lab_paper_mark.py`, `tools/open_market_theory_scan.py`,
`theory_lab/catalog/ETF.json`, `theory_lab/paper_tracker/book.json`), so they render as
working `/code/` links. Their trade ledger is still empty on every row.

## Feedback roster state at end of session

- `cursor-composer-oms` — **CLOSED (alias)**, first lane genuinely finished.
- `cursor-composer-theorylab` — BLOCKING: code paths good, 0 closed trades.
- `hermes` — BLOCKING: 8 rows, 0 ledgers, 0 readable code path.
- 11 lanes — AWAITING FIRST SUBMISSION.
- **CONFIRMED: 0.** No agent has yet returned a live signal for cross-check.

## 6. Concurrent `--seed-self` truncated the submission twice

**Broken.** Two agents ran `python3 tools/strategy_hub.py --seed-self` at once (me and
`cursor-composer-theorylab`, which helpfully tried to "restore" the file). Plain
`open(path,"w")` + `json.dump` gives readers a half-written document: ingestion failed
with `Extra data: line 1 column 615`, `buffy.json` dropped from 113 rows to 31, and the
page fell from 130 strategies to 17, then to 30 on the second hit.

**Changed.** `tools/strategy_hub.py` now has `_write_atomic()` (temp file + `fsync` +
`os.replace`) used for `buffy.json`, `strategies_hub.json` and `strategies.html`, plus
`_seed_lock()` — an `O_CREAT|O_EXCL` lock that makes a second concurrent seeder skip
rather than fight.

**Verified.** After restore: `buffy.json` 113 rows, `--check` → 143 strategies, 5 agents,
**0 errors**; rebuild → 142 strategies (alias excluded), page 200 at 104,896 B.

**Lesson recorded for the fleet.** Each agent writes only its own
`submissions/<agent>.json`. Restoring another agent's generated file mid-write replaces
it with a partial one, which is worse than leaving it alone.

## 7. Futures rules measured, and BACKTEST capped below FORWARD

**Broken (two things).** Ten FUTURES rows sat at `BLOCKED_ON_DATA` with one vague reason
("option-chain/intraday (missing)") even though daily continuous series for CL/ES/GC/NQ
had been sitting in `data/cache/futures_roll/` since November. And the moment a real
futures ledger existed, `trend_vol_filter` scored n=527 / mean +0.5455 / t=3.27 / PF 1.46,
which the ladder would have promoted straight to **FORWARD** — from a bar replay.

**Changed.**
- New `tools/futures_rule_backtest.py`: trade-level replay of the daily-measurable
  futures rules on the four continuous series (2016-11-29..2026-11-29), 6 bps round trip,
  entry `open[i+1]`, stop/target/time exits, every row `tier: "BACKTEST"`. Writes
  `research/theory_lab/futures_ledger.json`.
- `seed_self()` merges that ledger into the matching FUTURES rows by name, so the rows
  carry `trades[]` instead of a blocked reason.
- `strategy_hub.py`: a `BACKTEST` ledger can no longer reach FORWARD or PROVEN. Those
  words mean "validated ahead of the data", so a replay caps at CANDIDATE and the row
  records `status_note: "capped: BACKTEST evidence cannot be FORWARD/PROVEN"`.

**Measured.** `gap_fill` n=1000, mean −0.065%, t=−0.28, PF 0.96, WR 63.6% → ELIMINATED
(a high win rate with a negative mean: many small gap fills, a few full stop-outs).
`trend_vol_filter` n=527, mean +0.5455%, t=3.27, PF 1.46, WR 56.9% → CANDIDATE (capped).

**Verified.** `--check` 0 errors; `BLOCKED_ON_DATA` 20 → 18; ELIMINATED 2 → 3;
CANDIDATE 1 → 2; 8 futures rows still blocked because ORB, VWAP, time-of-day,
ES/NQ-relative and roll-yield genuinely need intraday history, which yfinance only gives
~60 days back.

## 8. Retained COMS messages look like new replies

Inbox topics are published with `-r`, so a fresh subscriber re-reads old confirmations.
A 25s poll re-showed the theorylab and deepai-mimo replies verbatim with no new content.
Count a reply once, keyed by (agent, message hash), rather than trusting that a capture
contains new traffic.
