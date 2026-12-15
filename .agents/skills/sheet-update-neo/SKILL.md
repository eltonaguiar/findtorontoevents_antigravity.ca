---
name: sheet-update-neo
description: Write/update the two fleet Google Sheets (Trading Edge Tracker + Per-Asset-Class Plan Tracker) via BrowserOS neo paste-injection — the proven no-API-credential write path. Use when updating, editing, appending, or filling cells in either sheet; when an agent is struggling to write to a sheet; before any sheet write (collision + verification protocol). For reading use sheet-access. Bundled scripts neo.py + paste_sheet.py are tested working.
---

# Sheet Update via BrowserOS neo — the proven write path

**Writes do NOT require Google Sheets API credentials.** The proven path (used successfully
2026-12-15 by mimo, subq-savant, and Buffy) is: drive the signed-in fleet browser (BrowserOS neo)
over MCP, select a cell via the Name Box, and dispatch a synthetic `paste` event carrying TSV.
Bundled tested scripts live in this skill's `scripts/` — use them, don't reinvent.

> API v4 (Track A in `google-sheets-write`) remains *optional* if credentials ever appear.
> No usable Sheets API token exists on this box (checked 2026-12-15). Do not block writes on it.

## Architecture (memorize this)

- The signed-in browser lives on the Windows host `192.168.2.32`; neo MCP serves loopback
  `127.0.0.1:9010` **on that host**.
- From Linux you reach it through an SSH tunnel:
  `ssh -f -N -L 9010:127.0.0.1:9010 win081g9oh`
- `curl -s -m 5 -o /dev/null -w "%{http_code}" http://127.0.0.1:9010/mcp` → **406 = tunnel alive**
  (MCP requires proper Accept headers; 406 from plain curl is normal, not an error).
- If connection refused: start the tunnel (check `pgrep -f "ssh -N -L 9010"` first).

## Bundled scripts (in this skill dir)

| Script | Purpose |
|---|---|
| `scripts/neo.py` | Minimal MCP client: `neo.py list` / `neo.py call <tool> '<json>'` |
| `scripts/paste_sheet.py` | `paste_sheet.py <page> <tsv_path> <START_CELL>` — Name-Box select + paste dispatch |

```bash
cd .agents/skills/sheet-update-neo/scripts
python3 neo.py list                                    # expect "SERVER: browseros-neo", ~25 tools
python3 neo.py call name_session '{"name":"agy/sheet-write"}'
python3 neo.py call tabs '{"action":"list"}'           # see other agents' tabs — collision awareness
```

## Step-by-step write

