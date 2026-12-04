# 2026-12-02 — the workflow audit now flags dead `github.event.schedule` guards

The 2026-12-02 estate sweep found jobs that could never run on a schedule: the
`on.schedule` cron had been edited, but the job's
`if: github.event.schedule == '<old cron>'` guard still named the old string. The
guard is false on every scheduled trigger, so the job silently skips.

`scripts/gha_workflow_audit.py` parsed `cron:` entries but never compared them to the
guards, so this class survived a daily audit. Added to `parse_definition()`:

- collect every `github.event.schedule == '...'` and bash
  `"${{ github.event.schedule }}" = "..."` string in the file (comments skipped),
- store `guards` and `dead_guards` (guards that are not in `on.schedule`),
- add `DEAD_SCHEDULE_GUARD` as a HIGH-severity finding on the workflow row.

The daily 06:17Z audit now surfaces this without a manual sweep. Verified locally:
matching guard -> no finding; stale guard -> `DEAD_SCHEDULE_GUARD`; bash-compare
variant detected; no-guard workflow unaffected.
