# `main` was red: the deploy oracle check broke a deploy-ordering test

**Date:** 2026-12-02
**Status:** fixed
**Broken by:** PR #1293 (squash `56c3dc8fcbd4`), the fetch-movies api_status deploy fix
**Surfaced by:** CI on `main` run `46801046002` (2026-12-02T03:14:06Z, sha `8c4d4d3b9b`)

## What was broken

PR #1293 added a post-deploy verification to the deploy step of
`.github/workflows/deploy-movieshows-all.yml`: after the upload loop finishes,
the step now calls

```python
successful_object(
    request_json('https://findtorontoevents.ca/MOVIESHOWS3/log/api_status.php', 45),
    'api_status.php row-count oracle',
)
```

That was correct for production. It broke
`tests/test_movies_rating_refresh.py::test_deploy_initializes_schema_before_any_dependent_api`,
which compiles that very step and stubs `tools.run_movies_refresh.request_json`
with:

```python
def request(url, timeout):
    assert uploads == ["tmdb-ratings.php", "fetch_new_content.php"]
    ...
    return {"success": True, "errors": 0}
```

Two independent problems, both mine:

1. **The stub ignored the URL.** Its `uploads == [...]` assertion encodes the
   "rating schema must initialise before any dependent file is deployed"
   invariant. That is true for exactly one call -- the
   `fetch_new_content.php` one -- but the stub applied it to *every* call. The
   new `api_status.php` call therefore tripped an assertion that was never
   about it: at that point 35 files had been uploaded, so the test reported
   `assert ['tmdb-rating...oast.js', ...] == ['tmdb-rating..._content.php']`
   with "Left contains 33 more items".
2. **The stub returned a schema-init payload for every URL.** Even with the
   assertion scoped, the oracle path does `count(status, 'total_records')`,
   which raises `KeyError` on `{"success": True, "errors": 0}`.

## What changed

Only `tests/test_movies_rating_refresh.py`. The stub now dispatches on URL.

- `api_status.php` -> asserts the oracle runs **after** the deploy loop, by
  comparing `len(uploads)` against the number of manifest entries counted
  straight out of the step source (`step["run"].count("('TORONTOEVENTS_ANTIGRAVITY/")`,
  measured 35). Returns a payload that actually contains `total_records`.
- `fetch_new_content.php` -> keeps the original
  `uploads == ["tmdb-ratings.php", "fetch_new_content.php"]` invariant, and the
  original `initialization_fails` behaviour, unchanged.
- Anything else -> the fallback is the schema-init path, so an unexpected third
  call still trips the ordering assertion rather than passing silently.

Nothing in the workflow was reverted. The production oracle check stays.

## Why the count is derived, not hardcoded

Hardcoding `35` would make the test fail for the wrong reason the next time
somebody adds a file to the manifest, and the tempting fix at that point is to
delete the assertion. Counting the tuples means the oracle assertion keeps
meaning "the loop finished" no matter how the manifest grows. The `> 2`
sanity assertion fails loudly if the step is ever rewritten in a shape the
count cannot see, so the check cannot silently degrade to `== 0`.

## How this was verified

```
cd <worktree at origin/main>
python -m pytest tests/test_movies_rating_refresh.py -q
```

- Before the fix: `1 failed, 16 passed` -- reproducing the CI failure exactly.
- After the fix: `17 passed`.
- Mutation test (proves the new assertion is a live gate, not decoration):
  hoisting the `api_status.php` call above `files.sort(...)` so it fires before
  any upload produced `2 failed, 15 passed`; reverting the workflow returned
  `17 passed in 0.20s`. `git status` after the revert showed only
  `tests/test_movies_rating_refresh.py` modified, i.e. the workflow was
  restored byte-for-byte.

## Lesson

When you add a call to a collaborator that a test stubs, the stub's assertions
were written for the call set that existed when it was written. A parameterless
`assert` inside a stub is almost always really about one specific call. Scope
stubs by argument (here, URL) at the moment you add the second call -- the
failure otherwise shows up on `main`, after merge, attributed to whichever
unrelated PR happens to run next.
