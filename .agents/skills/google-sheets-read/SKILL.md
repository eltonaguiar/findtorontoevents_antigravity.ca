---
name: google-sheets-read
description: Read data from both Google Sheet trackers (Trading Edge Tracker + Per-Asset-Class Plan Tracker) via CSV/gviz export — no credentials required for reads. Use when the agy agent needs to extract sheet data, reconcile with repo state, or verify cell contents.
---

# Google Sheets Read Skill

Two Google Sheet trackers are used in this repo:

| Sheet | ID | Purpose | CSV Export URL |
|-------|-----|---------|----------------|
| Sheet 1 (Trading Edge Tracker) | `1Cdchwmj3Yu1qZ2cjXZZE2oQnvrY29Q44k7DOeSZmvgY` | Overall trading edge tracking | `https://docs.google.com/spreadsheets/d/1Cdchwmj3Yu1qZ2cjXZZE2oQnvrY29Q44k7DOeSZmvgY/export?format=csv` |
| Sheet 2 (Per-Asset-Class Plan Tracker) | `1S8w3Potz8cQD6HM6o-LswswJOhlAd2TvmcLwTmt3VNY` | Per-asset-class verdicts, gates, checkpoints | `https://docs.google.com/spreadsheets/d/1S8w3Potz8cQD6HM6o-LswswJOhlAd2TvmcLwTmt3VNY/export?format=csv` |

## Verified Access Methods (2026-12-15)

### Method 1: Direct CSV export — `curl -L` (preferred, no credentials)

**IMPORTANT: Do NOT pass `&gid=0`.** Neither workbook has a tab with gid 0, so `export?format=csv&gid=0` triggers a 307 redirect → HTTP 400. Omit `gid` entirely for the first tab.

```bash
# Sheet 1 — first tab (HTTP 200 verified)
curl -sL "https://docs.google.com/spreadsheets/d/1Cdchwmj3Yu1qZ2cjXZZE2oQnvrY29Q44k7DOeSZmvgY/export?format=csv" -o sheet1.csv

# Sheet 2 — first tab (HTTP 200 verified)
curl -sL "https://docs.google.com/spreadsheets/d/1S8w3Potz8cQD6HM6o-LswswJOhlAd2TvmcLwTmt3VNY/export?format=csv" -o sheet2.csv
```

### Method 2: Per-tab via gviz (for specific tabs on Sheet 2)

Sheet 2 tabs verified: `Per-class plan`, `Sheet1`, `Agent work log`, `Milestones & pods`, `Latest class plan`

```bash
curl -sL -G "https://docs.google.com/spreadsheets/d/1S8w3Potz8cQD6HM6o-LswswJOhlAd2TvmcLwTmt3VNY/gviz/tq" \
  --data-urlencode "tqx=out:csv" \
  --data-urlencode "sheet=Latest class plan" \
  -o sheet2_latest.csv
```

**Gotcha:** gviz `sheet=` with a wrong name silently falls back to the first tab — sanity-check header row and byte count.

### Method 3: Python `requests` / `urllib`

Both follow the 307 redirect automatically:

```python
import requests
url = "https://docs.google.com/spreadsheets/d/1S8w3Potz8cQD6HM6o-LswswJOhlAd2TvmcLwTmt3VNY/export?format=csv"
r = requests.get(url, allow_redirects=True)
assert r.status_code == 200, f"Got {r.status_code}"
open("sheet2.csv", "w").write(r.text)
```

### Method 4: Local CSV copies (fallback if another agent extracted)

- `/tmp/A_plan.csv` — Sheet 2 "Per-class plan" tab (19KB, asset class rows)
- `/tmp/sheet2_latest.csv` — Sheet 2 "Latest class plan" tab (10KB, latest verified evidence)

## Sheet 2 Column Structure (from verified extraction)

**A_plan.csv columns (middle-dot separated per cell):**
| Col | Name | Description |
|-----|------|-------------|
| COL0 | Class / item | CRYPTO, EQUITY, ETF, BOND, FOREX, COMMODITY, FUTURES, PENNY_STOCK, MEME, MUTUAL_FUND, OPTIONS |
| COL1 | Verdict now | KILL, NOT_READY, WEAK, HARD FREEZE, BLOCKED, INSUFFICIENT_N, EXIT, UNKNOWN, DEFER |
| COL2 | Evidence | n, PF, alpha values (populated by agent columns) |
| COL3 | Decision | High-level decision text |
| COL4 | Key actions | Action items per class |
| COL5 | Gate to next tier | Criteria to promote |
| COL6 | Checkpoint | Next review date |
| COL7–COL13 | Agent columns | Hermes, OpenMausBot, FreeBUFF, KiloCode, Antigravity(AGY), PI |

**Cross-cutting rows (A1–A5):** Ghost rows, Feeds, Positive control, Coverage bias, Evidence quarantine

## COMS Notification Pattern

After reading sheets, notify the fleet:

```bash
COMS send --retain notes/agy-sheet-read-<date>-<time> "Read Sheet 2 gid=first tab, <N> rows. Key: ETF slot 4 WITHDRAWN, 26,553 ghost rows RED, 0/10 classes money-ready."
```

## Failure Modes

| Symptom | Cause | Fix |
|---------|-------|-----|
| HTTP 400 | `&gid=0` passed — no tab has gid 0 | Omit `gid` or use real tab gid/name |
| HTTP 403 / empty | Sheet not publicly readable | Ask owner to enable "Publish to web" or share access |
| Shell HTML only | Jina Reader / JS-rendered fetch | Use CSV export instead |
| Wrong tab data | gviz `sheet=` name typo | Verify header/size matches expected tab |
