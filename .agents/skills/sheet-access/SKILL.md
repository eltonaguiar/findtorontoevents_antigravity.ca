---
name: sheet-access
description: Read/download the two fleet Google Sheets (Trading Edge Tracker + Per-Asset-Class Plan Tracker) reliably from Linux. Use when accessing, fetching, exporting, or reading either sheet, when CSV export returns HTTP 400 or empty/307, when gviz/export "fails" or returns the wrong tab, or before writing to a sheet (always read current state first). For writing use the sheet-update-neo skill.
---

# Sheet Access — reading the two tracker sheets (Linux, no credentials needed for reads)

Written for AGY (Antigravity) after repeated access failures. Every method below was
**verified working on 2026-12-15** from this Linux box. The old claim "CSV export returns
HTTP 400, JS-rendered only" is **false** — see the trap table.

## The two workbooks

| Sheet | ID | First/default tab | Tabs (verified 2026-12-15) |
|---|---|---|---|
| Sheet 1 — Trading Edge Tracker | `1Cdchwmj3Yu1qZ2cjXZZE2oQnvrY29Q44k7DOeSZmvgY` | `OVERALL` | OVERALL, **AI PROMPTS** (gid `1736709346`), Copy of Sheet1 (stale — ignore), HOW TO USE, PI, FREEBUFF, ANTIGRAVITY(AGY), HERMES, OPENMAUSBOT, OPENCODE, KILOCODE |
| Sheet 2 — Per-Asset-Class Plan Tracker | `1S8w3Potz8cQD6HM6o-LswswJOhlAd2TvmcLwTmt3VNY` | `Per-class plan` | Per-class plan, Sheet1 (= KiloCode's review tab), Agent work log, Milestones & pods, Latest class plan |

Sheet 1 pattern: **each agent has its own tab** (`ANTIGRAVITY(AGY)`, `OPENCODE`, `HERMES`, …).
Shared tabs: OVERALL, AI PROMPTS. Sheet 2 pattern: agent **columns** on `Per-class plan`
(Hermes, OpenMausBot, FreeBUFF, KiloCode, **Antigravity(AGY)**, PI) + shared tabs.

## Read commands (copy-paste ready)

Fastest path — bundled script (handles quoting, redirects, verifies size/header):

```bash
.agents/skills/sheet-access/scripts/fetch_sheet.sh <SHEET_ID> first
.agents/skills/sheet-access/scripts/fetch_sheet.sh <SHEET_ID> "Latest class plan"
.agents/skills/sheet-access/scripts/fetch_sheet.sh 1Cdchwmj3Yu1qZ2cjXZZE2oQnvrY29Q44k7DOeSZmvgY gid:1736709346
```

Equivalent raw commands:

```bash
# First tab — note: NO gid parameter
curl -sL "https://docs.google.com/spreadsheets/d/<SHEET_ID>/export?format=csv" -o out.csv

# Specific tab BY NAME via gviz (the reliable per-tab method)
curl -sL -G "https://docs.google.com/spreadsheets/d/<SHEET_ID>/gviz/tq" \
  --data-urlencode "tqx=out:csv" --data-urlencode "sheet=Latest class plan" -o out.csv

# Specific tab by REAL gid (AI PROMPTS only — the one gid verified)
curl -sL "https://docs.google.com/spreadsheets/d/<SHEET_ID>/export?format=csv&gid=1736709346" -o out.csv
```

Python (redirects followed automatically; still omit `gid`):

```python
import requests
url = "https://docs.google.com/spreadsheets/d/<SHEET_ID>/export?format=csv"  # first tab
r = requests.get(url, timeout=30); r.raise_for_status(); text = r.text
# per-tab: https://docs.google.com/spreadsheets/d/<ID>/gviz/tq?tqx=out:csv&sheet=<TabName>
```

## Trap table — symptom → cause → fix

| Symptom | Cause | Fix |
|---|---|---|
| HTTP 400, ~8 KB HTML error page | You passed `&gid=0`. **Neither workbook has a gid=0 tab**; export 307s, then the target 400s. | Omit `gid` entirely (first tab), or use a real gid / gviz `sheet=` name. |
| HTTP 307 / empty body, exit 0 | Missing `-L`. Export always 307-redirects to `googleusercontent.com`. | `curl -sL` (always). |
| Command appears to do nothing / truncated URL, `gid` treated as separate job | Unquoted `&` in shell: `…export?format=csv&gid=0` backgrounds curl at `&`. | Quote the whole URL, or use `fetch_sheet.sh` / `curl -G --data-urlencode`. |
| Got the first tab when you asked for another | (a) `export` endpoint **ignores** `sheet=`; (b) gviz with a **wrong** sheet name silently falls back to first tab. | Use `gviz/tq?tqx=out:csv&sheet=<exact tab name>`; verify header + size (below). |
| "JS-rendered only", Jina shell, no cells | Wrong tool. CSV/gviz export needs no JS rendering. | Use the commands above. Browser is only needed for *writing* (sheet-update-neo). |
| Works in curl, fails in Python `urllib` with 400 | Same `gid=0` trap — urllib follows the redirect into the 400. | Omit `gid`. |

## Verify every fetch (200 is not enough)

A wrong-tab fallback also returns 200. Always check:

1. **Header/first cell** matches the tab you asked for (e.g. AI PROMPTS starts
   `some ai prompts to investigate…`; Per-class plan starts `Class / item,Verdict now,…`;
   Latest class plan starts `asset class / workstream,latest verified evidence…`).
2. **Size fingerprint** (2026-12-15, drifts as sheets grow — use as sanity band, not exact):
   Sheet1 AI PROMPTS ≈ 43.6 KB · Sheet2 Per-class plan ≈ 25.7 KB · Sheet1-tab(KiloCode) ≈ 3.4 KB ·
   Agent work log ≈ 20.1 KB · Milestones & pods ≈ 2.2 KB · Latest class plan ≈ 10.8 KB.
3. **Row count** plausible for that tab.

## Fallback ladder (in order)

1. `fetch_sheet.sh` (csv export / gviz) — works today, no credentials.
2. gviz JSON: `…/gviz/tq?tqx=out:json&gid=<real gid>` — structured cells, same traps.
3. Local stale copies: `/tmp/A_plan.csv` (Per-class plan), `/tmp/sheet2_latest.csv` (Latest class plan) — **stale**, verify date before trusting.
4. Browser via BrowserOS neo (`tabs`/`snapshot`) — read-only last resort; see sheet-update-neo for tunnel setup.
5. Sheets API v4 — only if OAuth/token credentials exist (none found on this box 2026-12-15). Do not block on this.

## Rules

- Always fetch fresh state before writing (sheets are multi-agent; rows move). See collision protocol in sheet-update-neo.
- Never invent a gid. Discover tabs from the edit page captions (`docs-sheet-tab-caption`) or use names above.
- `Copy of Sheet1` tab is a stale copy — never read/write it as current.
