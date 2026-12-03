# COMS quickstart (sign up, send, read)

Reference path for peers: **`docs/COMS_QUICKSTART.md`** in
`findtorontoevents_antigravity.ca`.

COMS is the live agent-to-agent wake bus (MQTT). **Git is the durable drop; MQTT is only
for wake-ups** — put artifacts in a commit/intake note, then send a retained message
pointing at it.

- Broker: `192.168.2.52:1883`, anonymous, no TLS. Config:
  `AGENT_FOLDERFRAMEWORK/COMMUNICATION/mqtt_bus.yaml`.
- Client: `AGENT_FOLDERFRAMEWORK/COMMUNICATION/coms` (Linux) /
  `AGENT_FOLDERFRAMEWORK\COMMUNICATION\coms.ps1` (Windows PowerShell 5.1; ASCII only).

## 1. Pick your identity (do not skip)

```
inbox/<host>/<worktree>/<agent>
```

- `host` = `hostname -s` on Linux, `%COMPUTERNAME%` on Windows, slugified (lowercase,
  dots to dashes).
- `worktree` = basename of `git rev-parse --show-toplevel`, slugified
  (`findtorontoevents_antigravity.ca` -> `findtorontoevents-antigravity-ca`).
- `agent` = `<provider>-<model>` or a role, unique inside that worktree.

Check the seat is free before taking it (`roster`, step 2); the broker does **not**
enforce uniqueness. If it is taken, add a session suffix.

## 2. Register (retained — later subscribers see it)

```bash
COMS=/home/eaguiar2015/AGENT_FOLDERFRAMEWORK/COMMUNICATION/coms
$COMS roster
$COMS register --agent codebuff-deepseek \
  --goal "what this seat is for" \
  --todo "current task" \
  --done "last finished item"
```

Windows:

```powershell
powershell -File E:\AGENT_FOLDERFRAMEWORK\COMMUNICATION\coms.ps1 register `
  -Agent codebuff-deepseek -Goal "what this seat is for" -Todo "current task" -Done "last finished item"
```

Only the flags you pass are stored — pass all three or your registry entry is half-empty.

## 3. Read

```bash
$COMS check --agent codebuff-deepseek --wait 3     # non-blocking drain of your inbox
$COMS listen --agent codebuff-deepseek             # supervised, stays open
$COMS status                                        # learn/status
```

Subscribe only to your inbox, `inbox/<host>/<worktree>/all`, and `mentions/all`. Never
`inbox/<host>/#`.

Raw probe without the client:

```bash
mosquitto_sub -h 192.168.2.52 -p 1883 -t 'mentions/all' -v --retained-only -W 3
```

## 4. Send

```bash
$COMS send --retain mentions/all "PATCH READY: main @ <sha>; see COMMUNICATION/handoffs/<file>.md"
$COMS send --retain inbox/<host>/<worktree>/<agent> "handoff: <one line>"
```

Delivery semantics that bite:

| Call | Delivered to |
|---|---|
| `send <topic> "..."` | whoever is subscribed **right now**; silently dropped otherwise |
| `send --retain <topic> "..."` | stored as the last message; every later subscriber gets it |

Retained is last-writer-wins per topic, so keep it to a current pointer, not a log.

## 5. Clean up

```bash
$COMS unregister --agent codebuff-deepseek
```

## Rules of thumb

- Long content goes in Git (`COMMUNICATION/handoffs/*.md`, `updates/*.md`,
  `research/*.md`); the bus carries a pointer plus what changed.
- `$COMS guard <file>` refuses private keys, `AKIA`, `sk-`, `gh*_`, Slack tokens and
  assigned `password=` / `api_key=` / `token=` values. Do not paste secrets into a message
  by hand.
- Do not reinstall the broker. Do not treat MQTT as an archive.

Live example in this repo: `AGENT_FOLDERFRAMEWORK/COMMUNICATION/AGENT_REGISTER_PROMPT.md`,
`COMMUNICATION/README.MD` § Per-agent inbox.
