# Two duplicate-cron fixes + audit-dashboard cadence (2026-12-09)

Branch: `fix/duplicate-cron-fire-20261209`, cut from `origin/main` @ `5cd8ed72c1027`.

Three workflow files changed. Nothing else. All edits are cron cadence and the
thresholds that are definitionally coupled to a cadence — no pipeline logic.

---

## 1. `meme-scanner.yml` — minute-4 collision with `*/3`

### What was broken

```yaml
    - cron: '4 */2 * * *'     # hours 0,2,4,...22
    - cron: '4 */3 * * *'     # hours 0,3,6,...21
```

Both crons use minute 4, and hours divisible by 6 satisfy **both**. At 00:04,
06:04, 12:04 and 18:04 GitHub started **two runs**, and each ran the `Scan meme
coins` step — the two crons drive the same single job `meme-scan`. Because the
workflow sets `cancel-in-progress: false`, the duplicate did not run in parallel;
it queued behind the first, delaying the scan.

Measured from the run log — 7 minutes containing two runs inside the last 40:

```
2026-12-07T12:19 -> 2 runs     2026-12-08T00:32 -> 2 runs
2026-12-07T18:16 -> 2 runs     2026-12-08T06:21 -> 2 runs
2026-12-08T18:16 -> 2 runs     2026-12-09T00:32 -> 2 runs
```

(the created timestamps drift a few minutes past the cron minute under scheduler
lag; the hour set {0,6,12,18} is exactly the intersection of `*/2` and `*/3`.)

### What changed

```diff
-    - cron: '4 */3 * * *'
+    - cron: '34 */3 * * *'
...
-      if: github.event.schedule == '4 */3 * * *' || github.event_name == 'workflow_dispatch'
+      if: github.event.schedule == '34 */3 * * *' || github.event_name == 'workflow_dispatch'
```

**The second hunk is mandatory.** The `Resolve past signals` step gates on the cron
string literally; changing the cron alone would leave that gate matching a schedule
that no longer exists, so resolve would never run again. Both were changed together.

Resolve cadence is unchanged (still 4×/day, now at 03:34/09:34/15:34/21:34 instead
of 00:04/06:04/12:04/18:04). Scan cadence is unchanged. The only behavioural
difference is that the duplicated scan at those four hours no longer happens:
4 fewer runs/day.

---

## 2. `enhanced-ml-crypto.yml` — daily retrain double-fired at 02:38

### What was broken

```yaml
    - cron: '38 2 * * *'      # Daily retrain at 2 AM UTC
    - cron: '38 */2 * * *'    # Predict every 2h
```

`*/2` includes hour 2, so both crons match 02:38. This is not a cosmetic duplicate:
the run mode is selected in the shell, **not** by which cron fired —

```bash
elif [ "$(date -u +%H)" = "02" ]; then
  REQUESTED="train-quick"
```

so *both* runs at 02:38 resolved to `train-quick` and two 90-minute training jobs ran
(`timeout-minutes: 90`). Confirmed in the run log: two runs at ~02:4x on three
consecutive days — `2026-12-07T02:41`, `2026-12-08T02:40`, `2026-12-09T02:42`.

### What changed

The daily cron was **removed**, not offset:

```diff
   schedule:
-    - cron: '38 2 * * *' # Daily retrain at 2 AM UTC
-    - cron: '38 */2 * * *' # Predict every 2h (staggered off :00 push storms)
+    - cron: '38 */2 * * *' # Predict every 2h; the 02:38 fire is the daily retrain
```

Offsetting it to another hour would have been wrong: because the mode is derived
from `date -u +%H`, a run at 01:38 resolves to `predict`, not to a retrain. Moving
the cron would have produced one wasted predict and left the retrain to the `*/2`
fire *anyway* — i.e. still one redundant run, just a different kind. Removing the
redundant cron preserves the daily retrain exactly (02:38 is still covered by `*/2`)
and drops 1 run/day.

**Coupling recorded in the file:** if `38 */2` is ever changed to a cadence that
skips hour 02, a daily retrain cron must be restored or `train-quick` stops
happening. That comment is now in the workflow.

---

## 3. `audit-dashboard.yml` — cadence 8/day → 6/day, with the freshness threshold

### Why

Successful scheduled runs measure 104–113 min:

