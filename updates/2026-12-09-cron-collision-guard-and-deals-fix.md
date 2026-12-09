# Cron-collision guard + `deals-refresh` fix (2026-12-09)

Follow-up to PR #1781. That PR fixed two workflows whose crons collided; this one
adds the test that stops the class from coming back, and fixes a third instance the
test found.

## The bug class

A workflow may declare several `schedule:` entries. When two of them match the same
minute, GitHub starts **two runs** for one logical fire. Three instances existed:

| workflow | crons | effect |
|---|---|---|
| `meme-scanner.yml` | `4 */2` + `4 */3` | 00/06/12/18 started two runs, each scanning (fixed in #1781) |
| `enhanced-ml-crypto.yml` | `38 2` + `38 */2` | both resolved to `train-quick` via `date -u +%H`; two 90-min trainings nightly (fixed in #1781) |
| `deals-refresh.yml` | `41 14 * * 1` + `41 14 1 * *` | collide whenever the 1st is a Monday — **and it cancels**, see below |

## `deals-refresh.yml` — the collision cancelled a run

```yaml
concurrency:
  group: ${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: true
```

Both crons drive the same single job `verify-deals`, and they share a concurrency
group with `cancel-in-progress: true`. So on a Monday-the-1st the second run did not
merely duplicate work — it **cancelled the first**. A monthly full check could be
killed by the weekly one it collided with.

```diff
-    - cron: '41 14 1 * *'
+    - cron: '51 14 1 * *'
```

Measured with the new test's evaluator over a 120-day window: the old pair shared 2
instants, the new pair shares 0.

## `tests/test_cron_collision.py`

Expands each cron into the set of instants it fires (minute resolution, with
day-of-month / day-of-week OR semantics per cron rules) and asserts that no two crons
in one workflow share an instant.

Deliberate exemptions are listed in `GATED` and must **prove** they gate on the cron
value (`github.event.schedule == '...'` or `_schedule-fields.yml`). A second test
fails if an allowlisted workflow does not actually gate, so the list cannot become a
place to hide a collision. A third test fails if the scanner sees fewer than
`MIN_MULTI_CRON` multi-cron workflows, so a broken regex fails instead of reporting
"no collisions" — the same blindness guard the existing
`test_schedule_guard_invariant.py` uses.

### Proof it catches the real bug

Running the evaluator on the pre-fix pairs:

```
old meme-scanner pair overlap: 480 instants -> 2026-12-09 00:04, 06:04, 12:04 ...
fixed pair overlap: 0
old deals-refresh overlap: 2
fixed deals-refresh overlap: 0
```

### What it deliberately does not flag

`kimi-feb172026-live.yml` declares `32 */2`, `32 */4` and `32 0`. The last two are
strict subsets of the first, so 00:32 starts **three** runs. It is exempt because
each cron is routed through `_schedule-fields.yml` into a different mode, so the runs
do different work — but the overlap is real and worth a separate look: three
simultaneous runs of a trading workflow that writes `contents: write`. Recorded here
rather than silently allowlisted.

## Verification

| check | result |
|---|---|
| `pytest tests/test_cron_collision.py` | 19 passed, 401 skipped |
| related suites (`schedule_guard_invariant`, `workflow_lint_gate`, `concurrency_queue_policy`, `asterdex_schedule_guards`) | 75 passed, 401 skipped |
| `actionlint .github/workflows/deals-refresh.yml` | exit 0 |
| evaluator on pre-fix pairs | 480 and 2 overlapping instants; 0 after |
