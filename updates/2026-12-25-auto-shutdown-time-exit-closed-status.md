# Auto-shutdown monitor: TIME_EXIT closes now count in verdicts and diagnosis (#2620)

**Date:** 2026-12-25 (measured 2026-12-24/25 UTC)
**Issue:** eltonaguiar/findtorontoevents_antigravity.ca#2620 (Card Home-127)
**Files:** `tools/auto_shutdown_monitor.py`, `tests/test_auto_shutdown_monitor_drawdown.py`,
`tools/real30.py`

## What was broken

`tools/auto_shutdown_monitor.py` judged every source on closes whose `status` was in

```python
CLOSED_STATUSES = ("LOST", "SL_HIT", "TP_HIT", "WON", "WIN", "EXPIRED", "LOSS")
```

Live `ejaguiar1_stocks.trading_picks` (read-only, 2026-12-25 00:40 UTC) has only six
statuses:

```
TIME_EXIT   146,428   <- 85.6% of all closed rows, not in CLOSED_STATUSES
TP_HIT         8,425
LOST           7,049
SL_HIT         4,379
EXPIRED        2,545
OPEN           2,303
```

`WON`, `WIN`, `LOSS` have **0 rows** (never written by any resolver; the canonicalizer
maps them away). So the gate query (`DIAGNOSIS_SQL`), the strategy breakdown
(`STRATEGY_SQL`) and the `--diagnose` windows all excluded the status that carries most
closes. On `non_crypto_consensus` the gate's "last 100 closes" was LOST n=99 + TP_HIT n=1
spread over 2026-05-06..2026-12-22 (9 distinct days) while its actual last 100 closes are
98 TIME_EXIT + 1 LOST + 1 TP_HIT over 2026-12-21..2026-12-24.

A prior PR (#2638) had split the status sets so only the report-only status mix
(`STATUS_SQL`) saw TIME_EXIT, leaving the verdict on the 14.4% bracket-hit minority. The
owner-decision comment on #2620 (2026-12-24 23:40Z) recommended adding TIME_EXIT to the
gate set.

## What changed

1. **`CLOSED_STATUSES` now includes `"TIME_EXIT"`** in `tools/auto_shutdown_monitor.py`.
   The two-set split (`DIAGNOSIS_ONLY_STATUSES`, `DIAGNOSIS_CLOSED_STATUSES`,
   `_DIAGNOSIS_CLOSED_IN`) is removed: `DIAGNOSIS_SQL`, `STRATEGY_SQL`, `STATUS_SQL` and
   `OPEN_SQL` all use the single `_CLOSED_IN` built from `CLOSED_STATUSES`.
2. **No other live status is missing.** The live status census above is exhaustive; the
   only non-open statuses are the five closed ones, all now in `CLOSED_STATUSES`. Legacy
   `WON`/`WIN`/`LOSS` are kept so old rows still count as closes.
3. **`tools/real30.py`** (the reproducible TIME_EXIT verdict-move script, added earlier)
   assumed TIME_EXIT was *absent* from the shipped gate. It now snapshots the shipped
   (TIME_EXIT-inclusive) pass and compares it to a pass with TIME_EXIT removed, so the
   script still answers its question in the opposite direction instead of patching
   `("TIME_EXIT",)` in twice.
4. **Tests** in `tests/test_auto_shutdown_monitor_drawdown.py`:
   - `test_time_exit_is_a_closed_status_in_every_monitor_query` pins that `TIME_EXIT` is in
     `CLOSED_STATUSES` and that `DIAGNOSIS_SQL`, `STRATEGY_SQL`, `STATUS_SQL`, `OPEN_SQL`
     all filter on exactly that set.
   - `test_time_exit_closes_are_counted_in_verdict_and_diagnosis` feeds a status-filtering
     cursor (emulates MySQL `status IN (...)`) with only TIME_EXIT rows and asserts
     `check_source` and `diagnose_source` count them (before the fix this source read
     `NO_DATA`).
   - `test_status_mix_separates_a_resolver_artifact` updated to the measured 2026-12-25
     mix (TIME_EXIT n=98, LOST n=1, TP_HIT n=1).
   - Verified the two new tests **fail** on the pre-fix status tuple (`2 failed, 51
     deselected`) and pass after.

## Measured effect on live verdicts (read-only, 47 sources with >=50 closed rows)

Before (main @ bf3028dc):
`RETIRED 15, DEMOTE_TO_PAPER 10, OK 8, HARD_STOP 5, NO_DATA 5, STALE_EVIDENCE 4`

After (this change):
`RETIRED 19, DEMOTE_TO_PAPER 16, OK 7, HARD_STOP 3, STALE_EVIDENCE 2`

- No source becomes newly HARD_STOP.
- HARD_STOP falls from 5 to 3: `etf_all_strategies` and `genome_mutation_lab` become
  `DEMOTE_TO_PAPER` as TIME_EXIT dilution raises `n` to 100; the three remaining are
  `alpha_engine`, `QuanEngine`, `bond_scanner`.
- 15 sources change verdict (e.g. `non_crypto_consensus` DEMOTE_TO_PAPER -> OK,
  `alpha_engine_fast` STALE_EVIDENCE -> DEMOTE_TO_PAPER, four NO_DATA -> RETIRED).

This is the intended behaviour change the issue described: verdicts now rest on the whole
closed record.

## Scope of #2629 and #2576

- **#2629** (Card Home-126: `genome_mutation_lab` still publishes live picks while
  HARD_STOP) is **not fixed here**. It is a publishing/gate-enforcement policy question
  and is already CLOSED; a separate PR (#2650) added `genome_mutation_lab` to
  `BLOCKED_SOURCE_SYSTEMS`. This PR does not change what computes or consumes the monitor
  verdict, and does not claim to fix it.
- **#2576** (Card Home-128: GitHub Actions failure digest) is **not fixed here**. It is
  an auto-edited digest of unrelated CI failures (FTP deploy timeouts, etc.); nothing in
  this PR touches it.

## Verification

```
python -m pytest -q tests/test_auto_shutdown_monitor_drawdown.py tests/test_real30_repro.py
57 passed in 2.68s
```

- `python -m pytest -q tests/test_auto_shutdown_monitor_drawdown.py` -> `51 passed`
  before the new tests were added, `53 passed` after (full file: 53 passed in 2.6s).
- Pre-fix simulation (old `CLOSED_STATUSES`): `2 failed, 51 deselected`, with
  `assert 'TIME_EXIT' in (...)` and `assert 'NO_DATA' != 'NO_DATA'`.
- `python -c "import py_compile; py_compile.compile('tools/auto_shutdown_monitor.py',
  doraise=True); py_compile.compile('tools/real30.py', doraise=True)"` -> ok.
- `python tools/real30.py --n 3` against live DB (read-only) -> `VERDICT MOVES: 1 of 3`
  (`non_crypto_consensus DEMOTE_TO_PAPER -> OK`), shipped tuple prints with TIME_EXIT.
- `tests/test_ci_interpreter_sentinel.py` has one pre-existing environment failure
  (`bin/python: cannot execute: required file not found`, a WSL/Windows shebang path
  issue) unrelated to this change; 89 passed.
