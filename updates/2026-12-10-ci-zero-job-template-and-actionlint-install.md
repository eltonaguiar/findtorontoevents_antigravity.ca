# Two CI defects that were failing on every push

**Date:** 2026-12-10

## 1. `Dynamic Runner Template` — 22 of the last 80 failed runs, all `workflow file issue`

Every push to **every** branch, including `main`, produced a failed run for `_dynamic-runner-template.yml`
with 0 jobs:

```
X fix/battleground-ftp-change-detection-20261210 Dynamic Runner Template #2049 · 48576198511
X This run likely failed because of a workflow file issue.
jobs: 0
```

The file declares `on: workflow_call:` only — it is a reusable template, not a workflow — and **nothing in the
repository calls it**. `git grep _dynamic-runner-template origin/main` returns the template itself plus three
audit documents under `2026-11-14/`, one of which already recorded it as "no-run" (expected for a reusable
workflow). So the repo paid a red run per push for a file that had no callers.

Removed: `.github/workflows/_dynamic-runner-template.yml`.

If zero-job runs persist after this lands, the cause is a different file — the next step is to compare the
`workflow file issue` annotation per run id, not to assume this deletion fixed the class.

## 2. `Workflow lint (actionlint)` — 21 failures, all the same infra error

```
actionlint 1.7.7  tar: Error is not recoverable: exiting now
##[error]Process completed with exit code 2.
```

The install step delegated to the upstream helper:

```yaml
bash <(curl -sSf https://raw.githubusercontent.com/rhysd/actionlint/main/scripts/download-actionlint.bash) 1.7.7
```

That helper downloads the release tarball with no retry and no integrity check, so a truncated download surfaces
as a lint failure — a gate reporting red because its own tool failed to install. Replaced with an explicit,
retried install that must prove the binary works:

```yaml
for attempt in 1 2 3; do
  if curl -fsSL --retry 3 --retry-delay 2 --max-time 120 -o /tmp/actionlint.tgz "$url" \
     && tar -xzf /tmp/actionlint.tgz -C "$PWD" actionlint; then break; fi
  echo "::warning::actionlint ${version} download attempt ${attempt} failed - retrying"
  rm -f /tmp/actionlint.tgz actionlint
  sleep 5
done
./actionlint --version
```

`./actionlint --version` is the assertion: if three attempts cannot produce a working binary, the step fails with
the download error instead of a phantom lint error, which is the distinction that was missing for 21 runs.

## Verification

- `actionlint v1.7.12` run locally over the whole `origin/main` workflow tree: the template file was valid
  (so its zero-job runs were never a YAML defect) and `workflow-lint.yml` parses after the edit.
- A dispatch of `workflow-lint.yml` on the branch is the end-to-end check for the install step.
