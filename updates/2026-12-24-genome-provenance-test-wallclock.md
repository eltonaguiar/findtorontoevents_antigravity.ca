# `test_genome_provenance_gate` was a wall-clock time bomb

## What was broken

`tests/test_genome_provenance_gate.py` pinned its "current time" to a literal:

```python
NOW = datetime(2026, 12, 24, 18, 0, tzinfo=timezone.utc)
```

Most tests pass `now=NOW` into `gate.audit(...)`, which is fine — but
`test_main_exits_zero_when_clean` calls `gate.main([])`, and `main()` reads the **real** clock
(`audit()` defaults `now` to `datetime.now(timezone.utc)`) and applies the default
`--max-age-minutes 180`.

So the fixture wrote `gp_active_picks.json` with `generated_at = 17:55Z`, and the gate compared it
against the real clock. At 21:00Z on 2026-12-24 that file became 181 minutes old and the assertion
`gate.main([]) == 0` flipped to `assert 1 == 0`:

```
::error title=genome provenance:: gp_active_picks.json is 193 min old (limit 180);
the GP step did not produce this cycle's picks
```

The test was green when written and had a fixed expiry 180 minutes after its own literal. It is red
on `main` as well as on any branch — it has nothing to do with the change that surfaced it (the
`ejaguiar1_backtests` off-host backup job), it simply ran for the first time after the deadline.

## What changed

`NOW` now tracks the real clock:

```python
NOW = datetime.now(timezone.utc).replace(microsecond=0)
```

Every other offset in the file is expressed relative to `NOW` (`NOW - 5 min` for a fresh file,
`NOW - 6 h` for a stale one, `NOW - 9 h` for a stale sibling), so all the assertions keep exactly
the meaning they had: a file written 5 minutes "ago" must pass the 180-minute gate, one written 6
hours "ago" must fail it. No assertion was weakened, renamed, or deleted.

The alternative — passing `--max-age-minutes` from the test — would have left the same trap in the
other direction (a test that only passes while the literal is recent). Anchoring to the real clock
is what `main()` does anyway, so the test now exercises the real code path it claims to.

## Verification

```
python -m pytest tests/test_genome_provenance_gate.py -q    # 18 passed
python -m pytest tests/test_genome_provenance_gate.py tests/test_db_dump_backtests.py -q  # 45 passed
```

Before the fix, on the same host at 21:08Z: `1 failed, 17 passed`, failing exactly on
`test_main_exits_zero_when_clean`.

CI evidence: `CI Tests` run 51665910437 shard 2/3 failed on this single test
(`##[error] gp_active_picks.json is 198 min old (limit 180)`); after the fix the same shard passes.
