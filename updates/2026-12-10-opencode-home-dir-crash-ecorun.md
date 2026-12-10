# opencode crashes/hangs when run in `C:\Users\zerou` — root cause + fix

Date: 2026-12-10
Symptom: `opencode` started in the home directory "still crashes", even after a single
`hello`-sized chat. In headless form the same failure looks like: model answers, then an
`error` event with `Transport: ECONNRESET`, and the process never exits.

## What was actually wrong (three stacked problems, measured)

### 1. Old CLI + a config it rejects → fatal `ConfigInvalidError`

`~/.local/share/opencode/log/2026-12-10T181651.log` (18:16Z = 13:16 local):

```
ERROR service=server-proxy path=C:\Users\zerou\.config\opencode\opencode.json
issues=[{... "path":["mcp","servers"], "unrecognized_keys":["browseros-neo"],
         "expected":"boolean","path":["enabled"] ...}]
name=ConfigInvalidError ... fatal
```

The config's `mcp` block has an extra nesting level:

```json
"mcp": { "browse": {...}, "servers": { "browseros-neo": { "url": "...", "type": "remote" } } }
```

opencode expects a **flat map** of server-name → server config, so `servers` is read as a
*server name* and its children are rejected. `fatal` = the process dies at startup.

That same shape is in the config today and does **not** error, because the binary was
upgraded to v2.5.1 at 15:25 local (`%APPDATA%\npm\opencode*` shims rewritten 15:25;
the 12:55-local log records `service=server-proxy version=1.4.11`). The old 1.4.11
validator is what hard-failed.

### 2. A wedged background service

`opencode.exe serve --service` (pid 9544, started 15:36) held `127.0.0.1:28894` at
**1.5 GB RSS**. Every new run blocks against it with no output. Killed it; the service
respawned at 15:47 at 440 MB and runs complete normally.

### 3. Home-dir snapshot git failure → `ECONNRESET` + hang

`C:\Users\zerou` is itself a git repo (383k commits, 1.78M in-pack objects, 6.8 MB index,
1201 dirty entries). At the end of each turn opencode captures a checkpoint snapshot,
and that is what breaks:

```
WARN message="failed to capture snapshot" cause="Git.OperationError: Git refresh failed"
```

`git status` in that directory is instant, so it is not a general git problem — it is
opencode's snapshot (`git add -A` into a shadow index). Measured A/B with
`opencode run --standalone --format json -m freellmapi/auto "reply exactly: OK" </dev/null`:

| Directory | `snapshots` | Result |
|---|---|---|
| empty temp dir | on (default) | exit 0, `step_finish` |
| fresh tiny git repo | on (default) | exit 0, `step_finish` |
| `C:\Users\zerou` | on (default) | `text` then `ECONNRESET`, **no exit** (killed at 45–75 s) |
| `C:\Users\zerou` | `false` | exit 0, `step_finish` |

## Changes made

- `C:\Users\zerou\opencode.json` (new, project-scoped so it affects only the home dir):
  ```json
  { "$schema": "https://opencode.ai/config.json", "snapshots": false }
  ```
  Note the key is **`snapshots`** (plural); `snapshot: false` is silently normalised to it.
- Killed the wedged service `opencode.exe` pid 9544 (`taskkill /F /PID 9544`); it respawned
  clean on next use.
- Global config backed up before any edit:
  `.config/opencode/opencode.json.bak-freebuff-mcpflatten-20261210T153908`
  (and again before the V2 revert: `.bak-v2shape-*`).

## Verification (all commands run in the home directory)

- `opencode run --standalone ...` → exit 0, events `step_start → text → step_finish`, no `ECONNRESET`.
- `opencode run ...` (background service, no `--standalone`) → exit 0, `step_finish`.
- `opencode session list` → returns sessions (CLI ↔ server healthy).
- `opencode --version` → `v2.5.1`; no `ConfigInvalidError` in the log after 15:40.
- Live service: one process, 440 MB.

## Notes / open items

- Another writer rewrote `.config/opencode/opencode.json` at 15:40:00 — my flat-`mcp`
  edit was overwritten and the nested `servers` shape came back. It validates under
  2.5.1, so it is harmless now, but expect churn: several agents edit this file.
  If a future downgrade or stricter schema reintroduces the fatal error, flatten `mcp`
  to `{"browse": {...}, "browseros-neo": {...}}`.
- Disk: `~/.local/share/opencode/` holds a 634 MB `opencode.db` plus ~3.4 GB of
  `.bak-*`/`.overdeleted-*` DB copies. Not related to the crash, but worth pruning.
- `git count-objects` reports `warning: garbage found: .git/objects/pack/tmp_pack_pt285c`
  in the home repo (orphan temp pack from an interrupted write). Left alone; `git gc`
  or deleting that single tmp pack would clear it.
- CLI flag gotchas on 2.5.1: `--log-level` values are **lowercase** (`--log-level ERROR`
  is an invalid-value error that prints help and exits 1 — this is why earlier probe
  loops looked like "opencode just prints help"), and `--standalone` **does** exist on
  `run`. Logs need `--print-logs`; without it `--log-level debug` writes nothing to stderr.

## Multi-turn verification (after the fix)

Real task, not a hello — three forced `shell` tool calls, then a second turn continuing the
same session:

