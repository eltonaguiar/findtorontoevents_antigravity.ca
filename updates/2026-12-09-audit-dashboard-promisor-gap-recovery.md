# audit-dashboard: recover from a partial-clone promisor gap instead of retrying it

## What was broken

`audit-dashboard` fails intermittently on its **scheduled** runs, and the failure
is not a timeout. Run `48269989336` (schedule, 2026-12-09T09:22Z) died in step 51
**"Commit updated data"** with these exact lines:

```
fatal: remote error: upload-pack: not our ref 282cfd4e2a7a1eb556732364928cea0eea38299a
fatal: could not fetch 3cc4e8cf77a78e1d04e30146eafe784e62c9518d from promisor remote
Push attempt 1 failed, merging origin/main (partial-clone-promisor: ...), retrying in 20s
```

The workflow checks out with `filter: blob:none` (deliberate — a full-blob clone of a
~19GB `.git` hangs `actions/checkout`, documented at `audit-dashboard.yml:143-153`).
That makes the clone a **promisor**: history objects are fetched lazily from the
remote on demand. When the object git needs to compute a merge base has been deleted
from the remote (the `not our ref` half means the ref holding it is gone), the fetch
can never succeed.

`push_with_cadence_backoff.sh` already **classified** this correctly and counted it as
`merge_failures`, explicitly not as a push collision (the 2026-12-08 comment calls this
out). But classifying is all it did: all four attempts re-issued the same impossible
fetch, so the backoff schedule (20s / 60s / 150s) was spent on an operation that
could not succeed, and 41 downstream steps were skipped — including the FTP deploy.
The payload had already been built successfully; it just never shipped.

## What changed

`.github/scripts/push_with_cadence_backoff.sh` gains `_shallow_merge_fallback()`: when
a merge fails **with class `partial-clone-promisor`**, it retries that merge with a
depth-1 fetch and merges `FETCH_HEAD`.

```bash
git fetch --depth=1 origin "$BRANCH"
git merge --no-edit -X ours FETCH_HEAD
```

Two properties make this the right recovery rather than a workaround:

- **A depth-1 fetch never walks history**, so it needs no missing object. The gap
  that broke the normal pull is not consulted at all.
- **The merge still records the live tip as a parent**, so the subsequent push
  remains a fast-forward. Blobs for the files we touch are already in the working
  tree (only *historical* blobs are absent under `blob:none`).

On success the attempt is logged as `Recovered from the promisor gap on attempt N`,
the merge-failure counters are **not** incremented (nothing was abandoned), and the
run proceeds to the post-merge gate and push. On failure the previous behaviour is
unchanged: counters increment, warning is emitted, normal backoff continues.

Scope: only the `partial-clone-promisor` class is affected. `local-changes` and
`merge-conflict` failures keep the existing path — a depth-1 fetch cannot fix a dirty
tree or a content conflict, and pretending otherwise would hide them.

## Verification

New test `test_promisor_gap_recovers_instead_of_burning_every_retry` runs the real
helper against a real bare remote, with a `git` shim on `PATH` that fails only
`pull` using the production log lines above.

| check | result |
|---|---|
| new test **without** the fix | **fails**: `partial-clone-promisor: 4, outcome: failure`, exit 1 — reproduces production exactly |
| new test **with** the fix | passes; asserts `Recovered ... attempt 1`, `merge_failures == 0`, and that the commit reached the remote |
| `tests/test_push_with_cadence_backoff.py` | 12 passed |
| related suites (`safe_commit_push`, `pull_then_push_commit_bounded`, `cron_collision`) | 79 passed, 401 skipped |
| `bash -n` | syntax OK |

The helper is called by 3 workflows (`audit-dashboard`, `ci-tests`, `verification-tests`),
so all three inherit the recovery.

## Context: what the surrounding log review found

The review that produced this fix also disproved two claims circulating about the
scheduled fleet, which matters because both would have sent work in the wrong direction:

- **"GHA Skipped-Run Gate run 27 failed."** It did not. Run `48281711925` concluded
  **success**; the job's steps all passed.
- **"`ci-tests` is the top waste item at 60.7% failure."** The 60.73% figure (14,106
  min / 849 runs / 8,566 wasted) is real, but it is **PR-branch churn**, not a main
  regression: the last 12 `main` runs are 0 failures (5 success, 7 cancelled by the
  deliberate latest-wins concurrency). Its RED verdict came from
  `48284241552` on branch `fix/forward-trackers-20261209`. Cutting that cost means
  trimming the 3-version matrix on PRs, which changes a CI guarantee — a design
  decision, not a bugfix, so it is not bundled here.
- **Caching:** 252 of 337 workflows that use `actions/setup-python` do **not** set
  `cache: 'pip'`. A blanket edit is unsafe (many install ad-hoc packages with no
  `requirements.txt` for `setup-python` to key on), so no bulk change was made.
- **Evidence:** 0 of 442 `meta.json` files have `evidence.log` populated, so every
  tracker verdict currently rests on a run conclusion alone — the thing `DESIGN.md` §4
  forbids for `GREEN_VERIFIED`.
