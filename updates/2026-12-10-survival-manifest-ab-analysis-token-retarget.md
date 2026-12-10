# Fix-survival manifest: retarget `outcome_compensated` to the file that carries it

**Date:** 2026-12-10
**Workflow:** `fix-survival.yml` → job `survival`, step "Every validated fix must still be in the tree"

## What was broken

`Fix Survival` run [48468901429](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/48468901429) failed:

```
FAIL ab-analysis-outcome-gate           lost          missing ['outcome_compensated']
::error::ab-analysis-outcome-gate is lost (missing ['outcome_compensated'])
```

## Root cause — not a lost fix

`fixes/survival_manifest.json` listed `outcome_compensated` under
`path: .github/workflows/ab_analysis.yml`. That token has **never** existed in that
workflow:

```
$ git log -S 'outcome_compensated' origin/main -- .github/workflows/ab_analysis.yml
(no commits)
$ git grep -n outcome_compensated origin/main
GHACTIONS_LIVE/gha_quality.json:24:  "q7_outcome_compensated": 3,
fixes/survival_manifest.json:197:      "outcome_compensated"
tools/gha_quality_framework.py:613:  "q7_outcome_compensated": sum(...)
updates/2026-12-10-ab-analysis-outcome-gate.md:61
```

The fix has two halves in two files:

1. `.github/workflows/ab_analysis.yml` — the last-step aggregator that reads each
   pre-mask outcome and exits 1 on a crash (this *is* present: `Gate: step outcomes and
   gate verdicts`, `O_DSR`).
2. `tools/gha_quality_framework.py` — the Q7 counter `q7_outcome_compensated` that
   reports how many outcome-reader masks were treated as compensated.

The manifest put the second half's token on the first half's file, so the check could
never pass.

## What changed

- `ab-analysis-outcome-gate` keeps its two real tokens (`.github/workflows/ab_analysis.yml`).
- New entry `ab-analysis-outcome-compensated-count` anchors `q7_outcome_compensated` to
  `tools/gha_quality_framework.py`.

## Verification (local, real runs — not assumed)

| Step | Result |
|---|---|
| `python tools/check_fix_survivals.py` before | **rc 1**, `FAIL ab-analysis-outcome-gate lost missing ['outcome_compensated']` |
| after the edit | **rc 0**, `all 18 validated fixes are still in the tree` |
| `--self-test` after the edit | **rc 0**, `intact passes; reverted, regressed and deleted are all caught` |

The self-test matters: it proves the change retargeted a mis-specified entry without
weakening the guard's ability to detect a genuine revert.

## Note

`validated_run` is `null` for both ab-analysis entries — the original fix was merged
without a validating run id, which is why the failure message reads "merged with
validating run None". Recording a real run id would be better; that is a separate
hygiene item and was not changed here.
