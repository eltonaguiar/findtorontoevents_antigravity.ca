# CLV capture: fail closed when the Odds API credit meter is unreadable

## What was broken

`sports-clv-closing-capture` had 25 consecutive failed scheduled runs
(2026-12-26, last success 15:29Z; issue #2816) because the DB host
`mysql.50webs.com` does not resolve. Every run died at the
`Capture Pinnacle close` step.

Underneath that outage sat a worse defect in
`live-monitor/pinnacle_closing_capture.py` `main()`: when the monthly credit
meter could not be read from the DB, the run logged
`credit meter unavailable (...); running unguarded`, set `budget=None`, and
carried on. With `budget=None`, `capture()`'s `budget_left()` is always true, so
every `/odds` call ran with **no monthly cap**. If the DB was still unreachable
at write time, `record_credit_use()` never ran either: the legs were preserved,
`CAPTURE_LOST_DB_UNREACHABLE` was emitted and the run exited 4 - with the
spend unrecorded. While the DB is down, a 500-credit month can be silently
blown, and then every capture stops.

## What changed (option (a): fail closed)

Chosen over a static fallback cap because a guessed cap still spends real
money on an account whose meter is unknown, while a skipped capture costs
nothing - the next tick ten minutes later captures the same kind of close.

- `main()` now exits **5** *before any paid call* when the meter cannot be
  read and `--ignore-meter` was not passed, printing
  `::error title=CREDIT_METER_UNREADABLE::...` and writing a report with the
  usual `totals` shape plus `totals.meter = {"status": "unreadable", ...}`
  so the workflow's stats step still finds its keys.
- A missing `SPORTS_DB_PASS` is the same verdict (the meter needs the DB), not
  a silent unguarded run.
- `--no-budget-guard` is kept as an alias of the new `--ignore-meter`, which is
  the explicit probe escape hatch: no cap, no recording, and it says so in the
  log. Nothing in the repo used the old flag, so no caller breaks.
- The existing exit-4 preservation path is unchanged: a preserved closing line
  is still written to `preserve_path` and still fails the run.

`.github/workflows/sports-clv-closing-capture.yml` gets the matching `5`
branch (its own marker, before the stats verdict) and runs
`tests/test_clv_capture_db_unreachable.py` in its offline self-test.

## How it was verified

- `tests/test_clv_capture_db_unreachable.py`:
  `test_unreadable_meter_fails_closed_before_any_paid_call`
  (meter raises -> exit 5, `capture()` never called, no preserved file, report
  says `meter.status == unreadable`),
  `test_missing_db_credential_fails_closed_without_ignore_meter`,
  `test_ignore_meter_is_the_explicit_unguarded_probe`
  (`--ignore-meter` and the `--no-budget-guard` alias), and the rewritten
  `test_write_mode_preserves_and_exits_nonzero_when_db_unreachable`, which now
  exercises the exit-4 path with a *readable* meter (the meter is what caps the
  run, it is closed, and the captured legs are preserved).
- `tests/test_sports_clv_capture_exit_status.py`: the `5` precedence cases
  (including `5` outranking a failing stats check) and
  `test_unreadable_meter_prints_its_marker`, which runs the real `run:` block
  from the workflow under `bash -e`.
- Every new test fails on `main` (exit 0 with `budget=None` instead of 5, no
  marker, `--ignore-meter` unrecognized) and passes with this change: 79 tests
  pass in the five affected suites.
