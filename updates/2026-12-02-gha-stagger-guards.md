# 2026-12-02 — stagger four scheduled workflows and keep their guards in sync

Minute-0 crons cluster. Moved four workflows off minute-0 and updated every
`if: github.event.schedule == '<cron>'` guard that referenced the old string.
A guard pointing at a cron that is no longer in `on.schedule` is false on every
scheduled trigger, so the job silently skips.

| file | cron change | guards |
|---|---|---|
| analyst-tracker.yml | `0 * * * *` -> `28 * * * *` | `28 * * * *`; removed dead `*/15 * * * *` |
| master-automation-scheduler.yml | `0 * * * *` -> `11 * * * *`; `0 */4 * * *` -> `11 */4 * * *` | both updated |
| meme-scanner-v2.yml | `*/10` -> `6-59/10`; `0 */3` -> `26 */3`; `0 *` -> `26 *` | all five updated |
| kimi-feb172026-live.yml | `0 */2` -> `32 */2`; `0 */4` -> `32 */4` | `32 */4` updated; `32 */2` falls through as before |

This is the sound part of PR #1338, rebased onto current main; it does not include
the tool-suite/generated-data dump from that branch.
