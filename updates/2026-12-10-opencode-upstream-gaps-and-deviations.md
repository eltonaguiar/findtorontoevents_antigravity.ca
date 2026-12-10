# opencode: where we deviate from its design, and the upstream gaps behind it

Date: 2026-12-10 (corrected 16:00 local — see "Correction" below)
Scope: the `C:\Users\<user>` crash/hang of 2026-12-10. Companion doc:
`updates/2026-12-10-opencode-home-dir-crash-ecorun.md`.

## Correction (important — an earlier version of this doc was wrong)

I first reported that `{"mcp": {"servers": {...}}}` was "one level of extra nesting" and
flattened it to a map directly under `mcp`. **That is the V1 layout, not V2.** Ticket
#69763 was closed `NOT_PLANNED` with this explanation from maintainer `opencodejr`:

> On V2, `mcp.servers` is not an extra level of nesting. It is the documented place for MCP
> servers: "give it a unique name under `mcp.servers`. V2 does not place server names
> directly under `mcp`." The V2 config loader reads `mcp.servers` entries as V2 servers, so
> `browseros-neo` is not dropped. It also converts your flat `browse` entry from the V1
> format, which is why `opencode debug config` exits 0. To match the docs, move `browse`
> into `servers` too. **V2 uses `disabled` rather than `enabled`.** The startup error is
> from 1.4.11, which is V1.

Consequences, all applied:

- The config was put back into the documented V2 shape: `mcp.servers` containing both
  `browse` and `browseros-neo`, with `enabled` dropped (V2 has `disabled`).
- `bin/opencode-config-normalize.py` was rewritten to normalise **towards** V2
  (move any flat V1 entry into `mcp.servers`, convert `enabled:false` → `disabled:true`),
  instead of flattening.
- The 15:40:00 rewrite I had called a "clobber" **restored the documented shape**. The
  "concurrent writer" may have been right and I was wrong; the lesson is that I asserted a
  schema rule without checking the V2 docs.
- The `fatal ConfigInvalidError` at 13:16 was genuine, but it belongs to **V1 1.4.11**, and
  the fix was the 15:25 upgrade to 2.5.1 — not a config rewrite.

Verified after the revert: `opencode debug config` exits 0, `opencode mcp list` shows
`browseros-neo connected` (and `browse pending`, it spawns lazily), and a run returns
`V2_OK` with `step_finish` and exit 0.

## Tickets filed upstream (censored: no username, no key, no internal repo name)

