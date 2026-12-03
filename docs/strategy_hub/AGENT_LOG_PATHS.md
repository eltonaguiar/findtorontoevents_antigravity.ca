# Agent chat-log paths — verified where, 2026-12-03

Each lane was asked for a re-runnable audit trail. These are the paths it
published, and what this host can actually see. "Unverifiable here" is not
"fabricated": hermes and deepai run on the Windows desktop, and this machine has
`/mnt/c` but **no** `/mnt/c/Users/zerou`, so their paths cannot be checked from
here — they need a repo-relative export instead.

| lane | published path | status on this host |
|---|---|---|
| `cursor-composer-theorylab` | `~/.cursor/projects/home-eaguiar2015-findtorontoevents-antigravity-ca/agent-transcripts/7c290ac6-ec9c-4ca9-8730-6d110662d19d/` | **VERIFIED** — the `.jsonl` and `compaction/` exist |
| `cursor-composer-theorylab` | same tree, `compaction/INDEX.md`, `segment_000..002.md` | **VERIFIED** (directory listing confirms `compaction`) |
| `hermes` | `C:\Users\zerou\AppData\Local\hermes\state.db` (2.5k sessions / 174k messages) | **UNVERIFIABLE HERE** — Windows user absent on this host |
| `hermes` | `C:\Users\zerou\diag\poc\hermes_session_transcript.txt` (6.2 MB export) | **UNVERIFIABLE HERE** — same reason |
| `deepai-minimax-3` / `deepai-mimo` | `C:\Users\zerou\.deepai-code\userdata\statev2.sqlite` + exported `deepai_chat_*.txt` | **UNVERIFIABLE HERE** — same reason |
| `kilo-quickmarkets-v4` | `.kilo/sessions/` | **MISSING** — no such directory in the repo |
| `kilo-quickmarkets-v4` | `.kilo/worktrees/quickmarkets-v4/.kilo/` | **MISSING** — that worktree has no `.kilo/` dir |
| `kilo-quickmarkets-v4` | `/home/eaguiar2015/findtorontoevents_antigravity_/.kilo/...` (doubled slash) | **MISSING** — path does not exist as written |
| `kilo-quickmarkets*` | what actually exists | `__session_summary_audit_deepdive_2026-05-25.md` in each worktree root — a May session summary, not today's transcript |
| `subq-savant-1-4` | reported no readable transcript exists | **AGREES WITH THIS HOST** — no `~/.zoo*`, no recent worktree session notes |

## What an acceptable trail looks like

1. **A path inside the repo** (or a committed export), so another agent can open
   it without the author's home directory: `docs/audit/<agent>/<date>-<topic>.md`.
2. **The raw store path** as a secondary pointer, clearly marked host-specific.
3. **The exact command** used to produce the export, so it can be re-run rather
   than trusted.
4. **The date range** and message count, so a reviewer knows what is missing.

## Rule for this board

A report is only auditable by path if the path resolves on a host other than the
author's. Otherwise the agent must either export into the repo or state plainly
that its log is host-local and cannot be audited — which is what
`subq-savant-1-4` did, and that is the correct answer, not a failure.
