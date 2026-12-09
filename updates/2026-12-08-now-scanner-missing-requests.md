# now-scanner: `requests` was never installed, so Discord notify failed on every run

**Date:** 2026-12-08
**Workflow:** `.github/workflows/now-scanner.yml` (job `scan`)
**Found by:** silent-finding triage of `reports/gha_tracker/gha_job_tracker.sqlite3`,
then verified by hand.

## What was broken

The workflow's install step was:

```yaml
- name: Install dependencies
  run: pip install pymysql
```

The last step in the job runs an inline Python block that imports from
`cross_aggregation.freshpicks_notify`:

```python
from cross_aggregation.freshpicks_notify import send_fresh_pick
```

and `cross_aggregation/freshpicks_notify.py:28` is:

```python
import requests
```

`requests` was never installed. The import raised `ModuleNotFoundError`, the
caller wraps the whole block in `except Exception as e` and prints

```
Discord notify failed (non-fatal): No module named 'requests'
```

so the step exited 0 and **the job reported success**. Confirmed twice in the
tracker, on runs whose conclusion is `success`:

```
2026-12-08T16:41:30Z Discord notify failed (non-fatal): No module named 'requests'
2026-12-08T17:15:16Z Discord notify failed (non-fatal): No module named 'requests'
```

Effect: no Rapid Fire pick has been posted to `#fresh-picks` from this workflow
for as long as the step has existed. Nothing else in the job is affected — the
tracker and scanner steps run before it and do not import `requests`.

## What changed

One line:

```diff
       - name: Install dependencies
-        run: pip install pymysql
+        run: pip install pymysql requests
```

No code, no test, no logic changed. `requests` is already a dependency elsewhere
in the repo, so no new package family is introduced.

## Why this one and not the others

Three defects came out of the same triage pass. This is the only one that is
unambiguous, one line, and demonstrably not a deliberate design decision:

- `tools/fx_meanrev_research.py` is **deliberately absent**. `docs/edge_research/29_NEXT_STEPS_2026-11-23.md:196`
  says *"Do NOT restore `tools/fx_meanrev_research.py` without approval. It is
  another agent's tool from a refused branch."* The `CHAIN_FAILED` warning is the
  intended visible state, introduced by
  `updates/2026-11-23-fx-cron-log-visibility-fix.md`. Not touched.
- `paper-pilot-daily::run-paper-pilot` copies `SRC=tools/strategy_builds_2026-05-31`
  to `/tmp` and runs the harness from there, but `SRC` is not committed. Fixing it
  means deciding whether the harness should be committed or the step deleted —
  an owner decision, not a repair.

## Verification

- `cross_aggregation/freshpicks_notify.py:28` is `import requests` — confirmed on
  `origin/main`.
- The two log lines are in the tracker with `run_conclusion = success` — the
  finding is invisible to a red/green check by construction.
- YAML parses after the edit (`python3 -c "import yaml; yaml.safe_load(...)"`).
- The next scheduled `now-scanner` run should log `Sent N Rapid Fire picks to
  #fresh-picks` instead of the `ModuleNotFoundError` line. This cannot be observed
  until that run happens; it is not claimed here.
