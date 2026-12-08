# GitHub Actions tracker: validate cached log artifacts

## What was broken

`tools/gha_job_tracker.py::run_is_fresh` treated a completed same-attempt run as
fresh whenever every stored job had a non-null `log_path`. It never checked the
file itself or the `log_truncated` flag. Deleted, empty, corrupt, or partial log
evidence could therefore prevent collection from retrying.

This is a reproduced cache correctness defect, not a claim that the current
owner database has missing artifacts. The earlier audit snapshot's 530 missing
populated paths were historical; a later owner pass had recovered them.

## What changed

- Resolve relative log paths against the repository root; preserve absolute paths.
- Reject missing paths and marked-truncated logs.
- Stream each gzip through EOF in 1 MiB chunks, requiring nonempty text and a
  readable trailer. Report unreadable/empty artifacts as cache misses.
- Preserve completed-run, run-attempt, force-refresh, and previous-job-attempt
  behavior. No schema, extraction budget, networking, or owner-write changes.
- Existing cache fixtures now contain real gzip files instead of imaginary paths.

The existing `track_workflow` caller retries collection when this gate returns
false. Retrying cannot restore logs that GitHub no longer retains, and a run
that exceeds the unchanged extraction budget will remain incomplete.

## Verification

- Before the fix: `python3 -m pytest tests/test_gha_job_tracker_cache.py -q`:
  **7 failed, 10 passed**. Failures covered deleted files, zero-byte files,
  invalid gzip, empty decompressed logs, truncation flags, and damaged CRC/footer
  after more than one read chunk.
- After the fix:
  `python3 -m pytest tests/test_gha_job_tracker_cache.py tests/test_gha_job_tracker.py -q`:
  **33 passed**. Deleted evidence triggers job/log acquisition again; valid
  relative and absolute evidence preserves cache reuse.
- `python3 tools/gha_job_tracker.py --help`: **passed**, without collection.
- `python3 -c "import py_compile; py_compile.compile('tools/gha_job_tracker.py', doraise=True)"`:
  **passed**.
- `git diff --check`: **passed**.
- Independent review quoted the old non-null-count implementation verbatim and
  found no significant issue in the bounded source/test change.
- Consistent SQLite backup of the owner tracker: **3,893 completed runs**;
  both old and new gates classified **3,181** as fresh, with **zero changed
  classifications**, zero log-network requests, and zero owner-database writes.
  Snapshot integrity check: **ok**.

The snapshot result confirms valid current caches retain their behavior; it does
not certify the semantic correctness of those workflows or complete the
all-workflow/all-attempt audit. GitHub CI evidence is recorded separately in the
pull request; the local checks above are not substituted for remote CI.

## Remote follow-up

The first PR checks were not green: lint found four inherited v6 action pins,
and full test run `48177711635` reported 26 failures in existing safe-push,
cost-reader, action-pin and deploy tests. The complete test archive is retained;
the targeted cache/miner tests passed separately and none of the listed failing
test files is changed by this repair.

Peer main commit `453ff99b31c3` swept the action pins to v7. Our redundant
pin proposal #1690 was closed when its remaining diff became documentation-only,
rather than claiming another agent's fix. Exact-head read-only lint run
`48182189557` passed all 420 files, 12 queue tests and 9 pin-floor tests.

Fresh checks against current main are required before this cache PR can be
called CI-verified; the older full-suite failures are not silently discounted.
