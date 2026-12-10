# Literal secret ratchet: freeze 83, fail on 84

## What was measured

`<REDACTED-ROTATED>` appears **158 times across 58 files**. In workflow files specifically:

| kind | occurrences | files |
|---|---|---|
| `env: SM_ADMIN_KEY` | 22 | `worldclass-intelligence.yml` (8), `worldclass-pipeline.yml` (14) |
| `env: PENNY_ADMIN_KEY` / `ADMIN_KEY` | 3 | `penny-stock-picks.yml`, `sports-data-snapshots.yml` |
| `?key=<literal>` in URLs | 58 | 18 workflow files, worst `sports-betting-refresh.yml` (17), `live-monitor-refresh.yml` (8), `smart-money-tracker.yml` (6) |

**Total 83 occurrences across 20 workflow files.** The corpus's published line ("4 literal endpoint keys across 58 call sites
in 16 workflows") does not describe this: it is **one key**, and the workflow-file count is 83, not 58.

## Why it prints in logs

GitHub masks env values that come from `${{ secrets.* }}`. A literal is printed verbatim in the step's `##[group]` env dump.
So `SM_ADMIN_KEY: <REDACTED-ROTATED>` appears in the public Actions log of run `48292246878` because the file contains the value
rather than a secret reference.

## Why this does not rotate it

`updates/2026-04-29-admin-key-secret-rotation-plan.md` already documents this as CRITICAL, with the blast radius
(archive picks, overwrite TP/SL outcomes, force expensive scans, mutate sports schema), and states: *"Status: TRACKING DOC
ONLY … Owner: awaiting user approval for Stage 2 rotation."* Seven months later it is unrotated.

Rotation needs the PHP admin key on the server and a decision about downtime; that is the owner's call. What does not need
approval is **stopping the count from growing**.

## What this adds

- `fixes/literal_secrets_baseline.json` - 21 entries, names and counts only (**no values**).
- `tools/check_literal_secrets.py` - scans `env:` literals with secret-ish names **and** `?key=`/`?token=`/`?password=`
  literals in URLs; fails on new entries and on grown counts; reports entries that disappeared so the baseline can be
  tightened.
- `.github/workflows/literal-secret-ratchet.yml` - self-test then check, on pushes touching workflows, the tool or the
  baseline.

## Verification

`--self-test` builds five fixtures and requires: a baselined literal passes, a **new** literal fails, a **grown count**
fails, a literal in a **URL** fails, and a **removed** entry is reported for tightening. Without the removal case, a
permanently-full baseline would silently accept a regressed file.

Live run against the tree at 2026-12-10T03:10Z: `literal credentials in workflows: 83 (baseline 83)` / `no new literal
credentials`.

## The ratchet's limit

It cannot see keys that are not in a workflow file - `scripts/config.py` still defaults `ADMIN_KEY` to the literal, and
`RWEA2JVI0NKYVXEF` (Alpha Vantage) appears once there. Those are code defaults, tracked in the rotation plan, and out of
scope for a workflow-file gate.
