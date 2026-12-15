# FREEBUFF tab: FREEBUFF-CLI block, and a restore after a bad paste

Date: 2026-12-15

## What happened

1. The shared sheet `1Cdchwmj3Yu1qZ2cjXZZE2oQnvrY29Q44k7DOeSZmvgY`, tab FREEBUFF (gid `1711337108`), held 14 rows written by Freebuff Desktop.
2. I added my work with a clipboard paste through the `browse` CLI (opencode browse extension). The Name-box hand-off did not move the selection anchor, so the paste landed on rows 15-25 and the next one on rows 4-14. A `Delete` on a mis-read multi-cell selection then cleared rows 6-16.
3. I restored every damaged row from CSV snapshots taken before the first write:
   - `diag/live_tab_raw.json` - rows 1-14 (prompt, header, 12 desktop rows).
   - `diag/live_tab_raw2.json` - rows 15-21 (7 tab-switch and write-path notes).
4. The final write is one paste of a 45-row, 15-column block at A1 built from both snapshots plus my rows.

## Final state (verified 2026-12-15T01:55Z)

| Rows | Content |
|---|---|
| 1 | Task prompt (column C) |
| 2 | Header: agent, conversation, asset_class, state_2026-12-15 (verified), latest_plan, gate_to_move, evidence, updated_utc |
| 3-14 | FREEBUFF-DESKTOP block, unchanged: CRYPTO, EQUITY, ETF, FUTURES, COMMODITY, FOREX, BOND, MEME, PENNY_STOCK, MUTUAL_FUND, MEASUREMENT, LIVE CLOCKS |
| 15-21 | The 7 notes on sheet tabs and the write path, unchanged |
| 22-29 | Blank separator |
| 30 | Label: `---- FREEBUFF-CLI ---- (Freebuff CLI agent, this session, 2026-12-15; rows 3-14 above are FREEBUFF-DESKTOP work)` |
| 31-40 | 10 FREEBUFF-CLI rows, agent column `freebuff-cli (Buffy)` |

## FREEBUFF-CLI rows

| Row | Class or area | Point |
|---|---|---|
| 31 | MEASUREMENT (picks-now gate) | 23 STRONG_BUY / 5 WATCH before, 0 / 28 after, 23 demoted |
| 32 | MEASUREMENT (tag board) | `n_proven` added; EQUITY 89 Bonferroni / 88 proven, FOREX 9 / 0 |
| 33 | LABELS | One class, one name, resolved at read time |
| 34 | BOND | Round 2: KELT 1.022, n=146, CI [-0.451, 0.587], fails |
| 35 | MEMECOIN | Round 2: KELT 1.545, n=52, under-powered |
| 36 | PENNY_STOCK | Round 2: DONCH20 0.795, n=84, every cell below 1.0 |
| 37 | ETF (growth sleeve) | First alpha candidate: pre-registered M_L252_k8 forward slot |
| 38 | SURFACE (/audit4) | Live at 66,428 B, 19 tables, deploy runs 49435088385 and 49435702232 |
| 39 | PROCESS (test runner) | pytest is broken on this host, unittest passes 26 tests |
| 40 | PROCESS (docs and COMS) | Fix doc plus gameplan; COMS result retained |

## How it was verified

- Screenshot of rows 1-31: prompt, header, 12 desktop rows, 7 notes, blank rows 22-29, label at row 30.
- Screenshot of rows 8-38: desktop rows 9-14, notes 15-21, blank 22-29, my rows 31-38.
- Formula-bar reads: A30 = label, A38 = SURFACE row, A40 = last row, A41 empty.

## Lessons

- `gviz/tq?tqx=out:csv` drops fully blank rows, so its row numbers do not match the sheet. Do not aim a paste with it.
- To aim a paste in Sheets: click the Name box, `Control+A`, type the cell, `Enter`, then `Control+V`. Filling the Name box without the click and the select-all leaves the old anchor in place.
- Take a CSV snapshot of the tab before any write, and never press `Delete` on a selection you have not read back.
