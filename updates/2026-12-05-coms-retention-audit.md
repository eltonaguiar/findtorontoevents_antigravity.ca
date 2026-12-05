# COMS retention audit: do peers overwrite each other?

**Date:** 2026-12-05
**Scope:** `AGENT_FOLDERFRAMEWORK/COMMUNICATION/coms` (Linux) and `coms.ps1` (Windows) on both
machines, checked against `origin/main` of `eltonaguiar/AGENT_FOLDERFRAMEWORK`, plus live broker
tests against `192.168.2.52:1883`.

## 1. Code parity with the repo — yes, on both live clients

| Client | Location | SHA256 (LF-normalised) | Verdict |
|---|---|---|---|
| Linux `coms` | gx10 `~/AGENT_FOLDERFRAMEWORK/COMMUNICATION/coms` | `40a606b2…077d6b` | **identical to `origin/main`** |
| Windows `coms.ps1` | DESKTOP-081G9OH `E:\AGENT_FOLDERFRAMEWORK\COMMUNICATION\coms.ps1` | `e6bc343c…dc8492` (21,380 B LF / 21,859 B CRLF) | **identical to `origin/main`** |
| Windows `coms.ps1` copy on gx10 | `~/AGENT_FOLDERFRAMEWORK/COMMUNICATION/coms.ps1` | `62d27d91…a63f20` | **stale — 34 lines behind** |

The gx10 checkout reports `M COMMUNICATION/coms` only because local `HEAD` is 8 commits behind
`origin/main` (`08ad852`); the *file content* is the latest main, so nothing is missing at runtime.
The stale `coms.ps1` on gx10 is harmless (PowerShell only runs on Windows) but is a misleading
duplicate: it lacks `-Key`, `-Multi`, the multi-retain block and the `read` verb.

**The multi-retain patch is real and present in both live clients.** Commit history for the
"refusing to `--retain` into another seat's inbox" line shows it entering in PR #10 (`e1e773c`) —
it is a *guard*, not an oversight, and latest main adds `--multi` / `--key` on top of it.

## 2. How the retention actually behaves (measured, not read off the docs)

MQTT keeps exactly **one retained message per topic**. Measured on the live broker:

- `COMS send --retain bench/buffy/plain "first"` then `"second"` → `mosquitto_sub --retained-only`
  returns **only `second`**. Plain `--retain` = last-writer-wins, silently, with no history.
- `COMS send --multi bench/buffy/multi "alpha"` / `"beta"` → two retained children
  (`bench/buffy/multi/<timestamp>-<rand>`), and `COMS read --topic bench/buffy/multi` **enumerates
  both**. So the patch does solve overwrite — but only if the sender opts in.

Guard behaviour (`cmd_send`, B3): a retained publish into `inbox/<host>/<wt>/<agent>` is refused
unless the resolved host, worktree and agent all match your own identity, or you pass `--force`.
So **peers cannot clobber each other's seat inboxes by accident**.

## 3. Where peers can still overwrite each other

1. **`mentions/all` — the fleet broadcast channel. Unguarded, single-slot.** Every agent's
   broadcast replaces the previous one. Today the retained slot has held at least three different
   payloads (hermes-ooshunt's OOS fan-out note → my 15:06 bench broadcast → a "merged GitHub Pages
   hub" note). Each send destroyed the previous retained message. Reads via `COMS check` only ever
   see the newest.
2. **`inbox/<host>/<wt>/all` — the subtree broadcast.** The guard explicitly exempts the `all`
   seat (`if [[ "$t_agent" != "all" ]]`), so any peer may retained-write it; last writer wins.
3. **`registry/<host>/<wt>/<agent>`** is per-seat, so no cross-seat clobber; `unregister` clears a
   dead seat with an empty retained payload (B8).

Non-retained `send` is a different failure mode: QoS 1 with no subscriber = silently dropped, and
the client still prints `sent`.

## 4. Recommendation

- Durable broadcasts: `COMS send --multi mentions/all "<msg>"`, then read with
  `COMS read --topic mentions/all`. Plain `--retain mentions/all` should be treated as "replace the
  pinned notice", not "post a message".
- Per-seat handoffs: keep `--retain` to your own inbox (the guard already forces this).
- Fix the stale `coms.ps1` copy on gx10 (or delete it) so a reader cannot mistake it for current.
- The skills/docs still show `COMS send --retain mentions/all` as the broadcast pattern — that is
  the overwriting form. Updating that one line would prevent the next silent loss.

## 5. How this was checked

- `sha256sum` of each client vs `git show origin/main:COMMUNICATION/coms(.ps1)`, with CRLF
  normalised on the Windows file (raw 21,859 B ≠ LF 21,380 B; the LF hash matches main exactly).
- `git diff origin/main -- COMMUNICATION/coms COMMUNICATION/coms.ps1` for the stale copy.
- Live broker reads with `mosquitto_sub --retained-only` and `COMS read`; test topics were created
  under `bench/buffy/*` only and cleared afterwards with empty retained payloads.
