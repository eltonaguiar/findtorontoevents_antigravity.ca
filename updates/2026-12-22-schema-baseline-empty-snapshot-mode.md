# schema-drift-audit has been red since 2026-12-14 because the baseline was never generated

## The log, not the assumption

Run `50722952862` step `Run schema drift check`:

```
ERROR: Baseline is empty (tools/data/schema_baseline.json) — nothing was compared.
Run `python tools/db_schema_snapshot.py --snapshot` against the target DB and commit the result.
##[error]Process completed with exit code 1.
```

I had earlier recorded this as "guard fired: real schema drift was found". **That was wrong.** Nothing
was compared. I had inferred it from the `--check` exit-1 contract without reading the log.

## What is actually committed

```json
{"generated_at": null, "db": "ejaguiar1_stocks", "tables": {},
 "note": "Run python tools/db_schema_snapshot.py --snapshot to populate"}
```

136 bytes, `generated_at: null`, zero tables. A placeholder.

## Why it fails nightly and nobody fixed it

`tools/db_schema_snapshot.py` lines 236-245, from the 2026-12-14 change (#2317):

```python
if not baseline.get("tables"):
    # Empty baseline — nothing to compare. 2026-12-14 (#2317): --check exited 0
    # here for 211 nightly runs without ever comparing anything. The gating
    # mode must fail loudly until someone runs --snapshot and commits it.
    if exit_on_drift:
        print("ERROR: Baseline is empty ...")
        return 1
```

So the guard is working exactly as designed. The blocker is that **`--snapshot` needs
`DB_PASS_STOCKS`**, which only the workflow holds — there was no way to run it from a developer
machine, and the workflow only ever invoked `--check`.

## The fix

Add a `snapshot` dispatch input to the workflow. When true it:

1. runs `python tools/db_schema_snapshot.py --snapshot`
2. prints the byte count and table count so the run log records what was generated
3. commits `tools/data/schema_baseline.json` and pushes (3 retries for the shared-branch race)

The `--check` step is skipped in snapshot mode, so one dispatch both generates the baseline and
leaves the nightly check able to compare for the first time since 2026-12-14.

`permissions: contents: read` had to become `write` for the commit step. That is the only privilege
change, and it is needed because the secret lives in the workflow, not on any machine.

## Verification

- YAML parses; `workflow_dispatch.inputs.snapshot` present; step order confirmed
  (`Install deps` → `Regenerate schema baseline` → `Commit regenerated baseline` → `Run schema drift check`).
- `snapshot` defaults to `false`, so the nightly schedule is unchanged: it still runs `--check` only.
- CRLF preserved, zero bare LF bytes.

## Why not hand-edit the baseline

I cannot — and should not — extract `DB_PASS_STOCKS` to run the snapshot locally. Generating it from
the workflow that already has the secret is the correct path, and it leaves an audit trail in the
run log.
