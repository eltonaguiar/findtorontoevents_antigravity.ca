# money-maker-ready-v3 adaptation (docs only)

## What was added
- `docs/DO_NOT_RELITIGATE.md` - binding refutation ledger seeded with five real entries
  (Donchian 20/10 OOS fail, H-119 raw, H-229 carry, TP-cap artifact, backfill rows).
- `docs/PHASE0_ROOT_CAUSE_QUESTIONNAIRE.md` - ten questions answered from repo artifacts
  where known, `UNKNOWN` where not, each mapped to a failure mode (H1-H10).
- `docs/MONEY_READY_V3_SCHEMA_ADAPTATION.md` - maps the v3 skill's generic concepts onto
  this repo's actual tables/columns/files, and lists the eight diagnostic tools that do
  not exist yet.

## What was broken / missing
The v3 skill text references generic tables, tools and a ledger that do not exist in this
repo. Verified against origin/main (2026-12-19): all eight diagnostic tools and
`docs/DO_NOT_RELITIGATE.md` are absent; only the master-loop doc and `tools/db_env.py`
exist.

## How it was verified
- `git cat-file -e origin/main:<path>` for each referenced path (8 MISS, 2 OK for the
  master-loop doc and db_env, then db_backup_to_backups also OK).
- The questionnaire's numeric answers come from this session's direct-SQL census of
  `at_pick_outcomes` (28,724 clean rows) and the committed `closed_picks.json` basis
  census (487 rows).
- Docs only - no executable code, so no tests are affected.
