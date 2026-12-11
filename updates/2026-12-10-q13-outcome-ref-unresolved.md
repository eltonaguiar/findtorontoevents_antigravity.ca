# Q13: an outcome reader that names a step id which does not exist

## How it was found

Adding the outcome gate to `live-monitor-refresh.yml` (PR #1892) shipped **without** the `id:` keys its `env:` block
read, because I restored the file mid-edit and re-applied only the breaker rewrite. The first dispatch -
**`48476015030`** - failed:

```
success   Fetch live prices
success   Track positions
...
success   Portfolio summary
failure   Gate: step outcomes
```

Every producer green, the gate red. `${{ steps.execute.outcome }}` with no `id: execute` resolves to an **empty
string**, which is not `success`, so the gate failed on seven non-existent steps. The gate was right and the wiring was
wrong - which is the outcome a gate should produce, but only by accident.

## The rule

`Q13 outcome-ref-unresolved` (P1): a step reads `steps.<id>.outcome` or `.conclusion` for an id that is not a step in
that job.

Two failure modes, both silent:

- the guard is **permanently red** (compares `''` to `success` and fails every run), or
- the guard is **permanently green** (the branch it protects never matches, so the check it was written to perform never
  happens).

The second is the dangerous one, and it is indistinguishable from a passing gate on the run page.

## Implementation

The job-level pass that collects `steps.<id>.outcome` references (added for Q7's outcome-compensated verdict) now also
compares them against the step ids present in that same job.

- self-test pins: a reference to `steps.missing` fires; the same fixture with `steps.probe` is silent
- repo measurement: **0 findings** - every existing reader resolves, including the two aggregators added this week
  (`ab_analysis`, `live-monitor`)

## What it would have caught

This exact edit, on the first run rather than after a dispatch. `--check` would have flagged
`live-monitor-refresh.yml  reads steps.<id>.outcome for an id that does not exist: live-refresh:execute` before the push.
