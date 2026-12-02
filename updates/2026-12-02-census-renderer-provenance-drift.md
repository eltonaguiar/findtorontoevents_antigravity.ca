# Census renderer re-emitted a stale pagination claim

**Date:** 2026-12-02
**Files:** `reports/render_gha_census.py`, `tests/test_render_gha_census.py` (new)
**Branch:** `docs/gha-census-report`

## What was broken

The 411-workflow census report and the script that generates it disagreed with
each other about how the census enumerates workflows.

- `tools/gha_census_latest_run.py` walks `.../actions/workflows?per_page=100&page=N`
  explicitly. It does **not** use `gh api --paginate`, because that command emits
  one JSON document per page back to back, so `json.loads()` dies on page two with
  `Extra data: line 1 column 61052`. (`--slurp` is absent from some `gh` builds.)
- `reports/render_gha_census.py`, however, still *described* the tool as using
  "one paginated `gh api --paginate .../actions/workflows?per_page=100`".

The committed report `reports/GHA_CENSUS_411_WORKFLOWS_2026-12-02.md` had been
hand-corrected during review, so **the file was right and the generator was
wrong**. Re-running the generator would have silently restored the incorrect
description -- a report that is only accurate until the next time it is built.

## What changed

1. The provenance template string in `reports/render_gha_census.py` now states
   the explicit page-walk, and why `gh api --paginate` is avoided.
2. Added `tests/test_render_gha_census.py` with four tests that assert against
   the **generated** output rather than the committed file, so this drift class
   is caught at test time instead of at review time:
   - the old wording `one paginated` must not appear; `page=N` must appear; and
     any occurrence of `--paginate` must be on a line that disclaims it
   - published counts must be derived from the TSV (fixture 2-of-3 green = `66.7`)
   - output must be ASCII-only
   - a missing TSV must be a clean error naming the producer tool, not a traceback

## How it was verified

| Check | Result |
|---|---|
| Renderer reproduces the committed report byte-for-byte | `EXACT MATCH` (`diff -q` silent vs `/tmp/wf_census.tsv`) |
| New tests | `4 passed` |
| **Mutation test:** restore the buggy wording, re-run | `1 failed, 3 passed` -- `test_renderer_does_not_claim_gh_api_paginate` fires |
| Renderer compiles | `py_compile` OK |
| Output is ASCII | `LC_ALL=C grep -c '[^ -~]'` = `0` |
| Merge conflicts vs current `origin/main` | `0` |
| Repo-wide old-path reference check (for the prose-move branch) | `0` hits |

The mutation test is the load-bearing one: without it, all four tests would have
passed against the broken renderer as well.

## Not changed

The report's measured numbers and the two census tools are untouched. Only the
provenance prose in the generator, plus the new test file.
