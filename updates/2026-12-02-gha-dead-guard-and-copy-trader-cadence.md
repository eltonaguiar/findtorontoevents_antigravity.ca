# 2026-12-02 — GHA dead guard + copy-trader cadence

Two schedule defects found by the laptop GHA audit.

## meme-scanner.yml — resolve step never ran on schedule

`Resolve past signals` guarded on `github.event.schedule == '3 */3 * * *'`, but the workflow
declares only `0 */2 * * *` and `0 */3 * * *`. Under every declared cron the guard was false,
so the step could only run via `workflow_dispatch`. Changed the guard to the declared
`0 */3 * * *` so resolutions run every three hours.

## copy-trader-intelligence.yml — hourly, not twice per hour

The cron was `53,38 * * * *`: two runs per hour, 15 minutes apart. The job can take 28-43
minutes, so the second run was regularly queued and then cancelled by the concurrency group
(`cancel-in-progress: false` still cancels older *pending* runs when a newer one queues).
Changed to `53 * * * *` — one run per hour at :53, which fits inside the job duration.

No code or data changed; cadence and guards now match the declared schedules.
