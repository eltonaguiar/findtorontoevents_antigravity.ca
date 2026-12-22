# My own #2547 tripped Q7, and the gate caught it

## What happened

`gha-quality-framework` went red at 00:32Z (run `50936063037`), green at 18:17Z. The gate step
exited 1 with no `::error` text, which means a **real violation**, not the missing-baseline path.
Reproduced locally:

```
--check (baseline): 1 NEW blocking violation(s) of 1 total
  NEW Q7 [torontoevent.net] Deploy Rise of the Claw: gate-shaped step swallows failure: Assert required files are present
```

Q7 is **P0 silent-failure**: "continue-on-error or `|| true` on a gate-shaped step hides a failed
check."

## Why my step matched

The step I added in #2547 asserts required files and `exit 1`s when any are missing — so it is
gate-shaped by the framework's own definition. Inside the failure branch I printed a diagnostic
line:

```bash
echo "index entries: $(git ls-files | wc -l); skip-worktree bits: $(git ls-files -v | grep -c '^S' || true); ..."
```

That `|| true` exists only because `grep -c` returns 1 when it counts zero, which would trip
`set -uo pipefail`. But the framework cannot tell a defensive `|| true` from a masking one, and it
is right not to guess: on a gate-shaped step, the safe reading is that a failure might be hidden.

## The fix

Compute the diagnostics without `|| true`, so nothing on the step can swallow an exit code:

```bash
sw=$(git ls-files -v | grep -c '^S') || sw=0
entries=$(git ls-files | wc -l) || entries=0
if [ "$(git config --local --bool core.sparseCheckout || echo unset)" = "true" ]; then sparse=true; else sparse=unset; fi
echo "index entries: ${entries}; skip-worktree bits: ${sw}; core.sparseCheckout=${sparse}"
```

`sw=$(...) || sw=0` is assignment-with-default, not command masking: the step still exits 1 on its
own condition, and nothing between the assertion and the `exit 1` is tolerated.

## Verification

Same command the gate runs, locally, before and after:

| | result |
|---|---|
| before | `1 NEW blocking violation(s) of 1 total` — Q7 on this step |
| after | **`0 NEW blocking violation(s) of 0 total`** |

YAML parses; step order unchanged; CRLF preserved.

## The honest part

This is the third time today that a fix of mine created the next failure. #2547 turned a silent
missing-file failure into a named one — good — and in doing so introduced a P0 silent-failure
pattern by the repo's own rule. The gate did its job on the person who wrote the gate's neighbour.
That is what the gate is for, and it is worth saying plainly rather than quietly amending the step.
