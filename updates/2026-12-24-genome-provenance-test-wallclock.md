# `tests/test_genome_provenance_gate.py` failed on every branch at 21:00Z on 2026-12-24

Not caused by the backup change that surfaced it. Recorded here because it turned `CI Tests` red on
this branch (and on `main`) and had to be fixed before any check could go green.

## Cause

The test file anchored its notion of "now" to a literal:

```python
NOW = datetime(2026, 12, 24, 18, 0, tzinfo=timezone.utc)
```

That is passed explicitly into `gate.audit(now=NOW)` by `_audit()`, so those tests are fine. But
`test_main_exits_zero_when_clean` calls `gate.main([])`, and `main()` does not accept `now` — it calls
`audit()` with the default, which is `datetime.now(timezone.utc)`, and applies the default
`--max-age-minutes 180`.

The fixture writes `gp_active_picks.json` with `generated_at = NOW - 5 min = 17:55Z`. Compared against
the real clock, that file crosses the 180-minute limit at exactly **21:00Z on 2026-12-24**. The test
had a hard-coded expiry date, three hours after it was written, and no amount of re-running changes
that.

Observed failure (`CI Tests` run 51665910437, shard 2/3, and identically on `main`):

```
##[error] gp_active_picks.json is 198 min old (limit 180); the GP step did not produce this cycle's picks
FAILED tests/test_genome_provenance_gate.py::test_main_exits_zero_when_clean - assert 1 == 0
```

## Fix

```python
NOW = datetime.now(timezone.utc).replace(microsecond=0)
```

Every other timestamp in the file is derived from `NOW` (`-5 min` fresh, `-6 h` stale, `-9 h` stale
sibling), so the assertions keep their original meaning: 5 minutes old must pass the gate, 6 hours old
must fail it. The alternative (threading `--max-age-minutes` through the test) would only move the
expiry, not remove it, and would stop exercising the default that the workflow actually uses.

No assertion was deleted, skipped, or weakened; no check was disabled.

## Verification

```
$ python -m pytest tests/test_genome_provenance_gate.py -q
18 passed

$ python -m pytest tests/test_genome_provenance_gate.py tests/test_db_dump_backtests.py -q
45 passed
```

Same host, before the fix, at 21:08Z: `1 failed, 17 passed`, failing only
`test_main_exits_zero_when_clean`.

Knock-on: `coverage ratchet (gating)` failed in the same run only because it refuses to produce a
verdict when any shard failed — `::error::a test shard did not pass (failure); no coverage verdict is
possible`. It is not an independent failure; it re-runs once the shard passes.
