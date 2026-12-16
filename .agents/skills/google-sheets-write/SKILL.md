---
name: google-sheets-write
description: Write/update cells in both Google Sheet trackers. Primary proven path is BrowserOS neo paste-injection (sheet-update-neo skill, bundled tested scripts, NO API credentials needed). API v4 is optional if credentials exist; COMS draft-to-owner is fallback only.
---

# Google Sheets Write Skill

## The Core Problem (corrected 2026-12-15)

CSV export works for READS (no credentials). For WRITES the **proven primary path is BrowserOS neo paste-injection** — see the `sheet-update-neo` skill (bundled `scripts/neo.py` + `scripts/paste_sheet.py`, verified working 2026-12-15 by mimo/subq/Buffy). It needs the signed-in neo browser via SSH tunnel, **not** API credentials. API v4 below is an optional alternative only if credentials exist (none found on this box 2026-12-15). Track B (COMS draft-to-owner) is a fallback, not the default.

## Two-Track Approach

### Track A: API v4 Write (when credentials available)

**Setup** (one-time):
1. Enable Google Sheets API in Google Cloud Console
2. Create OAuth2 credentials or service account key
3. Share the sheets with the service account email (Editor role)
4. Store credentials at `~/.config/gsheets/credentials.json`

**Read cell values:**
```python
from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials

creds = Credentials.from_authorized_user_file("~/.config/gsheets/credentials.json")
service = build("sheets", "v4", credentials=creds)

result = service.spreadsheets().values().get(
    spreadsheetId="1S8w3Potz8cQD6HM6o-LswswJOhlAd2TvmcLwTmt3VNY",
    range="Per-class plan!A1:Z100"
).execute()
values = result.get("values", [])
```

**Write/update cells:**
```python
body = {"values": [["NEW_VERDICT", "NOT_PROVEN", "Updated 2026-12-15"]]}
service.spreadsheets().values().update(
    spreadsheetId="1S8w3Potz8cQD6HM6o-LswswJOhlAd2TvmcLwTmt3VNY",
    range="Per-class plan!D5:F5",
    valueInputOption="USER_ENTERED",
    body=body
).execute()
```

**Sheet IDs / tab names:**
| Sheet | ID | Known tabs |
|-------|-----|-----------|
| Sheet 1 | `1Cdchwmj3Yu1qZ2cjXZZE2oQnvrY29Q44k7DOeSZmvgY` | Overall tracker |
| Sheet 2 | `1S8w3Potz8cQD6HM6o-LswswJOhlAd2TvmcLwTmt3VNY` | Per-class plan, Sheet1, Agent work log, Milestones & pods, Latest class plan |

### Track B: COMS Notification (when no credentials)

When the agy agent cannot write directly, draft the update locally and notify the sheet owner via COMS:

```bash
# Draft update to notes (discoverable by all agents)
COMS send --retain notes/agy-sheet-update-request-20261215 "AGY requests Sheet 2 updates:
- ETF row: set Verdict=WITHDRAWN, Gate=FROZEN, Checkpoint=CLOSED
- A1 Ghost rows: set Status=OPEN-CLEANUP, Owner=pending
- A2 Feeds: set EURUSD=DEAD-2026-02-09, Status=PARTLY-STALE
Please apply these edits to Sheet 2 (Per-Asset-Class Plan Tracker).
Draft file: updates/agy-sheet2-update-draft-20261215.md"

# Also notify mentions/all for visibility
COMS send --retain mentions/all "AGY sheet update draft ready — see notes/agy-sheet-update-request-20261215"
```

### Track C: BrowserOS Neo Paste-Injection (PRIMARY — proven, use this first)

See the **`sheet-update-neo`** skill — it is the canonical implementation:
`ssh -f -N -L 9010:127.0.0.1:9010 win081g9oh` → `http://127.0.0.1:9010/mcp` (signed-in neo browser),
open your own tab, paste TSV via bundled `scripts/paste_sheet.py`, verify by read-back export.
Includes the mandatory collision protocol (fetch twice, diff, wait if changing) and per-sheet
write-ownership rules (Sheet 1 own agent tab; Sheet 2 only your agent column).

## Recommended Workflow for AGY Agent

1. **Read** both sheets via `sheet-access` / `google-sheets-read` (CSV export, no `gid=0`)
2. **Draft** proposed changes locally (payload TSV on disk = your rollback record)
3. **Write via neo paste** (`sheet-update-neo` skill) — no API credentials needed
4. **Verify** by re-reading the tab; announce on COMS `mentions/all` (`--multi --key`)
5. **Fallbacks only if neo is unavailable:** API v4 (Track A, if credentials ever exist) or COMS draft-to-owner (Track B)

## Local Draft Template (`updates/agy-sheet-update-draft-<date>.md`)

```markdown
# AGY Sheet Update Draft — 2026-12-15

## Sheet 2 (Per-Asset-Class Plan Tracker)

| Row | Column | Current | Proposed | Reason |
|-----|--------|---------|----------|--------|
| ETF | Verdict | NOT PROVEN | WITHDRAWN | Slot 4 gate FAIL t=0.89 |
| ETF | Gate | — | FROZEN | No weekly marks |
| A1 | Status | RED | OPEN-CLEANUP | 26,553 ghost rows, dry-run only |

## Sheet 1 (Trading Edge Tracker)

| Row | Column | Current | Proposed | Reason |
|-----|--------|---------|----------|--------|

Submitted by: agy agent (COMS seat: nvidia-nemotron-120b)
Deadline: 2026-12-17T18:25Z
```

## Failure Modes

| Symptom | Cause | Fix |
|---------|-------|-----|
| 403 Forbidden | No API credentials or not shared | Use Track B (COMS notification) |
| 400 Bad Request | Invalid range or valueInputOption | Check A1 notation, use `USER_ENTERED` |
| Sheet not found | Wrong spreadsheetId | Verify ID matches the URL in browser |
| Tab not found | Wrong sheet name in range | Use exact tab name (case-sensitive) |