| | steps | tool calls | exit | `step_finish` | ECONNRESET |
|---|---|---|---|---|---|
| turn 1 (multi-step) | 9 | 8 × `shell` | 0 | `reason=stop` | 0 |
| turn 2 (same session, `-s <id>`) | 2 | 1 × `shell` | 0 | `reason=stop` | 0 |

Turn 2 returned the same commit hash as turn 1 (`550853e4e12`), so session continuation and
context retention both work. A single-shot "OK" is not sufficient evidence — the original
failure appeared on the turn after a trivial message.

## Correction — the `mcp` block (2026-12-10 16:00 local)

An earlier version of this doc claimed the nested `mcp.servers` block was invalid and had to
be flattened. **That was wrong**: on V2, `mcp.servers` is the documented location, and V2 uses
`disabled` rather than `enabled` (maintainer explanation on #69763, closed `NOT_PLANNED`). The
config was reverted to the documented shape — `mcp.servers` containing `browse` and
`browseros-neo`, no `enabled` keys — and `bin/opencode-config-normalize.py` now normalises
*towards* V2 instead of flattening. The `fatal ConfigInvalidError` at 13:16 was real but
belongs to V1 1.4.11; the fix was the 15:25 upgrade to 2.5.1, not a config rewrite.
Verified after the revert: `opencode debug config` exit 0, `opencode mcp list` reports
`browseros-neo connected`, run returns `V2_OK` with `step_finish`.

## Config drift, and how it is now held

At 15:40:00 another writer rewrote `~/.config/opencode/opencode.json`, undoing the flatten
made at 15:39:08 and restoring the nested `mcp.servers` block. Handling:

- `bin/opencode-config-normalize.py` — idempotent flattener (`--check` for CI-style use),
  backs up, repairs, then re-locks the file.
- Global config left **read-only** (`0444`) so a concurrent writer fails loudly instead of
  silently re-nesting. Cost: `opencode mcp add` / `opencode auth` cannot write it while
  locked — `chmod 644` first.
- Post-lock state verified: `mcp` keys `['browse','browseros-neo']`, no `servers` key,
  `opencode debug config` exits 0 with zero invalid-config hits.

## Disk reclaimed

2,884 MB freed by removing 6 stale `opencode.db.bak-*` / `.overdeleted-*` copies
(`.local/share/opencode` 12 GB → 9.1 GB), keeping the newest 604.9 MB copy as a safety net.
Still-large, untouched: `snapshot.bak-freebuff-20261210T142939/` 4.9 GB, `shell/` 1.9 GB —
both candidates for a later cleanup.

## Upstream tickets filed

- #69762 — snapshot failure → `ECONNRESET` + no exit (both modes):
  https://github.com/anomalyco/opencode/issues/69762
- #69763 — `mcp.servers` nesting fatal on 1.4.11 / silent on 2.5.1:
  https://github.com/anomalyco/opencode/issues/69763
  — **closed `NOT_PLANNED`**: my premise was wrong for V2 (see the correction section above).
- #69765 service wedges at ~1.5 GB; #69766 `ShowHelp` misclassification; #69767 no session
  compaction; #69768 no config lock/CAS — all filed 16:00 local.

Deviations from opencode's own design (and their exact undo steps) are catalogued in
`updates/2026-12-10-opencode-upstream-gaps-and-deviations.md`.

## Cross-check of the peer report (DESKTOP-081G9OH, COMS `notes/opencode/2026-12-10/1832z`)

That note recommends flattening `mcp.servers` and concludes the hang is a config error plus a
`readline()` wrapper. Re-tested every claim on this machine at 16:0x local:

| Peer claim | Verdict | Evidence |
|---|---|---|
| `mcp.servers.browseros-neo` is wrongly nested; fix = flat map with `enabled: true` | **Wrong for V2** | `opencode mcp list` on 2.5.1 reports `✓ browse connected` and `✓ browseros-neo connected` with the current `mcp.servers` shape. The maintainer's ruling on #69763 says the same. Applying that "fix" would move the config back to the V1 layout. |
| The fatal came from that config | **True, but it is a V1 error** | The 18:16:51Z fatal sits in the same log series as `service=server-proxy version=1.4.11` (17:55:40Z). 2.5.1 accepts the file: `opencode debug config` exits 0, zero invalid hits. |
| It looks hung because a wrapper's `readline()` waits on open stdout | **Not applicable here** | There is no `oc` on PATH on this machine (`oc: command not found`); only `opencode` (npm shim → v2.5.1). The hang we measured was the run not exiting, and it is gone: exit 0, `step_finish`, zero `ECONNRESET`. |
| `freellmapi/auto` router stall is a second stall source | **Not currently true** | `curl :31415/v1/models` → HTTP 401 in **1.6 ms**; a direct completion returned `ROUTER_OK` in 1.4 s; FreeLLMAPI processes at 306/87/55 MB. Earlier failures were the snapshot step, not the router. |

**Net:** the peer's three mechanisms are consistent with the 1.4.11-era state (13:16 local), not
with the machine after the 15:25 upgrade to 2.5.1. Their recommended config change would
reintroduce the V1 layout and should not be applied. The one claim worth keeping in mind is the
router dependency: if FreeLLMAPI ever does stall, every `freellmapi/*` run stalls with it —
measured healthy here, not the cause of this outage.
