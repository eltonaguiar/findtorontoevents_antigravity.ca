# test_genome_provenance_gate: testable clock instead of a vacuous freshness test

Card: Home-111. This red blocked CI on every branch from 2026-12-24 20:55Z.

## What was broken

`tests/test_genome_provenance_gate.py::test_main_exits_zero_when_clean` failed
`assert 1 == 0` (run 51665161983, job 159703702504, shard 2/3, head `6129b9090d`)
with `##[error] gp_active_picks.json is 182 min old (limit 180)`. It was green at
20:32Z on `bc5ca2551c`.

Cause: the module stamps fixtures from a fixed `NOW = 2026-12-24 18:00Z`, so the
pick file is 17:55Z, while this one test called `gate.main([])`, which reached
`audit(now=None)` and therefore the real `datetime.now(timezone.utc)`. Three hours
past `NOW` the fixture aged past the 180-minute limit and the assertion inverted.
Every sibling test passed because it calls `gate.audit(now=NOW)` directly.

PR #2710 patched the symptom by restamping the fixture from the real clock. That is
green but vacuous: the payload is always 5 minutes old, so the test still passes if
the gate stops enforcing age entirely.

## What changed

`tools/genome_provenance_gate.py` — additive, no behaviour change:

- `def _now() -> datetime: return datetime.now(timezone.utc)` at module level.
- `audit()` uses `now = now or _now()`.
- `main()` reads the clock once through `_now()` and passes `now=` to `audit()`.

`tests/test_genome_provenance_gate.py`:

- autouse `frozen_clock` fixture monkeypatches `gate._now` to the module's `NOW`,
  so `main()` and `audit()` share one clock and fixtures stay 5 minutes old forever.
- `test_main_exits_zero_when_clean` goes back to `files(); gate.main([]) == 0` —
  honest again, because it depends on the gate reading the frozen clock.
- new `test_main_refuses_a_stale_payload_on_the_frozen_clock`: payload at
  `NOW - 4 h` gives exit 1 and `min old (limit 180)` on stdout.
- new `test_a_clock_four_hours_ahead_still_refuses_the_fresh_payload`: fresh payload,
  clock at `NOW + 4 h`, exit 1 with `min old (limit 180)`.
- new `test_181_minutes_old_is_refused_on_the_frozen_clock`: 181 min refuses, 179 min passes.

The 180-minute limit and every existing assertion are unchanged.

## Verification

- `python -m pytest tests/test_genome_provenance_gate.py -q` → 21 passed (was 18).
- Mutation: removing the `frozen_clock` monkeypatch reds
  `test_main_exits_zero_when_clean` and the 181-minute test (`assert 1 == 0`), so the
  clean-run test genuinely depends on the frozen clock.
- Mutation: `if False and age_min > max_age_minutes:` in the gate reds 4 tests,
  so the suite cannot pass with the age check disabled.
- Real clock unaffected: payload 17:55Z with the wall clock at 21:05Z exits 1 with
  `190 min old (limit 180)`.

## Sweep: fixtures with hardcoded dates that call a real-clock main()/cli()

Scanned the 97 test files that call a `main()`/`cli()` entry point; for each, checked
whether its tool reads the wall clock and does age/staleness logic.

Safe (age comes from an explicit `--now`/`--as-of`, from the clock at write time only,
or from file mtimes written relative to the test run):

- `tests/test_gha_health_audit.py` → `tools/gha_health_audit.py` (`--dry-run` forces `FIXTURE_NOW`)
- `tests/test_gha_pull_ledger.py` → `tools/gha_pull_ledger.py` (record and check share the real clock)
- `tests/test_source_liveness_watchdog.py` → `tools/source_liveness_watchdog.py` (age from mtime)
- `tests/test_cohort_reconciliation.py` → `tools/cohort_reconciliation.py` (fixture-vs-fixture comparison)
- `tests/test_options_snapshot_health.py` → `tools/options_snapshot_health.py` (explicit `--as-of`)
- `tests/test_theory_tracker_sidecar.py` → `tools/build_theory_tracker_sidecar.py` (timestamp is output)
- `tests/test_run_ueps_pickers_active_sync.py` → `tools/run_ueps_pickers.py` (timestamp is output)
- `tests/test_check_ledger_artifacts.py`, `tests/test_audit3_*.py`, `tests/test_mysql_anomaly_scanner.py`,
  `tests/test_render_sidecar_status_md.py`, `tests/test_copy_trading_validation_gate.py`

Already red for a different reason, untouched (out of scope): `tests/test_data_integrity_drift.py::test_main_no_drift`
fails `assert 2 == 0` — identical fixture distributions give KS p=0.0 so all three features
report DRIFT. It passes `--now` explicitly, so it is not a clock bug.

Nothing else in the repo goes red within 24 h from this pattern.
