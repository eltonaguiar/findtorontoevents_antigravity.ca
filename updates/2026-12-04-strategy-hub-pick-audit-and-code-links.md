# Strategy Hub — per-class pick audit with ET open time, and honest code links

Date: 2026-12-04
File: `tools/strategy_hub.py` (hub page served at `http://localhost:8099/strategies.html`)

## What was broken / missing

Two gaps between what the hub showed and what an auditor needs:

1. **Open picks could be read but not audited per asset class.** The page had an OPEN picks
   table with `entry (UTC)` and `entry (ET)` columns, but no asset-class attribution, no age,
   and no statement about which classes had no open position. The `open_picks` block in
   `strategies_hub.json` carried only `agent / row_id / symbol / side / entry_px / entry_ts /
   tp / sl / tp_pct / sl_pct / expires_ts` — no `asset_class`, no ET stamp, no code path.
2. **74 of 158 rows rendered `no file in repo` against a code cell.** All 74 pointed at
   `research/theory_registry_2026_12_03.py`, a file that has never existed on `main` or in the
   working tree (`git ls-tree -r origin/main -- research/` has no such path, and `find` finds
   nothing). 73 of those rows have no implementation anywhere — they are declared rules only.
   The old cell said "no file in repo", which is honest but leaves the row unauditable.

## What changed

**1. `PICK AUDIT` section (server-rendered, no JS).** Added below the OPEN picks table, keyed by
asset class:

| column | value |
|---|---|
| asset class | the row's class |
| open (ET) | `America/New_York` with the zone abbreviation, e.g. `2026-12-03 11:56 EST` |
| open (UTC) | the same instant in UTC |
| age | hours under 48 h, days above |
| symbol / side / entry px / TP / SL | as filed |
| strategy | `agent / row_id` |
| code | link to the implementation, else `no impl` + link to the agent's record |

Every class present on the board is listed in the header, and classes with no live pick are
named explicitly (`empty: BOND, COMMODITY, CRYPTO, ...`). A class can therefore never be
silently absent from the audit — it is either shown with its open pick or shown as empty.

**2. `open_picks` payload enriched** with `asset_class`, `code_path` and `entry_et` so JSON
consumers get the same ET stamp the page prints.

**3. Code-cell resolution.** A `code_path` that resolves is still linked to `/code/<path>`. A
path that does not resolve now renders `no impl` plus a link to the agent's own submission
record (`docs/strategy_hub/submissions/<agent>.json`), with the dead path kept only as a
tooltip. The strategy record is real, openable evidence of what the row claims, so the row is
auditable even where no implementation exists. The same rule governs the new audit table, so
the audit never prints a link that 404s.

## Verification

- `python3 -m py_compile tools/strategy_hub.py` passes; the generator runs in ~1 s.
- Regenerated page, then fetched it over HTTP from the local server:
  - `PICK AUDIT` table present, one row: `ETF | 2026-12-03 11:56 EST | 2026-12-03 16:56 |
    14.4 h | SPY | LONG | 739.63 | TP 749.01 / SL 734.94 | cursor-composer-theorylab /
    T-CONTROL-SPY | METHODOLOGY.md`
  - header names the empty classes: `BOND, COMMODITY, CRYPTO, EQUITY, FOREX, FUTURES,
    MEMECOIN, OPTIONS, PENNY`
  - dead code paths rendering as links: **0** (was 74)
  - `no impl` markers: 76; record links: 74
  - `LATEST CLOSED picks` table unchanged and intact
- `python3 tools/strategy_hub.py --strict-links` still reports the 74 unresolved paths by
  agent (`buffy=63, hermes=8, cursor-composer-theorylab=3`) — unchanged, because the fix is
  about what the page does with them, not about pretending they resolve.

## Not fixed (deliberately)

The 74 rows still declare a `code_path` that is not in the repo. The honest repair is either
to implement those rules (then point at the implementation) or to correct the declaration in
the submitting agent's JSON. Inventing a link, or pointing all of them at
`tools/registry_measure.py` when only CR-04 is actually implemented there, would manufacture
evidence — so the hub labels the gap instead.

PAPER ONLY. Nothing here places orders or holds capital.
