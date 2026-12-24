# Secret-rotation gate: a narrowed checkout made every consumer look deleted

Card: Agent Kanban `Home-84` (the daily secret-rotation gate, and PR #2677's
`DB_PASS_*` entry).

The gate is `.github/workflows/secret-rotation-check.yml`, cron `13 7 * * *`,
running `tools/check_secret_rotation.py`. It is meant to exit 1 while a
registered credential is inside its `warn_days` window or past `expiry`, open
exactly one sticky `[security]` issue, and close that issue by itself on the
first green run. Three things were wrong with it once `DB_PASS_*` was added to
the registry. That entry landed with PR #2677 as `6500b37bb94` on 2026-12-24;
every scheduled run before that merge carried `GH_PAT` alone and was green, so
the first fire to exercise this path is the `13 7 * * *` run after it.

Measured on a real dispatched run, `51657293471`, ref `fix/db-password-rotation`
at `eec40d36cd0f`, 2026-12-24T19:58:33Z, conclusion `failure`.

## Defect 1 - the gate could never clear

The checkout used `sparse-checkout` with exactly three paths
(`docs/secret_rotation_registry.json`,
`.github/workflows/dispatch-registry-changed.yml`,
`tools/check_secret_rotation.py`). `DB_PASS_*` names three consumers that are
not in that set, so the tool's consumer-existence check reported each of them
missing:

```
malformed: DB_PASS_* (...): consumer 'db_sync.py' does not exist
malformed: DB_PASS_* (...): consumer 'tools/test_db_credentials.py' does not exist
malformed: DB_PASS_* (...): consumer 'tools/probe_db_password_liveness.py' does not exist
```

Those are false: all three files exist in the repository. The consequence is
not a red run that clears after the owner rotates - it is a job that exits 1
forever, and a sticky issue whose own text ("This issue closes itself the next
time the daily check passes") can never come true. That is the exact
red-run-nobody-reads the workflow header says it exists to prevent.

Reproduced locally by copying only the three sparse paths into a scratch tree
and running the workflow's command: exit 1. Moving the `DB_PASS_*` expiry
forward and re-running in that same tree: **still exit 1**, three consumer
failures. In a full checkout the same registry gave exit 0.

Fix: drop `sparse-checkout` from the checkout step. Padding the list with the
three paths would only move the trap - the next consumer added to the registry,
or the next consumer outside the listed paths, breaks the gate again. Cost is
one shallow full-tree checkout (61,220 files) inside a `timeout-minutes: 10`
job.

## Defect 2 - the per-row error named the wrong consequence

`tools/check_secret_rotation.py` printed a hardcoded suffix for every due row:

```
- the registry mirror fast path dies silently when this credential does
```

That is true of `GH_PAT` and false of a database password - the registry row
carries its own accurate `on_expiry` text, which the tool already had but did
not read. The tool now carries `on_expiry` onto the row and prints it, falling
back to "nothing in this repository observes its expiry" when the registry has
no consequence declared.

## Defect 3 - the sticky issue never named the database password

The title was the fixed string `[security] fast-path credential rotation due`
and the body was generic, so an operator scanning titles could not tell
`GH_PAT` from `DB_PASS_*`, and the body actively told the reader to go find out
in the step summary.

The paging step now reads `diag/secret_rotation_check.json` (which the check
step writes before exiting 1) and names the due entries:

- title: `[security] fast-path credential rotation due: DB_PASS_*`
- body headline: `**Due: \`DB_PASS_*\`**` plus each entry's expiry, days left
  and owner.

The `[security] fast-path` prefix is preserved, so both the dedupe filter and
the clearing step's `startswith` filter still match. Nothing here can leak a
value: the registry holds names, owners, expiries and purposes, never a secret.

## Verification

Run after the last edit:

| check | result |
| --- | --- |
| post-merge tree (PR branch files + fixed tool), `--today 2026-12-24` | exit **1**, `0` consumer failures, one `::error::` naming `DB_PASS_*` and its own consequence |
| same tree, `DB_PASS_*` expiry moved to 2027-03-01, `--today 2026-12-25` | exit **0**, "all credentials inside their declared expiry" - the issue can close itself |
| `python -m pytest tests/test_check_secret_rotation.py -q` | 9 passed |
| `actionlint .github/workflows/secret-rotation-check.yml` | clean |
| `yaml.safe_load` on the workflow; `bash -n` on every `run:` block | parses |
| paging step driven with a stub `gh`, no open issue | one `gh issue create`, title `[security] fast-path credential rotation due: DB_PASS_*` |
| paging step driven with a stub `gh`, issue `#4321` open | one `gh issue comment 4321`, **no** create - exactly one issue |
| the real run's artifact + title/body | `0` runs of 6+ digits, no password, no secret value |

Not fixed here, and out of scope: the credential itself. `DB_PASS_*` is expired
and rotation is panel-only (no `CREATE USER` / `ALTER USER`; `mysql.user` is
errno 1142), so only the account owner can move the expiry. The PR that carries
this fix touches neither the credential nor PR #2677, which merged as
`6500b37bb94` before this branch's base.