| run | conclusion | minutes |
|---|---|---|
| 48197484764 | success | 113 |
| 48128876395 | success | 110 |
| 48163039009 | success | 104 |

The corpus-reported 74.3 min average is an artefact of mixing cancellations into the
mean. Against a 180-min interval, 113 min leaves ~67 min of slack, and run
**48244247771** (created 06:30) still had **no job object** 156 minutes later, queued
behind `concurrency: dashboard-publish` with `cancel-in-progress: false`.

### What changed — four coupled sites

```diff
-    - cron: '10 */3 * * *'
+    - cron: '10 */4 * * *'
...
-        default: '3'
+        default: '5'
...
-        #   1. live generated_at is within --max-age-hours (default 3, matching
-        #      the 3-hourly schedule and the 63-125 min runtime) -> site fresh;
+        #   1. live generated_at is within --max-age-hours (default 5, matching
+        #      the 4-hourly schedule and the 63-125 min runtime) -> site fresh;
...
-            --max-age-hours "${{ github.event.inputs.deploy_freshness_max_age_hours || '3' }}"
+            --max-age-hours "${{ github.event.inputs.deploy_freshness_max_age_hours || '5' }}"
```

The last hunk is the one that actually matters, and it is easy to miss: the input
`default: '3'` only applies to `workflow_dispatch`. On the **schedule** event
`github.event.inputs` is empty, so the `|| '3'` fallback was what governed every cron
run. Changing only the input default would have left scheduled runs failing at 3h
under a 4h cadence — manufacturing the exact red the earlier threshold was meant to
catch.

### Threshold arithmetic

Before: 3h cadence, 3h threshold. A single missed deploy left the previous payload
live at ≈ 3h cadence + ~2h runtime ≈ 5h, so it went red — detection worked.

After: 4h cadence, 5h threshold. A single missed deploy leaves the previous payload
at ≈ 4h + ~2h ≈ 6h > 5h, so it still goes red. A healthy run publishes its own
payload (age ≈ runtime ≈ 2h), well inside 5h. The detection property is preserved;
only the slack moved.

---

## Verification actually run

| check | result |
|---|---|
| `yaml.safe_load` on all three files | parses; `meme-scanner` crons = `['4 */2 * * *','34 */3 * * *']`, `enhanced-ml-crypto` = `['38 */2 * * *']`, `audit-dashboard` = `['10 */4 * * *']`, input default `5` |
| 30-day cron expansion, pairwise intersection | `meme-scanner`: **0** shared `(hour, minute)` slots (was 4). `enhanced-ml-crypto`: single cron, no intra-workflow collision possible |
| gate string matches new cron | `meme-scanner.yml:57` = `github.event.schedule == '34 */3 * * *'` |
| `actionlint` on changed files | `audit-dashboard`: SC2015 ×2 + SC2155 — **identical** diagnostics to `origin/main` (inner lines 38:53, 42:31, 2:8), only shifted 612→621 and 1032→1041 by the added comment. `enhanced-ml-crypto`: SC2086 at inner 69:29, **pre-existing** (verified by linting the `origin/main` copy at its old line 65). No new findings |
| `pytest tools/tests/test_verify_audit_deploy_freshness.py tests/test_workflow_lint_gate.py tests/test_concurrency_queue_policy.py tests/test_schedule_guard_invariant.py tests/test_asterdex_schedule_guards.py` | **108 passed** |
| live dispatch | see below |

### What a live run can and cannot prove

- `meme-scanner` — dispatched on the branch. This exercises the whole workflow after
  the cron edit (the `Resolve past signals` gate also matches
  `github.event_name == 'workflow_dispatch'`, so both steps run).
- `enhanced-ml-crypto` — dispatched with `mode=status` (a read-only mode from the
  workflow's own `options` list) purely as a liveness check that the file still runs
  with one cron. A full `train-quick` dispatch would burn a 90-minute runner to prove
  nothing about cron matching.
- **Cron matching itself cannot be tested by dispatch.** `github.event.schedule` is
  only populated on schedule events, so the collision fix is proven arithmetically
  (above) plus observed in production after the next 00:04/03:34 cycle.
- **`audit-dashboard` freshness cannot be confirmed without a production run.** That
  workflow deploys to the three live FTP sites, so dispatching it from a branch
  would publish branch content to production — not something to do as a test. The
  gate will be confirmed by the first scheduled run after merge.
