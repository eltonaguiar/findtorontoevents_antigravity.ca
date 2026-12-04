# GHA Failure Digest shipped no diagnosis — log fetch and exit-code fallback fixed

**Date:** 2026-12-04
**Files:** `tools/gha_raw_logs.py`, `tests/test_gha_raw_logs_escape.py`
**Consumer:** `.github/workflows/gha-failure-digest.yml` → issue #1389

## What was broken

Every entry in the digest issue carried a **fetch error instead of a diagnosis**:

```
- **fetch error:** gh api /repos/.../actions/jobs/144769361741/logs... failed rc=1:
  the response contains terminal escape sequences; pass --allow-escape-sequences
  to output it anyway
```

Two independent defects.

**1. The log fetch could never succeed.**

- `api_raw()` called `gh api /repos/{repo}/actions/jobs/{id}/logs` with no flag.
- On gh ≥ 2.60 that endpoint refuses a body containing ANSI escapes unless
  `--allow-escape-sequences` is passed. So every failing job recorded `fetch error`
  and the digest published no cause at all.
- The flag **does not exist on gh 2.45.0** (`gh api --help` has no mention of it), so
  it cannot simply be hard-coded — this fleet runs several gh versions.

**2. Exit-code-only failures reported nothing, even with the log in hand.**

`extract_cause()` filtered `Process completed with exit code N` out of *both* the
cause and the outcome (it is in the `GENERIC` tuple). For the most common failure
class — a step that just exported a non-zero status — the digest therefore printed
`cause: no error line found in log` for a log that plainly said `exit code 56`.

## What changed

`tools/gha_raw_logs.py`:

- New `_supports_escape_flag()` probes `gh api --help` once and caches the answer.
- `api_raw()` appends `--allow-escape-sequences` **only** for `/logs` endpoints and
  only when the local gh advertises it. If a gh refuses with the escape-sequence
  message but does not list the flag in `--help`, one retry is made with the flag
  appended. Non-log endpoints never probe and never see the flag.
- New `ANSI_RE`; `clean_lines()` now strips ANSI/OSC escapes as well as the runner's
  timestamp prefix, so an extracted cause never carries colour codes.
- `extract_cause()` now builds `outcome` from **all** `##[error]` annotations
  (generic ones included — an exit code is legitimate as "how it ended"), and when
  no specific cause survives the generic filter it returns the terminal annotation
  as the cause instead of "no error line found in log".

The last point is deliberately not "guess a root cause from the exit code": for the
`curl 56` case the digest now reports exactly what the log says, and a human reads
`56 = receive failure`. Fabricating `network_error` from an exit code is the pattern
`docs/AGENT_DIFF_FABRICATION_PATTERN_2026-05-31.md` exists to prevent.

## Verification

- `python3 -m py_compile tools/gha_raw_logs.py` → clean.
- `python3 -m pytest tests/test_gha_raw_logs_escape.py tests/test_gha_raw_logs_rate_limit.py -q`
  → **14 passed** (9 new, 5 pre-existing unchanged).
- The refusing-gh path cannot occur on this box (gh 2.45.0 prints logs happily), so it
  is pinned by stubbed tests: flag appended when advertised, not appended when absent,
  not added to non-log endpoints, one retry on the refusal message, unrelated errors
  raised without retry.
- Live end-to-end against the real red run `47262209721`, before → after:

```
- job `index-content` — failing step: **Index All Creator Content (Batch 4 - remaining creators)** (1896 log lines)
  - cause: `no error line found in log`          # before
  - cause: `##[error]Process completed with exit code 56.`   # after
```

The `fetch error` line is gone in both runs, because this box's gh never refused; the
stubbed tests are the proof for the runner's newer gh.

## Not fixed here

The digest still lists a workflow whose *latest* run failed even when that run was a
one-off `push` on an abandoned branch or belongs to a `disabled_manually` workflow
(9 reds in the census, only 1 of them a live `main` schedule — see issue #1389). That
is a filtering decision for the workflow, not a log-fetch bug.
