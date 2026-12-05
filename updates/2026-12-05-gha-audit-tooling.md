# GHA audit tooling (split from #1391) — 2026-12-05

## What this ships

Four read-only audit tools plus the reports they produced, taken from
`fix/gha-commit-contention-and-silent-failures` (#1391) and re-based onto
`main` at `5c1e58c307f4`. No workflow file, no `requirements.txt` change:
nothing here can alter how any workflow runs.

| Tool | What it answers |
|---|---|
| `tools/gha_static_sweep.py` | Per-workflow triggers/crons/dispatch-only, plus gate steps pointing at modules that don't exist |
| `tools/gha_unfailable_verification_scan.py` | Verification-named steps that cannot fail (`\|\| true`, `continue-on-error`, `\|\| echo`) and whether a compensating gate exists in the same job |
| `tools/gha_workflow_coverage_audit.py` | Per-workflow verdict ledger sampled from the runs API, cache-backed and resumable (`--fetch` / `--report`) |
| `tools/gha_failed_log_triage.py` | Failed-run log triage into a JSON + markdown report |

Reports: `reports/gha_static_sweep.json`, `reports/gha_dead_gates.json`,
`reports/gha_unfailable_verification.json`,
`reports/gha_workflow_coverage_{ledger.md,report.md}`,
`reports/gha_failed_log_triage{,_report.md}.json`.

## Why it was split out of #1391

#1391 bundled three unrelated things at three different risk levels:

1. **This tooling** — read-only, safe.
2. **33 workflows changed from `pip install <explicit list>` to
   `pip install -r requirements.txt`** — a runtime change on every scheduled
   run of those workflows.
3. **`requirements.txt` gaining `xgboost`, `lightgbm`, `catboost`, `ccxt`** —
   heavy wheels now installed by all 33 of those workflows.
4. **Two workflows with their `schedule:` block commented out.**

(2) and (3) need their own proof: switching a workflow to the monorepo
`requirements.txt` is only safe if that file is a superset of what the
workflow previously installed, and adding four compiled ML packages to 33
scheduled jobs changes their install time and failure surface. (4) is
discussed below. Keeping all four in one PR means a green check tells you
nothing about which of them is safe.

## The cron removal in #1391 was based on a YAML-parsing artifact

#1391's accompanying doc (`updates/2026-12-04-gha-workflow-fixes.md`, not
carried over) states:

> `swing_screener_daily.yml` and `value_resolver_quarterly.yml` are
> **intentional opt-in sidecar workflows** — they only have
> `workflow_dispatch` triggers (no active `schedule`).

That is not true of the files on `main`. Both have a live schedule:

```yaml
# .github/workflows/swing_screener_daily.yml
'on':
  schedule:
    - cron: '11 14 * * 1-5'   # Mon-Fri 14:00 UTC
```

```yaml
# .github/workflows/value_resolver_quarterly.yml
'on':
  schedule:
    - cron: '35 7 1 */3 *'
```

The likely cause is the same defect #1391 fixed elsewhere in its own scanner:
PyYAML parses an unquoted `on:` key as the boolean `True`, so a scan that
reads `doc["on"]` sees no triggers at all and concludes "dispatch-only". Both
files above quote the key as `'on'`, but a scanner that normalizes only
`doc.get("on")` and not `doc.get(True)` will still mis-read the neighbouring
files — and the conclusion was then applied to these two.

### The crons were green, not broken

The runner modules genuinely do not exist (`alpha_engine/swing_screener_runner.py`
and `alpha_engine/value_resolver_runner.py` are absent from `main`), but both
workflows guard on that and skip cleanly:

```yaml
- name: Check for runner module (opt-in sidecar guard)
  id: runner_check
  run: |
    if python -c "... find_spec('alpha_engine.swing_screener_runner') ..."; then
      echo "module_exists=true" >> "$GITHUB_OUTPUT"
    else
      echo "module_exists=false" >> "$GITHUB_OUTPUT"
      echo "::warning::... not found — skipping (opt-in sidecar)"
    fi
```

and every scheduled run has succeeded:

- `swing_screener_daily.yml`: 47352456002 (12-04), 47126232997 (12-03),
  46902261962 (12-02), 46666502033 (12-01), 46437560958 (11-30) — all `success`
- `value_resolver_quarterly.yml`: 45783540507, 45750615133, 45743569091,
  36830228505, 28504296431 — all `success`

So disabling the schedule gains nothing (the runs already do no work) and
costs two things: the workflow stops firing the moment its runner module
lands, and `tests/test_ueps_workflow_yaml.py` fails, because it pins
`_cron_semantic_fields("swing_screener_daily.yml") == ["14","*","*","1-5"]`
and the quarterly equivalent. That test failure is the only red check on
#1391.

The correct fix for "gate points at a module that doesn't exist yet" is the
one already in the file — a guarded skip — not deleting the trigger.

## Verification

```
python -m pytest tests/test_reports_json_parseable.py -q   ->  7 passed
python3 tools/gha_static_sweep.py                          ->  exit 0
python3 tools/gha_unfailable_verification_scan.py          ->  exit 0
python3 tools/gha_workflow_coverage_audit.py --help        ->  exit 0
python3 tools/gha_failed_log_triage.py --help              ->  exit 0
```

`tests/test_reports_json_parseable.py` pins an exact count of committed
`reports/*.json` artifacts. This branch adds four, so the pin was re-measured
on the rebased tree: 468 → **469**. The test asserts every one of the 469
parses, and it passes.

### Live output worth acting on

`gha_static_sweep.py` over the current 410 workflows:

```
scheduled:                336
dispatch/call ONLY:        42
gates on MISSING module:   2   <- the two intentional opt-in sidecars above
unusable crons:            0
continue-on-error:        311 in 77 files
```

`gha_unfailable_verification_scan.py`:

```
70 workflows have 101 verification-named steps that cannot fail
  of which 98 have NO compensating gate in the same job
```

The 98 figure is the real backlog item this tooling exists to expose: a step
named like a verification that swallows its own failure reads as a passing
check. That is the same class of defect as the `> file ... || true` truncation
in `robust-edge-miner.yml` (fixed separately), and it cannot be fixed
wholesale — each one needs a judgement about whether the gate should be fatal.

## Left in #1391

Not carried over, still open for its author:

- the 33-workflow `pip install -r requirements.txt` switch
- the `requirements.txt` additions (`joblib`, `ccxt`, `xgboost`, `lightgbm`,
  `pytz`, `catboost`)
- the two cron removals