| # | Title | State |
|---|---|---|
| [#69762](https://github.com/anomalyco/opencode/issues/69762) | snapshot capture failure in a large git repo surfaces as `Transport: ECONNRESET` and the run never exits (both modes; `snapshots:false` fixes it) | open |
| [#69763](https://github.com/anomalyco/opencode/issues/69763) | `mcp.servers` one-level nesting is fatal on 1.4.11 but silently ignored on 2.5.1 | **closed NOT_PLANNED — my premise was wrong for V2** |
| [#69765](https://github.com/anomalyco/opencode/issues/69765) | `serve --service` can wedge at ~1.5 GB RSS: port open, HTTP answers, every run blocks | open |
| [#69766](https://github.com/anomalyco/opencode/issues/69766) | an invalid flag VALUE is logged as `CliError/ShowHelp`, hiding the real option error | open |
| [#69767](https://github.com/anomalyco/opencode/issues/69767) | no way to see or reclaim per-session storage (609 MB DB, 839 sessions, four at 2.4M–3.6M input tokens) | open |
| [#69768](https://github.com/anomalyco/opencode/issues/69768) | global config has no lock or compare-and-swap | open |

Note: **#69755** ("`run` silently hangs and exits 0 when snapshot capture fails on Windows")
was filed from this machine by a parallel agent session at 15:32 local, 8 minutes before
work on #69762 started. Same failure family, different symptom framing — the two should be
read together, and the peer filed it first.

## 1. Deviations we introduced (honest list)

| # | What we did | Is it opencode's own design? | Cost / risk | How to undo |
|---|---|---|---|---|
| 1 | `"snapshots": false` in `C:\Users\<user>\opencode.json` | **Partly.** `snapshots` is a real, supported key; switching the feature *off* in one directory is the deviation — we trade checkpoints/undo for a run that terminates. | No checkpoint/undo in that directory. Delete the file once #69762 is fixed. | delete `C:\Users\<user>\opencode.json` |
| 2 | `chmod 0444` on `~/.config/opencode/opencode.json` | **No.** Nothing in opencode's design expects a read-only global config; it is a multi-agent collision guard. | **`opencode mcp add` / `opencode auth` write this file and fail while it is locked.** | `python bin/opencode-config-normalize.py --unlock` (or `chmod 644`) |
| 3 | `~/bin/opencode-config-normalize.py` | **No**, but it now targets the **documented V2 shape** rather than inventing one. It is still a second writer to the same file. | Adds a writer; idempotent, with `--check` and `--unlock`. | delete the script |
| 4 | `taskkill /F /PID <service>` | **No — and unnecessary.** `opencode service stop` / `restart` / `status` exist and are the designed way. | none now; bypasses the service's own lifecycle. | corrected; use `opencode service restart` |
| 5 | `--log-level error` (lowercase), `--print-logs`, `--standalone` | **Yes** — all documented flags on 2.5.1. | none | n/a |
| 6 | Deleting stale `opencode.db.bak-*` copies and the `snapshot.bak-*`/`shell` caches | **Yes** — our own files, not opencode state. Sessions, messages and parts untouched. | One 604.9 MB DB copy kept as a safety net. | n/a |

Not done, deliberately: no session/DB edits, no touch of `auth.json`, no provider credential
changes, no `git gc` of the home repo.

## 2. Upstream gaps that remain open

### Gap A — a failed snapshot is allowed to fail the whole turn (#69762)

- Evidence: `WARN message="failed to capture snapshot" cause="Git.OperationError: Git refresh failed"`
  9 ms before the CLI emits `Transport: ECONNRESET`; the process then never exits.
- A/B: empty dir and a tiny repo exit 0 with snapshots on; the large repo exits 0 **only**
  with snapshots off.
- Patch: treat snapshot failure as non-fatal, always terminate the run, degrade automatically
  above a worktree-size threshold.

### Gap B — `Git refresh failed` is unactionable (part of #69762)

No git subcommand, no exit code, no stderr. We had to bisect from outside (empty dir → tiny
repo → large repo → toggle flag). Patch: attach `{argv, exitCode, stderr}`.

### Gap C — the background service can wedge without saying so (#69765)

`serve --service` at ~1.5 GB RSS kept the port open and answered HTTP while every `run`
blocked with no output and no log lines; a fresh process settles at 348–460 MB and works.
Patch: `opencode service status` should report RSS/uptime/last-request/responsiveness, and the
CLI should not block forever on a connected-but-silent server.

### Gap D — a bad flag value is logged as "help requested" (#69766)

`--log-level ERROR` exits 1 after printing help, and the log records
`Cause([Fail(~effect/cli/CliError/ShowHelp: Help requested)])`. That misclassification sent
debugging in the wrong direction for a long time.

### Gap E — no session/DB compaction story (#69767)

609 MB DB, 839 sessions, 32,082 messages, 43,682 parts; top four sessions at 2.4M–3.6M input
tokens; the largest has 1,906 parts. `session list` surfaces no size/tokens and there is no
prune/compact/vacuum path.

### Gap F — nothing arbitrates concurrent config writers (#69768)

A repair landed at 15:39:08; a whole-file rewrite at 15:40:00 replaced it (size 16,381 →
16,390 B, mtime moved). The directory held 20+ `.bak-*` from several tools over two days,
549 B → 312 KB. No lock, no compare-and-swap, no last-known-good fallback. (In this instance
the rewrite restored the documented V2 shape even though I thought it was wrong — which is
exactly why a CAS + "re-read" error would help: whichever writer is right, drift must be
visible rather than silent.)

### Gap G — running automations add background load

54 automations in the DB, 4 active, 3 recurring:

| automation | interval | runs | failures | directory |
|---|---|---|---|---|
| `gha-monitor-extract` | every 30 min | 95 | 0 | `C:\temp\123` |
| `gha-review-wakeup` | every 60 min | 47 | 0 | `C:\temp\123` |
| `GHA dedup loop wakeup` | every 6 h | 1 | 0 | `C:\Users\<user>` |

The two short-interval ones were **paused on request** (state dumped to
`.tmp-issues/automations-before.json`, restore with `python .tmp-issues/pause-automations.py
--restore`). They keep a session warm and grow the DB with nobody watching.

## 3. Why we did not just "fix opencode"

Everything above lives inside the shipped binary; none of it is config-only. The only
upstream-correct knobs available were `snapshots` (used), `opencode service restart` (used
after the fact) and putting the `mcp` block into the documented V2 shape (done). Every other
row in table 1 is a local guard that should be **removed** once its gap is patched — column 5
is the exact undo for each.
