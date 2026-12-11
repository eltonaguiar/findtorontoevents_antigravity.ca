# Runbook — pausing / restoring opencode's short-interval automations

Date: 2026-12-10
Tool: `bin/opencode-pause-automations.py`
State file: `~/.config/opencode/automations-before.json`

## What this controls

opencode's background service runs scheduled automations stored in the `automation`
table of `~/.local/share/opencode/opencode.db`. There is **no CLI subcommand** for
them (`opencode --help` lists: upgrade, uninstall, acp, api, debug, auth, mcp,
plugin, models, stats, mini, run, session, service), so the DB is the only control
surface — which is also why this is a script and not a documented workflow.

As of 2026-12-10 there were 54 automations (49 `done`, 4 `active`, 1 `paused`).
The two that matter for background load:

| name | trigger | runs by 2026-12-10 | directory |
|---|---|---|---|
| `gha-monitor-extract` | every 30 minutes | 96 | `C:\temp\123` |
| `gha-review-wakeup` | every 60 minutes | 48 | `C:\temp\123` |

A third, `GHA dedup loop wakeup` (every 6 hours), is left running.

## Pause (safe order)

The service must be stopped first. If it is running, it can write a cached automation
row back over the update and the pause silently does not stick.

```bash
opencode service stop
python bin/opencode-pause-automations.py --pause
opencode service start
python bin/opencode-pause-automations.py --status
```

What `--pause` does: saves the current `{id, name, status, run_count, next_due_at,
last_run_at, trigger}` for both targets to the state file, then sets `status='paused'`
and `next_due_at=null` so nothing fires.

Expected result: both rows `status=paused`, `next_due=None`, and the machine-wide
count of active automations drops by two.

## Restore

```bash
opencode service stop
python bin/opencode-pause-automations.py --restore
opencode service start
python bin/opencode-pause-automations.py --status
```

`--restore` replays the recorded `status` per `id`. Note it restores only `status` —
`next_due_at` is recomputed by the service on the next tick, so the first run after a
restore may be immediate.

## Check without changing anything

```bash
python bin/opencode-pause-automations.py --status
```

## If something goes wrong

- **Service will not start after the edit.** The DB is the only thing touched. Verify
  integrity: `python -c "import sqlite3;print(sqlite3.connect(r'C:/Users/<user>/.local/share/opencode/opencode.db').execute('pragma integrity_check').fetchone())"`.
  If that fails, the pre-change DB copies under `~/.local/share/opencode/` are the
  fallback (one 604.9 MB `opencode.db.bak-freebuff-delete-*` copy was kept on 2026-12-10).
- **State file lost.** `--restore` needs it; without it, set the two rows back manually:
  `update automation set status='active' where name in ('gha-monitor-extract','gha-review-wakeup');`
- **A row keeps flipping back to `active`.** Something is still running — check
  `opencode service status`, stop the service, and confirm no other agent session is
  writing to the DB.

## Why this file exists

The pause was originally done with a throwaway script under `.tmp-issues/`. This is the
permanent version: same logic, explicit `--pause/--restore/--status`, state kept beside
the global opencode config instead of in a temp directory that a cleanup would delete.
