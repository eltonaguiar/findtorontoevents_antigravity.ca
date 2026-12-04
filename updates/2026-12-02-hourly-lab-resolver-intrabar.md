# Hourly paper lab — intrabar exit resolver (measurement fix)

**Date:** 2026-12-02 · **Scope:** `tools/hourly_multi_edge_lab.py`, new `tests/test_hourly_lab_resolver.py`
**Status:** fixed, verified, ledger rebuilt · **money_ready: false** (paper lab only)

## What was broken

The lab's resolver (`resolve_open`) sampled **one live price per hourly cron tick** and booked
that sample as the exit. Two biases followed, both in the lab's favour:

1. **Overshoot credited as a fill.** The first closed pick (DOGEUSDT SHORT, cycle
   `2026-12-02T1701Z`, TP `0.058512`) was booked at `0.05848` — the price *past* the limit.
   A resting order fills at its limit, not at the deepest tick of the hour. That single row
   was inflated by **5.4 bp** (`net_pct` +0.698% vs the correct +0.644%).
2. **Touches between ticks were invisible.** A pick that hit SL (or TP) and reverted inside
   the hour stayed "open", so the closed sample under-counted exactly the losing exits the
   scorecard is supposed to judge. With 30 h holds and 1 h sampling, up to ~29/30 of the
   holding window was unobserved.

Both matter now: the pre-registered 30-close verdicts start arriving at ≈23:01Z today, and a
scorecard built on a favourable resolver is not a measurement.

## What changed

- `intrabar_bars(symbol, klass, start_ms)` — 1-minute bars for the pick's own holding window.
  Crypto via Binance klines (paged, 1000 bars/request); equity/FX via `yfinance`
  `interval="1m"` (5 d window).
- `exit_from_bars(pick, bars)` — pure function, first touch wins, with three rules chosen
  **against** the lab:
  - the fill is the **level** (`tp`/`sl`), never the overshoot;
  - TP and SL inside the same minute is unknowable ⇒ **SL** is assumed first;
  - bars opened before the entry are skipped; a bar at/after the deadline is the time exit.
- `_resolve_one(...)` — replay first, live-price sample only as a fallback, and that fallback
  now caps a TP at the level too. Every row carries `exit_basis: "intrabar" | "sampled"` so a
  reader can see which path produced a fill instead of trusting an unlabelled number.
- `--rebuild-resolved` — re-derives every closed pick from bars and rewrites `resolved.jsonl`
  atomically. A ledger scored by a biased resolver has to be repairable, or the only honest
  option is throwing the history away. Idempotent.
- `resolve_open` reports the basis mix it used (`exit basis: intrabar N`).

## Verification

- `python3 -m pytest tests/test_hourly_lab_resolver.py tests/test_hourly_lab_scorecard.py
  tests/test_hourly_lab_netting.py tests/test_hourly_lab_coms.py
  tests/test_hourly_lab_coms_standard.py -q` → **49 passed** (10 new resolver tests:
  level-not-overshoot both sides, same-minute tie ⇒ SL, first-touch ordering, pre-entry bars
  ignored, time exit bar selection, live pick stays open, sampled fallback capped, end-to-end
  `_resolve_one`, rebuild rewrite).
- Live rebuild on the real ledger (`--rebuild-resolved`, 51 picks, 3.3 s, basis `intrabar 1`):
  the DOGE row moved from `exit 0.05848 / net +0.698% / 1.64 h` to
  `exit 0.058512 / net +0.644% / 1.59 h`. No other pick had touched a level in its window, so
  the rebuilt book is 1 closed / 50 open — unchanged count, corrected value.
- `PERFORMANCE.md` + `performance.json` regenerated; `performance_history.jsonl` gained the
  corrected snapshot (`cum_pnl` $64.37 vs the earlier $69.82).

## Known limitations (stated, not hidden)

- The `cost_bp` charge (10/20/4 bp) is the only slippage model: a **gap through** a stop is
  booked at the stop level, which flatters SL slightly. Bars are 1-minute, so the gap window
  is small but real.
- `yfinance` 1-minute history can lag or be missing for some FX pairs; those picks fall back
  to `exit_basis: "sampled"` and are visible as such rather than silently mixed in.
- `performance_history.jsonl` is append-only, so it now contains both the pre-fix snapshot
  and the corrected one. That discontinuity is this fix, not a trading loss.
