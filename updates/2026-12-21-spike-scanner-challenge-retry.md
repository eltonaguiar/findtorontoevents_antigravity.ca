# Spike scanner: retry only the transient GoDaddy challenge, with a time budget

## What was broken

`.github/workflows/torontoevent-spike-scanner.yml` failed once after the move to GitHub-hosted
runners, with:

```
##[error]Spike scan got an HTML bot-challenge page from GoDaddy (not an auth error) on all 6 attempts.
```

The failure looked like a runner-IP block, so the obvious response would have been to move the job
back to `gx10`. The evidence says otherwise:

- run `50910411170` (22:05:58Z, `ubuntu-latest`) failed;
- run `50915552478` (22:33:30Z, `ubuntu-latest`) succeeded, and every call returned `"ok":true` on
  attempt 1;
- the last run on `gx10` (`50887696051`, 22:05:10Z) succeeded, as did older `gx10` runs.

Same host, same code, 28 minutes apart, one failure and one clean success. The challenge is
**transient and IP-level**, not runner-specific. Moving back to `gx10` would not have fixed it and
would have reduced capacity for nothing.

The real defect was the retry policy. The old loop retried **every** outcome six times, sleeping
`attempt * 15` seconds, for a total of about 5 minutes. Two problems followed:

1. A transient challenge episode observed here lasted longer than that ~5-minute budget, so a
   healthy run failed with no fault of its own.
2. Auth and DB errors were also retried six times, which cannot help and only delays the error.

## What changed

Both the scan step and the pattern-build step now:

- retry **only** when the body is an HTML challenge page (`<html`, `<HTML`, `<!DOCTYPE`);
- stop immediately on any other failure (auth, DB, empty body), so the classified error surfaces at
  once instead of five minutes later;
- use a **time-based** budget (`CHALLENGE_BUDGET=900`, 15 minutes) rather than an attempt count, so
  a single challenge episode cannot exhaust it. 15 minutes is three times the longest episode seen;
- still exit non-zero with a specific message when even the longer budget is exhausted.

CRLF line endings were preserved; the file contains zero bare LF bytes.

## How it was verified

- YAML parses; job `scan`, four steps, `runs-on: ubuntu-latest`, `timeout-minutes: 30` unchanged.
- The retry loop was extracted and run standalone against five stubs:

| Scenario | Result | Attempts |
|---|---|---|
| immediate `{"ok":true}` | success | 1 |
| challenge twice, then ok | success | 3 |
| `Unauthorized` | immediate fail, no retry | 1 |
| empty body | immediate fail, no retry | 1 |
| challenge for the whole budget | fail with the budget message | 7 |

The 15-minute production budget cannot be exercised in a unit run, so the loop was tested with a
6-second budget and the same code path; the only difference is the constant.

## Risk

A job genuinely challenged for more than 15 minutes still fails, which is correct: that is a real
host-side block worth a human look. The job has `timeout-minutes: 30`, so the 15-minute budget plus
the rest of the steps fit inside the job limit.
