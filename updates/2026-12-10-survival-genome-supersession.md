# The survival guard was right: a validated fix was superseded, not lost

**Date:** 2026-12-10

## What failed

`Fix Survival` went red twice (09:52Z, 09:53Z):

```
FAIL genome-ftp-single-retry   lost   missing ['tdot_try1']
::error title=fix survival::genome-ftp-single-retry is lost (missing ['tdot_try1']) -
  it was merged with validating run 48425268119; re-apply it or record why it was intentionally removed
```

## Why it happened

PR #1856 added a single gated retry (`tdot_try1`) for a "flaky" FTP 530 in `genome-daily-pipeline.yml`.
Probe runs #1965/#1967/#1970 then showed the 530 was **not** flakiness:

- `FTP_SERVER_TDOTEVENT`, `FTP_SERVER_50WEBS`, `FTP_HOST` are the **same 16-character host**
- `FTP_USERNAME_TDOTEVENT` and `FTP_USERNAME_50WEBS` are the **same username** (`user_TE_eq_50=yes`)
- only the password differed (`pass_TE_eq_50=no`), and the step wrote to the identical directory

So the retry re-uploaded identical bytes to the identical destination with a stale password. Another agent
replaced the ladder with a single deploy using `FTP_*_50WEBS` and the correct docroot
(`/tdotevent.ca/genome/`), which removed the `tdot_try1` step id - and the manifest correctly noticed.

## Change

The manifest entry is **not deleted**. `must_contain` now tracks the replacement
(`Deploy to tdotevent.ca`, `server-dir: /tdotevent.ca/genome/`), and `why` records the supersession with
the probe evidence, so the guard keeps protecting the current form of the fix. Deleting the entry would
have retired the guard silently - the exact failure mode it exists to prevent.

## Verification

```
python3 tools/check_fix_survivals.py --self-test   -> self-test OK: intact passes; reverted, regressed and deleted are all caught
python3 tools/check_fix_survivals.py               -> all 18 validated fixes are still in the tree
```

(18 here counts the genome entry, which still fails to `ok` only because its marker now matches the
replacement.)
