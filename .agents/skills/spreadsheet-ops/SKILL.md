---
name: spreadsheet-ops
description: Extract, analyze, and work with Google Sheets CSV exports for the Per-Asset-Class Plan Tracker and Trading Edge Tracker. Use when the user needs spreadsheet data extraction, reconciliation with repo state, or writing analysis reports from sheet data.
---

# Spreadsheet Operations Skill

Handles extraction and analysis of two Google Sheet trackers used in this repo:

| Sheet | ID | Purpose |
|-------|-----|---------|
| Sheet 1 (Trading Edge Tracker) | `1Cdchwmj3Yu1qZ2cjXZZE2oQnvrY29Q44k7DOeSZmvgY` | Overall trading edge tracking |
| Sheet 2 (Per-Asset-Class Plan Tracker) | `1S8w3Potz8cQD6HM6o-LswswJOhlAd2TvmcLwTmt3VNY` | Per-asset-class verdicts, gates, checkpoints |

## Access (verified 2026-12-15 by mimo seat — earlier "HTTP 400 / JS-rendered only" claim was WRONG)

CSV export works fine with plain `curl -L`. The 400 came from passing `&gid=0`: neither workbook has a tab with gid 0, so the export 307-redirects and the target returns HTTP 400. **Omit `gid`** for the first tab, or use the tab's real gid / gviz `sheet=` name.

```bash
# First tab (both sheets) — HTTP 200 verified
curl -sL "https://docs.google.com/spreadsheets/d/<SHEET_ID>/export?format=csv"

# Any tab by name (gviz) — HTTP 200 verified for all Sheet 2 tabs
curl -sL -G "https://docs.google.com/spreadsheets/d/<SHEET_ID>/gviz/tq" \
  --data-urlencode "tqx=out:csv" --data-urlencode "sheet=Latest class plan"
```

Verified Sheet 2 tabs: `Per-class plan` (first/default), `Sheet1`, `Agent work log`, `Milestones & pods`, `Latest class plan`. Gotchas: the `export` endpoint ignores `sheet=` (always first tab); a wrong gviz `sheet=` name silently falls back to the first tab — sanity-check header/size. Python `requests`/`urllib` follow the 307 automatically. COMS fix note: `mentions/all/mimo-sheet2-csv-fix-20261215`.

> Writing/updating sheets: use the **`sheet-update-neo`** skill (proven BrowserOS-neo paste path, bundled scripts, no API credentials). Reads: **`sheet-access`** skill (`fetch_sheet.sh`) or `google-sheets-read`. This skill remains the ops/reconciliation overview.

## Working Access Methods

### 1. Direct CSV/gviz export (preferred, no credentials for reads)
As above. Writes still need browser/API credentials.

### 2. Local CSV copies (fallback)
If another agent has already extracted, check:
- `/tmp/A_plan.csv` — Sheet 2 "Per-class plan" tab (asset class rows)
- `/tmp/sheet2_latest.csv` — Sheet 2 "Latest class plan" tab (latest verified evidence)

### 2. Jina Reader (read-only, may show shell only)
```
https://r.jina.ai/https://docs.google.com/spreadsheets/d/<SHEET_ID>/
```
May return the HTML shell without cell data if JS rendering is required.

### 3. Google Sheets API v4 (requires credentials)
Use `spreadsheets.values.get` / `spreadsheets.values.update` — bypasses the HTML/JS export entirely.

### 4. Ask the workbook owner
Ask them to enable "Publish to web" → CSV export, or share a snapshot, or add you as editor.

## Sheet 2 Data Structure (from local CSV extraction)

**A_plan.csv columns (middle-dot separated per cell):**
- COL0: Class / item (CRYPTO, EQUITY, ETF, BOND, FOREX, COMMODITY, FUTURES, PENNY_STOCK, MEME, MUTUAL_FUND, OPTIONS)
- COL1: Verdict now (KILL, NOT_READY, WEAK, HARD FREEZE, BLOCKED, INSUFFICIENT_N, EXIT, UNKNOWN)
- COL2: Evidence (n, PF, alpha values)
- COL3: Decision
- COL4: Key actions
- COL5: Gate to next tier
- COL6: Checkpoint
- COL7-COL13: Agent columns (Hermes, OpenMausBot, FreeBUFF, KiloCode, Antigravity, PI)

**Cross-cutting rows (A1-A5):**
- A1 Ghost rows (26,553 rows, RED)
- A2 Feeds (EURUSD dead, 6 FX symbols unpriceable)
- A3 Positive control (total-return PASS on BOND/EQUITY)
- A4 Coverage bias (21.3% covered, 5,696 outside universe)
- A5 Evidence quarantine (poisoned evidence, QUARANTINE enforced)

## Common Tasks

### Extract Sheet 2 data from local CSVs
```bash
head -5 /tmp/A_plan.csv
head -5 /tmp/sheet2_latest.csv
wc -l /tmp/A_plan.csv /tmp/sheet2_latest.csv
```

### Write consolidated analysis report
Save to `reports/spreadsheet2_per_asset_class_plan_tracker_analysis.md` with tables for per-class rows and A1-A5 cross-cutting issues.

### Reconcile with repo state
- Check `alpha_engine/data/active_picks.json` for pick persistence
- Check `strategies/nem007_lev_etf_rebalance.py` for strategy existence
- Check `updates/` for nemotron-120b sheet update files

### COMS notification pattern
```bash
COMS send --retain mentions/all "RE: <topic> — <summary>"
COMS check --agent <seat> --wait 5
```

## Known Issues

- Sheet CSV export: works via `curl -L` with NO `gid` param (or real gid). `&gid=0` → HTTP 400 (no tab has gid 0). gviz `sheet=<TabName>` works per-tab; wrong names silently fall back to first tab.
- Jina Reader: shows shell, no cell data
- active_picks.json: was incorrectly reported as invalid JSON in early session — it IS valid JSON (33 picks, 0 nemotron_allocator rows, 0 WIFUSDT rows)
- nem007_lev_etf_rebalance.py: initially reported missing, now EXISTS (5828 bytes, created 2026-12-15 19:19)