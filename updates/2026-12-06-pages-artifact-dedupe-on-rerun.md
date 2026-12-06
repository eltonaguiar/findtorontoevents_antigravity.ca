# Deploy Rise of the Claw: a re-run could never deploy again ("Artifact count is 2")

**Date:** 2026-12-06
**Workflow:** `.github/workflows/deploy-riseoftheclaw.yml`
**Evidence:** run [47684041863](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/47684041863),
logged in the CI digest, issue #1531.

## What was broken

The digest recorded this workflow as failing with:

```
##[error]Error: Multiple artifacts named "github-pages" were unexpectedly found for this workflow run. Artifact count is 2.
```

The workflow itself is correct — one `actions/upload-pages-artifact@v4`, one
`actions/deploy-pages@v4`, and the wait step added on 2026-12-04 for the
eventual-consistency race is still right. The defect is what a **re-run** does:

- a re-run keeps the same `run_id`;
- GitHub keeps the `github-pages` artifact produced by every *earlier attempt*;
- `deploy-pages` refuses to deploy any run that holds more than one artifact with
  that name.

That run was on `attempt: 3` and its artifact list held two entries:

| artifact | size | created |
|---|---|---|
| `github-pages` | 51,370,683 B | 18:18:24Z (attempt 1) |
| `github-pages` | 51,347,154 B | 18:28:45Z (attempt 2) |

So the deployment was wedged: every subsequent retry added a third upload but the
count never dropped back to 1, and the run was eventually cancelled by the
concurrency group. Retrying a red deploy made it *less* likely to recover, which
is why this one kept reappearing in the digest.

## What changed

In the existing `Wait for the pages artifact to be addressable` step, immediately
before the polling loop:

1. list this run's `github-pages` artifacts, sorted by `created_at`;
2. delete every artifact **except the newest** (this attempt's upload, which has
   already completed before this step starts);
3. then poll as before, so `deploy-pages` sees exactly one.

`permissions` gains `actions: write` (it already had `actions: read`, required by
the same step since 2026-12-04). The dedupe is best-effort: a failed delete warns
and the run continues to the poll, which still refuses to call `deploy-pages` on
an ambiguous count rather than deploying a stale artifact.

No thresholds, no deploy path, and no retry of `deploy-pages` itself were added —
the "exactly one deploy-pages call" invariant documented in the workflow stays
intact.

## Verification

- `python3 -c "import yaml; yaml.safe_load(open('.github/workflows/deploy-riseoftheclaw.yml'))"`
  → parses; `jobs: ['deploy']`, `permissions: {contents: write, pages: write, id-token: write, actions: write}`.
- Step order re-read from the parsed document: `13 Wait for the pages artifact to be addressable`
  → `14 Deploy to GitHub Pages`.
- The delete expression was evaluated against the real artifact list shape:
  `[...] | sort_by(.created_at) | .[0:-1] | .[].id` yields the older id only, and
  yields nothing when a single artifact exists (first-run case is a no-op).

Not verifiable locally: the actual re-run behaviour requires a re-run on GitHub.
The next red deploy that is manually re-run should show
`deleting stale 'github-pages' artifact <id> from an earlier attempt` and then
proceed to `Deploy to GitHub Pages`.
