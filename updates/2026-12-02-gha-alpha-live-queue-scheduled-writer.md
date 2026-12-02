# 2026-12-02 — alpha-engine-live is a scheduled writer, queue it

Run history for `alpha-engine-live.yml` (schedule `25 */2 * * *`, every 2h):

- 2026-12-02 14:35 cancelled at 119.8 min, at step "Full MySQL sync (all sources)"
- 2026-12-02 12:42 cancelled at 113.3 min
- 2026-12-02 00:58 cancelled at 100.3 min

Successful runs are 37-95 min, so most fit in the 2h slot, but the occasional run exceeds it.
With `cancel-in-progress: true` the next tick kills the long run mid-write, leaving the MySQL
sync neither finished nor queued. Changed to `cancel-in-progress: false` so a long run finishes
and the next one queues. This matches the fix already applied to anti-overfit-gate and
gha-workflow-audit.
