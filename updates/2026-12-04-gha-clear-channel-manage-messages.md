# clear-channel-command — MANAGE_MESSAGES visibility harden

**Date:** 2026-12-04  
**Lane:** theorylab  
**Run:** [`45875893722`](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/45875893722) (latest on `main`, `workflow_dispatch`, failure)

## Diagnostic (confirmed from job log)

```
INFO: Clearing channel freshpicks (ID: 1476311595977150779)
INFO: Fetched 100 messages ... Bulk deletable: 100
ERROR: Bot lacks permission to delete messages in channel 1476311595977150779
Deleted 0/100 messages from #freshpicks
##[error]Process completed with exit code 1.
```

Root cause is **external**: Discord bot role lacks `MANAGE_MESSAGES` on `#freshpicks` (`1476311595977150779`). Webhook post ≠ bot moderate. Repo/CI cannot grant Discord permissions.

Decision: **(a)** fail loudly with actionable `::error::` naming `MANAGE_MESSAGES` — not (b) skip/schedule gate (manual-only utility; honest red is correct) — plus (c) operator handoff on #1389.

## Change

- `signal_aggregator/clear_channel_command.py`: emit `::error::` on non-success with permission-named detail (digest-visible).
- `.github/workflows/clear-channel-command.yml`: header note + failure step summary / `::error` operator handoff.

## Verify

- Syntax: `python3 -m py_compile signal_aggregator/clear_channel_command.py`
- After Discord grant: re-dispatch `clear-channel-command.yml` for `freshpicks` and expect green.
