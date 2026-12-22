# 2026-12-22 — branch-large-file-dup-guard: the 403 is retryable, and it now says why

## Symptom

Run 50966307680 (workflow_dispatch, FAIL_ON_FINDINGS=true) failed 10 minutes in:

```
##[group]Run set -uo pipefail
python tools/branch_large_blob_guard.py $args
##[endgroup]
ERROR: HTTP Error 403: Forbidden
##[error]Process completed with exit code 2.
```

Nothing else: no URL, no method, no response body. On a repo that runs ~443 workflows off the
same runner pool, that is almost certainly the secondary rate limit rather than a permission
problem — and there is no way to tell the two apart from that line.

## What was wrong in the code

`api_get()` let `urllib.error.HTTPError` escape unread. So:

- a transient 403 aborted a 10-minute scan at its first call,
- the body (which distinguishes "secondary rate limit" from "Resource not accessible by
  integration") was discarded,
- and the traceback that reached the log was reduced to a single line by the shell's error
  handler.

## Fix

`api_get()` now:

- retries `403, 429, 500, 502, 503, 504` up to 5 attempts with exponential backoff
  (8s → 16s → 32s → 64s, capped at 120s), honouring `Retry-After` when present;
- retries transport errors (`URLError`) the same way;
- always reads and reports the response body on the final failure, e.g.
  `API HTTP 403 for https://api.github.com/repos/…/git/trees/…: {"message":"You have exceeded a secondary rate limit…"}`;
- raises `RuntimeError` instead of leaking `HTTPError`.

`__main__` catches `RuntimeError` and exits 2 (the documented evaluation-error code) after
printing one `ERROR:` line, so a real permission failure and a rate limit no longer look
identical in the log.

## Why not drop the API entirely

The tool already supports `--local` and the docstring explains the trade: in a blobless clone
every `ls-tree -l` size lookup is a promisor fetch — 424,514 of them per run, which is where the
historical 185-minute runtimes came from. The tree API returns sizes in one response per branch.
So the API stays; it just has to survive a rate limit.

## Verification

- `ast.parse` clean; the retry path is exercised by unit-level reasoning only so far — the next
  scheduled scan (Sundays 06:19Z) or a dispatch is the real test.
- Success criterion for this fix: a run either completes the scan, or fails with a body-bearing
  `ERROR: API HTTP <code> ...` line that names the cause. A bare "HTTP Error 403: Forbidden"
  should never appear again.