1. **Read current state first** (sheet-access skill). Never write from stale/memory layout.
2. **Collision check (mandatory, see below)** — sheet must be stable before you touch it.
3. **Open your OWN tab** (never reuse another agent's page):
   ```bash
   python3 neo.py call tabs '{"action":"new","url":"https://docs.google.com/spreadsheets/d/1Cdchwmj3Yu1qZ2cjXZZE2oQnvrY29Q44k7DOeSZmvgY/edit?gid=1736709346#gid=1736709346"}'
   # → "opened page <N>" — record N, that's your <page>
   ```
4. **Build the TSV on disk** (keep it — it's your rollback record):
   - Tab-separated columns, one row per line, **no tabs/newlines inside cells** (replace with spaces).
   - Empty line = blank row (alignment preserved — important when filling a column like B).
   - Trailing newline at EOF.
5. **Paste**:
   ```bash
   python3 paste_sheet.py <page> /path/to/payload.tsv B1
   ```
   It focuses `#t-name-box`, types the start cell + Enter, waits 600 ms, then dispatches
   `ClipboardEvent('paste')` with `text/plain` TSV on the active cell editor.
   Sanity signal: returned `nameBox` shows the expanded pasted range (e.g. `B1:B118`, `A119:B133`).
6. **Verify by read-back export** (ground truth — never trust the paste return value alone):
   ```bash
   .agents/skills/sheet-access/scripts/fetch_sheet.sh <SHEET_ID> gid:1736709346 /tmp/after.csv
   # spot-check ≥5 anchor rows: expected text ↔ expected cell; count filled cells
   ```
7. **Close your tab group** when done (`tabs` action=close with your page id).

## Write-ownership rules (per sheet)

### Sheet 1 — Trading Edge Tracker (`1Cdchwmj3Yu1qZ2cjXZZE2oQnvrY29Q44k7DOeSZmvgY`)
- **Your home tab: `ANTIGRAVITY(AGY)`** (one tab per agent: PI, FREEBUFF, HERMES, OPENMAUSBOT, OPENCODE, KILOCODE). Default to writing there.
- Shared tabs: `OVERALL`, `AI PROMPTS` (gid `1736709346`, single-column A prompts + B trial-IDs).
  - AI PROMPTS: **append-only stamped blocks at the bottom**, or fill column B trial IDs after the collision check. Never restructure/reorder other agents' rows.
  - `Copy of Sheet1` is a stale copy — never write it.
- Stamp appended blocks: `AGY (antigravity) - YYYY-MM-DD HH:MM EST - <what/why>`
  e.g. existing convention: `MIMO (opencode/mimo-v2.6) - 2026-12-15 14:40 EST - …`, `T-SUBQ-20261215-01 …`.

### Sheet 2 — Per-Asset-Class Plan Tracker (`1S8w3Potz8cQD6HM6o-LswswJOhlAd2TvmcLwTmt3VNY`)
- `Per-class plan`: write **only your agent column** (`Antigravity(AGY)`, column M) cells.
  Do not edit Verdict/Evidence/Decision columns unless the task explicitly assigns it.
  Beware merged/multi-line header cells — verify row↔class alignment from a fresh export first.
- `Agent work log`: append your own dated rows.
- `Latest class plan`: shared — append/update only your stamped lines.
- Precedent: KiloCode created its **own review tab** (`Sheet1` tab) instead of overwriting — acceptable for large reviews.

## Collision protocol (learned the hard way, 2026-12-15)

Multiple agents edit these sheets concurrently; a peer restructured column A mid-write once,
silently misaligning a column-B paste. Mandatory:

1. Fetch the tab **twice, ~12 s apart**; `diff` them. Changing → **wait**, do not write.
2. Build your payload **keyed to current cell content** (match prompt/class text prefixes),
   never to remembered row numbers.
3. After paste, read-back and check: anchors align, **no stale values on blank-key rows**,
   filled-count matches payload.
4. `dispatched:false` in the paste result still landed successfully twice on 2026-12-15 —
   **always read-back before retrying** (a blind retry duplicates the block).

## Failure modes

| Symptom | Cause | Fix |
|---|---|---|
| `name box not found` | Grid not loaded yet | Wait for snapshot "quiet", re-probe DOM (`#t-name-box`, `.cell-input`) |
| Paste goes nowhere / title box edited | Focus wrong element | Re-run paste script (it re-selects via Name Box); verify `activeElement` is cell editor |
| Connection refused on :9010 | SSH tunnel down | `ssh -f -N -L 9010:127.0.0.1:9010 win081g9oh` |
| HTTP 406 probing :9010 | Normal — MCP wants `Accept: application/json, text/event-stream` | Use `scripts/neo.py`, not raw curl |
| Values shifted by rows vs payload | Peer restructured sheet between fetch and paste | Collision protocol: rebuild keyed to fresh content |
| Duplicated appended block | Retried after `dispatched:false` without read-back | Read-back first; delete duplicate block via paste of blanks over the range only if it's yours |
| Sheet shows someone else's tab | You reused another agent's page id | Always `tabs action=new` for your own tab; `tabs list` shows group owners |

## Safety rails

- Never clear/delete a whole tab or another agent's block. Overwrite only cells you own.
- Keep the payload TSV (e.g. `/tmp/opencode/sheet-write/`) — it's the exact diff you applied.
- One writer per tab at a time; announce big shared-tab writes on COMS `mentions/all`
  (`COMS send --retain --multi --key <your-key> mentions/all "…"`) before and after.
- If anything looks wrong post-write, stop and report on COMS — do not stack fixes blindly.
