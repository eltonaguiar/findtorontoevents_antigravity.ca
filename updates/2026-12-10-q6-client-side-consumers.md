# Q6 reported 163 orphan artifacts; 78 of them had a reader

## The defect

Q6 (`orphan-artifact`) only knew about **workflow-to-workflow** references: it built `produced` and `consumed` from the
parsed YAML and flagged anything not consumed by another workflow.

Anything the **page** loads in the browser is invisible to that. Measured 2026-12-10: `audit3_ledger.json` and
`denominator.json` were flagged as orphans while `/audit3` loads both at runtime through `audit_dashboard/audit3.html`.

## Fix

`_client_side_consumers(root, names)` runs one `git grep -l -E` over `*.html`, `*.js`, `*.php`, `*.ts` for the produced
basenames and returns the ones a page or script references. Q6 treats those as consumed. If git is unavailable the rule
behaves exactly as before, so it cannot silently pass.

Two details that cost a debugging cycle each:

- **bare `git` is not safe on this host.** It resolves to the WindowsApps alias, which dies with
  `PermissionError [WinError 5]` when `cwd=` is set; the exception was swallowed and the rule became a no-op that still
  looked like it ran. The helper now prefers `$GIT_BIN`, then `/usr/bin/git`, then `C:\Program Files\Git\cmd\git.exe`.
- **a path never begins with `-`.** `> "updates/${DATE}-strategy-scorecard.md"` split inside `${...}` and produced the
  token `-strategy-scorecard.md`, which Q6 then reported as an orphan artifact. Dash-leading tokens are now skipped.

## Effect

| | before | after |
|---|---|---|
| Q6 findings | 163 | **85** |
| aggregate score | 98.3 | **98.9** |
| blocking | 0 | 0 |

**78 false positives removed** - 77 artifacts a page actually loads, 1 dash token. The published "163 orphan artifacts"
figure was 47% too high.

## Pins

- an artifact a page loads is not an orphan (and the unread sibling still is)
- with no page consumer, both are orphans
- a dash-leading flag is not an artifact

Q6 still fires on its own bad fixture: `PASS (fires on bad, silent on good)`.

## What still reads as orphaned, and is

`REAL_CHALLENGE_RESULTS.json` and `REAL_CHALLENGE_FINAL.md` (written by `2hour_challenge` and `real_2hour_challenge`,
weekdays 12:05, no loader anywhere), `SIDECAR_STATUS.md`, `SOCIAL_TRADER_REPORT.md`, and the framework's own
`GHACTIONS_LIVE/gha_quality.json`.
