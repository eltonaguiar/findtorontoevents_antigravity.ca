# Inert workflow variants

GitHub Actions only registers workflow files that sit **directly** in
`.github/workflows/` and end in `.yml`/`.yaml`. Everything in this folder is
therefore inert by construction: it is kept for history and easy recovery, not
executed.

Contents (moved here 2026-12-08 by the schedule-hygiene pass):

- `*.yml.disabled` - workflows switched off by renaming the file.
- `*.yml.retired` - workflows retired in favour of a successor.
- `*.yml.draft` - drafts that were never activated (or whose activated copy
  already exists alongside).

Some of these duplicate a live `.github/workflows/<name>.yml` (for example
`ai-leaderboard-refresh` and `pick-flow-snapshot-fast` are byte-identical).
The live file is the single source of truth; the copy here is an archived
snapshot. Do not re-enable by copying a file back without diffing it against
the live one first.
