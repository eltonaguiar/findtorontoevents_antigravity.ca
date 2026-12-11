# `multi-asset-scanner`: five failed pushes used to end the job green

## What was wrong

The commit step ended with:

```bash
for i in 1 2 3 4 5; do
  ...
  bash .github/scripts/safe_push.sh && break
  echo "Push attempt $i failed, retrying..."
  sleep $((i * 3))
done
```

If all five attempts failed, the loop ended with the exit status of the last `sleep` - **0** - so the step succeeded and
the job reported success while the scan output was never committed. Everything this workflow exists to produce
(`alpha_engine/data`, `copy_trader_intel/data` - the multi-asset picks the audit page reads) was silently discarded.

This is the same shape documented in PR #1854 for `polymarket-signals`, whose push failed at 23:44:10 and recovered at
23:44:22 - the retry working is what hid the defect.

## The fix

`pushed=0` before the loop, `if bash safe_push.sh; then pushed=1; break; fi` inside it, and after the loop:

```bash
if [ "${pushed:-0}" -ne 1 ]; then
  echo "::error::push failed on all 5 attempts - the multi-asset scan output was NOT committed"
  exit 1
fi
```

## Negative test (the point of the change)

The loop body was extracted and run with a `fake_push.sh` that always exits 1:

| version | exit code |
|---|---|
| old (`… && break` … `done`) | **0** - five failures, step succeeds |
| new (`pushed` flag + `exit 1`) | **1** - `::error::push failed on all 5 attempts` |

That is the reproduction: the old form cannot fail, so nothing about it was ever observable in a green run.

## What this does not claim

The success path is unchanged and is exercised by the dispatch run on this branch. The **failure** path cannot be forced
in CI (it needs a real push rejection), so the evidence for it is the local negative test above, not a red run.

## Also noted, not changed

The `MASKED` verdict on this workflow looks wrong. Every scan step carries `continue-on-error: true`, but step 6
("Fail if any scanner step failed") reads `steps.<id>.outcome` - the pre-mask result - and exits 1 with
`::error::multi-asset scan steps failed:<names>`. That is the correct pattern, not a mask: the steps continue so the
pipeline finishes, then the job fails. Correcting the verdict needs a run where a step failed and the job went red;
that search is separate from this change.
