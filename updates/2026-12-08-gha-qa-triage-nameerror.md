# `gha_qa.py triage` crashed before it could report anything

**Date:** 2026-12-08
**File:** `tools/gha_qa.py`
**Symptom:** every `triage` invocation exited 1 with

```
NameError: name '_trig' is not defined
  at tools/gha_qa.py:988, in cmd_triage
```

## What was broken

`cmd_triage` built its workflow list as a dict literal:

```python
workflows = [{"name": ..., "path": ...,
              "_trig": parse_triggers(workflow_local_path(repo, w.get("path") or "")),
              "has_schedule": _trig["has_schedule"],   # <- NameError
              "crons": _trig["crons"],
              "events": _trig["events"], ...} for w in wfs_raw]
```

`"_trig"` is a **dict key**, not a variable, so the three sibling entries read an
undefined name. The list comprehension raised on the first workflow, so the whole
workflow half of the triage — schedule coverage, cron inventory, `NEVER_RUN` detection,
`workflows_by_state` — was unreachable. `inventory` worked, `runs` worked, and only
`triage` died, which is why the failure looked like a broken tool rather than a finding.

## What changed

Parse once per workflow, name it, and use the name:

```python
workflows = []
for w in wfs_raw:
    trig = parse_triggers(workflow_local_path(repo, w.get("path") or ""))
    workflows.append({..., "_trig": trig, "has_schedule": trig["has_schedule"],
                      "crons": trig["crons"], "events": trig["events"], ...})
```

Nothing about the classification rules changed; the `_trig` key is still emitted so any
downstream consumer of the payload sees the same shape.

## How it was verified

- **Before:** `python3 tools/gha_qa.py triage --runs reports/gha_runs_20261208.json`
  → exit 1, no output file, `NameError` in stderr.
- **After, same command and inputs:** exit 1 (findings, as designed), payload written,
  `repos[0].workflows` = **427** entries, `workflows_by_state` populated; e.g.
  `2hour-challenge` parses to `has_schedule: true`, `crons: ["5 12 * * 1-5"]`,
  `events: ["workflow_dispatch", "schedule"]`.
- **Regression test:** `tests/test_gha_qa_triage_triggers.py` — fakes `gh`, points
  `LOCAL_CHECKOUTS` at a temp checkout with one scheduled workflow, and asserts a workflow
  entry, its schedule flag, cron and events all survive. It fails with the exact
  `NameError` when the fix is reverted, and passes with it.

## Context found while verifying

The first job-level census across 180 runs / 255 jobs (2026-12-08) is what needed
`triage`, and it found the reason to care: `hardening gates` failed **30 of 37** runs in
the window (81%), 20 of those on the same step, `Render-time gate (fail closed)`. A job
that is red four times out of five still shows as "recovered" on a
last-success/last-failure comparison, because the successes are interleaved.
