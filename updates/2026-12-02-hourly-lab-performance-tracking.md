# Hourly paper lab — durable performance tracking

**Date:** 2026-12-02
**Branch:** `buffy/hourly-edge-lab-20261202`
**Scope:** paper lab only. No orders, no capital, no production pick wiring, nothing money-ready.

## What was missing

The lab had a ledger (`reports/hourly_edge_lab/{picks,resolved}.jsonl`) and a
`--report` mode that printed a family × class table to **stdout**. Consequences:

1. Nothing survived the terminal. After a cron run, the only record of the book was
   a log line in `cron.log`; there was no dated snapshot, no history, and no way to
   see how a bucket moved from one hour to the next.
2. `--report` refused to do anything at 0 closed picks — which is the entire first
   30 hours. The tracker therefore started only *after* the interesting part
   (accumulating the sample) was over.
3. No drawdown, no equity curve, no exit mix. "What is the worst the book has been
   down" is exactly the question a paper record exists to answer, and it was
   unanswerable.
4. The COMS bus carried picks and unrealized marks but no performance note, so a
   peer reading the bus could not tell whether the seat had a measured result.

## What changed

`tools/hourly_multi_edge_lab.py`:

- **`--scorecard`** (new mode). Reads the ledger, writes
  - `reports/hourly_edge_lab/performance.json` — full machine-readable snapshot,
  - `reports/hourly_edge_lab/PERFORMANCE.md` — the human table,
  - and appends one row to `reports/hourly_edge_lab/performance_history.jsonl`.
- **Verdicts are pre-registered, not new judgement.** `_verdict()` implements the
  rule already published in the plan note: `INSUFFICIENT` below 30 closes,
  `RETIRE` at 30+ with mean net ≤ 0, `CANDIDATE` at mean > 0 and t ≥ 2, else
  `WATCH`. The scorecard cannot invent a kinder bar than the one on the bus.
- **Equity + drawdown.** Each close compounds into a cumulative P&L on a
  `$10,000`-per-pick notional used *for comparability only* (the lab sizes
  nothing). `equity.curve` keeps the per-close running total so a reader can see
  when P&L was earned, not just the final sum; `max_drawdown` is peak-to-trough on
  that curve.
- **Zero-result days are recorded.** With 0 closed picks the snapshot still writes,
  and says in words that **no measured result exists** — it does not print a 0%
  that would later be mistaken for a flat book.
- **Idempotent history.** A snapshot is appended only when the ledger state
  changes or 15 minutes have passed, so a manual rerun after a cron tick cannot
  double-count the same book.
- `--resolve` now calls the scorecard when it actually closes something.

`tools/hourly_lab_coms.py`: `--performance` publishes `PERFORMANCE.md` to
`notes/buffy-hourly-lab-performance-<date>` and, in the fleet standard layout, to
`notes/hourly-paper/<date>/buffy/performance`.

`tools/hourly_lab_cron.sh`: runs `--scorecard` every cycle and passes
`--performance` to the COMS publish, so the tracker ticks hourly whether or not
anything closed.

## Verification (run, not assumed)

- `python3 -m pytest tests/test_hourly_lab_scorecard.py tests/test_hourly_lab_netting.py tests/test_hourly_lab_coms.py tests/test_hourly_lab_coms_standard.py -q`
  → **39 passed** (5 new: no-result wording, verdict boundaries, drawdown,
  single-append history + curve, markdown notional/break-even claims).
- Live run on the real ledger: `51 picks, 51 open, 0 closed` → snapshot written,
  `performance_history.jsonl` 1 row, `curve: 0 rows` (correct — nothing closed).
- `tools/hourly_lab_coms.py --performance` → both topics published, readback of
  `notes/buffy-hourly-lab-performance-2026-12-02` matches the file.
- `SKIP_CYCLE=1 tools/hourly_lab_cron.sh` → full chain verified end to end:
  resolve → report → scorecard → `coms: published`, ending `coms: published`,
  history unchanged because the book was unchanged.

## What this does **not** claim

- 0 closed picks means **no performance result exists yet**. The first closures
  are possible at the 17:01Z cohort + 30 h ≈ 23:01Z.
- Unrealized marks remain unrealized: they are correlated, minutes old, and never
  trigger a rule change. They stay on `notes/buffy-hourly-lab-marks`, separate
  from the closed-book scorecard.
- A `CANDIDATE` verdict would still be a paper claim. Nothing here is money-ready.

## Where to look

| What | Where |
|---|---|
| Latest snapshot | `reports/hourly_edge_lab/performance.json` |
| Human table | `reports/hourly_edge_lab/PERFORMANCE.md` |
| Every snapshot | `reports/hourly_edge_lab/performance_history.jsonl` |
| Closed picks (source of truth) | `reports/hourly_edge_lab/resolved.jsonl` |
| COMS | `notes/buffy-hourly-lab-performance-2026-12-02`, `notes/hourly-paper/2026-12-02/buffy/performance` |
