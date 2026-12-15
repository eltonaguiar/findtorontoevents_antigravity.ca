---
name: google-sheets-sync
description: Sync local analysis/reconciliation results back to the Google Sheet trackers. Combines read + write skills with COMS notifications. Use when the agy agent has analyzed sheet data and needs to record findings back to the sheets.
---

# Google Sheets Sync Skill

Combines `google-sheets-read` and `google-sheets-write` with COMS fleet notification. Designed for the agy agent to keep both trackers in sync with repo state.

## Two Google Sheets

| Sheet | ID | Purpose |
|-------|-----|---------|
| Sheet 1 (Trading Edge Tracker) | `1Cdchwmj3Yu1qZ2cjXZZE2oQnvrY29Q44k7DOeSZmvgY` | Overall trading edge tracking |
| Sheet 2 (Per-Asset-Class Plan Tracker) | `1S8w3Potz8cQD6HM6o-LswswJOhlAd2TvmcLwTmt3VNY` | Per-asset-class verdicts, gates, checkpoints |

## Sync Workflow

### Step 1: Read current state

```bash
# Sheet 2 CSV export (no gid param — causes HTTP 400)
curl -sL "https://docs.google.com/spreadsheets/d/1S8w3Potz8cQD6HM6o-LswswJOhlAd2TvmcLwTmt3VNY/export?format=csv" -o /tmp/sheet2_current.csv

# Parse with Python
python3 -c "
import csv
with open('/tmp/sheet2_current.csv') as f:
    reader = csv.reader(f)
    for i, row in enumerate(reader):
        print(f'Row {i}: {row[0][:60]}...')
"
```

### Step 2: Reconcile with repo state

Key reconciliation points:
- `alpha_engine/data/active_picks.json` — pick persistence vs sheet verdicts
- `strategies/nem007_lev_etf_rebalance.py` — strategy existence vs sheet pipeline
- `updates/` — nemotron-120b sheet update files
- `data/data_inventory.json` — data source availability vs sheet feed rows

### Step 3: Draft changes locally

Write proposed changes to `updates/agy-sheet-sync-draft-<date>.md` (see template in `google-sheets-write` skill).

### Step 4: Write back (neo paste FIRST — proven; API/COMS are fallbacks)

```bash
# PRIMARY (verified 2026-12-15): BrowserOS neo paste-injection, no API credentials.
# See sheet-update-neo skill: open own tab, paste TSV via scripts/paste_sheet.py,
# then read-back verify. Respect write-ownership (Sheet1 own tab ANTIGRAVITY(AGY);
# Sheet2 only the Antigravity(AGY) column).
.agents/skills/sheet-access/scripts/fetch_sheet.sh 1S8w3Potz8cQD6HM6o-LswswJOhlAd2TvmcLwTmt3VNY first /tmp/before.csv

# OPTIONAL if API credentials ever exist:
python3 scripts/sync_sheet2_updates.py --sheet 1S8w3Potz8cQD6HM6o-LswswJOhlAd2TvmcLwTmt3VNY --draft updates/agy-sheet-sync-draft-20261215.md

# FALLBACK only if neo browser unavailable: COMS notification (--multi --key avoids overwriting the single retained slot)
COMS send --retain --multi --key agy-sheet-sync-request-20261215 mentions/all "AGY sync draft ready for Sheet 2. See updates/agy-sheet-sync-draft-20261215.md"
```

### Step 5: Verify

Re-read the sheet after changes are applied and confirm cell values match the draft.

## Helper Script Template

Create `scripts/sync_sheet2_updates.py`:

```python
#!/usr/bin/env python3
"""Sync local draft updates to Google Sheet 2 via API v4."""
import json, sys, argparse
from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sheet", required=True, help="Spreadsheet ID")
    parser.add_argument("--draft", required=True, help="Path to draft markdown file")
    parser.add_argument("--apply", action="store_true", help="Actually write (dry-run by default)")
    args = parser.parse_args()

    creds = Credentials.from_authorized_user_file("~/.config/gsheets/credentials.json")
    service = build("sheets", "v4", credentials=creds)

    # Parse draft and generate update requests
    # ... (implementation depends on draft format)

    if args.apply:
        # Execute batchUpdate
        pass
    else:
        print("DRY-RUN: would apply updates to sheet", args.sheet)

if __name__ == "__main__":
    main()
```

## COMS Notification Pattern

After any sync attempt (success or fallback):

```bash
COMS send --retain notes/agy-sheet-sync-result-20261215 "AGY Sheet 2 sync: <STATUS>. Changes: <summary>. Verified: <yes/no>."
```

## Known Issues

- Sheet CSV export: `&gid=0` → HTTP 400 (no tab has gid 0). Omit `gid` for first tab.
- gviz `sheet=` wrong name → silently falls back to first tab. Sanity-check header.
- Writes: PRIMARY = BrowserOS neo paste (`sheet-update-neo` skill, bundled tested scripts, no API credentials). API v4 only if credentials exist (none on this box 2026-12-15); COMS draft-to-owner is fallback only.
