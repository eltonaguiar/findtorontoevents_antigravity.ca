# My own tests broke CI: `utils` means two different things

**Date:** 2026-12-10 - regression from #1954, found within ~6 minutes

## What happened

Three `CI Tests` runs failed at 09:04-09:05Z, right after #1954 merged:

```
ERROR collecting tests/test_hmm_regime_ingest_payload.py
E   ImportError: cannot import name 'post_to_api' from 'utils'
    (.../utils/__init__.py)
```

## Why

`scripts/hmm_regime.py` (and `kelly_sizer.py`, `garch_vol.py`) do `from utils import post_to_api`.
That means **`scripts/utils.py`**, and locally it resolves - those modules insert their own directory
at the front of `sys.path`.

But the repo *also* has a top-level `utils/` **package** which does not export `post_to_api`. On CI,
another test has usually imported the root package first, so `utils` is already cached in
`sys.modules`; the cache wins over `sys.path`, and the import blows up. My tests passed locally because
nothing had imported the root package first.

## Fix

New `tests/_script_imports.py`:

1. drop any cached `utils` / `config` modules
2. put `scripts/` first on `sys.path`
3. import the script under test
4. restore the previous module objects so other tests see what they expect

Both new test files now load their scripts through it instead of using a plain `import`.

## Verification - the CI condition reproduced locally

Not just "tests pass": the failing condition was reproduced explicitly by importing the root package
first, exactly as CI does.

```
preloaded root utils -> ...\utils\__init__.py
......                                                                   [100%]
6 passed
```

Same result from a clean repo-root run (6 passed). Both files compile.

## Lesson

Importing a script by its package name is not equivalent to how it runs in production. The test must
reproduce the *collision*, not just the happy path - a green local run proved nothing here, and CI
caught it six minutes after merge.
