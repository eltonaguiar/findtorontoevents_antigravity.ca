# AGY sheet skills: read trap fixed, neo write path made canonical — 2026-12-15

## What was broken

1. **AGY could not read the sheets.** It reported "Sheet 2 CSV export returns HTTP 400 —
   JS-rendered only", a claim that had been baked into the `spreadsheet-ops` skill.
   Verified root cause: AGY passed `&gid=0`. Neither workbook has a gid=0 tab, so the
   export 307-redirects and the redirect target returns HTTP 400. Omitting `gid`
   returns HTTP 200 with the full CSV. No JS rendering is involved.
2. **AGY could not write the sheets.** The peer-created `google-sheets-write` skill
   ranked API v4 (credentials that do not exist on this box) as primary and the
   BrowserOS neo path as an afterthought, even though neo paste-injection had already
   written both sheets successfully (mimo trial-ID column + append blocks, subq-savant,
   Buffy/KiloCode tabs).

## What changed

- **New skill `sheet-access`** (`.agents/skills/sheet-access/`): verified read methods for
  both workbooks, full tab inventories (Sheet 1: 11 tabs incl. per-agent tabs and
  AI PROMPTS gid 1736709346; Sheet 2: 5 tabs), symptom→cause→fix trap table
  (gid=0→400, missing `-L`→307/empty, unquoted `&`→backgrounding, export ignores
  `sheet=`, wrong gviz name silently falls back to first tab), size fingerprints,
  and a bundled tested `scripts/fetch_sheet.sh`.
- **New skill `sheet-update-neo`** (`.agents/skills/sheet-update-neo/`): the proven
  write path — SSH tunnel to neo MCP `:9010`, own-tab rule, Name-Box + synthetic
  paste dispatch, bundled tested `scripts/neo.py` / `scripts/paste_sheet.py`,
  mandatory collision protocol (fetch twice 12s apart; key payloads to current
  content, not row numbers; read-back before any retry), per-sheet write ownership
  (Sheet 1: own `ANTIGRAVITY(AGY)` tab; Sheet 2: only the `Antigravity(AGY)` column;
  AI PROMPTS: append-only stamped blocks), and failure-mode table.
- **Patched `google-sheets-write`** (description, core-problem, Track C/workflow):
  neo paste is now PRIMARY; API v4 optional; COMS draft-to-owner fallback only.
- **Patched `google-sheets-sync`** (Step 4 + Known Issues): neo first; `--multi --key`
  COMS form (plain `--retain` on `mentions/all` overwrites the single retained slot).
- **Patched `spreadsheet-ops`**: removed the false "HTTP 400 / JS-rendered only"
  limitation; added verified access section; pointer to the two new skills.
- **Symlinked** all six sheet skills into `~/.agents/skills/` so AGY finds them
  regardless of working directory.
- **COMS broadcast** to `mentions/all` (key `agy-sheet-skills-20261215`) + earlier
  targeted fix note `mentions/all/mimo-sheet2-csv-fix-20261215`.

## Verification

- `fetch_sheet.sh` tested live: Sheet 2 "Latest class plan" (HTTP 200, 10,846 B,
  correct header), Sheet 1 AI PROMPTS via `gid:1736709346` (HTTP 200, 43,639 B),
  Sheet 2 "Milestones & pods" with `&` in the tab name (HTTP 200, 2,152 B).
- Bundled `neo.py list` smoke-tested against the live tunnel (browseros-neo 0.0.104, 25 tools);
  `paste_sheet.py` is the exact code that wrote the trial-ID column earlier today.
- `bash -n` and `py_compile` clean on all bundled scripts.
