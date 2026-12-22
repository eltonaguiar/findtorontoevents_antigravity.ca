# gha-summary-report died on our own exhausted quota; its retry could not outlast a limit

## What failed

Run `50939305622` (01:00Z scheduled), job `generate-and-publish`:

```
2026-12-22T00:53:41Z - Error: HTTP 403: API rate limit exceeded for user ID 38769710
2026-12-22T00:53:41Z ##[error]Process completed with exit code 1.
```

Class: **external, self-contended.** The summary queries the GitHub API for fleet data, and the
shared token's limit was already spent — partly by our own sweep volume tonight. 40144 read this
log; the finding is theirs.

## The defect this exposed

`tools/gha_summary_lib.py:run_gh()` *did* have a rate-limit retry, so the first reading was "handled".
It was not:

```python
retries: int = 3,     # ...
delay = 2.0
...
if attempt < retries - 1 and ("rate limit" in err or "403" in err or "429" in err ...):
    time.sleep(delay); delay *= 2
```

Three attempts sleeping **2s then 4s** — six seconds total. A secondary rate limit lasts tens of
seconds, and a primary-limit window is up to an hour. So the retry was structurally incapable of
outlasting the condition it was written for.

Second defect: it matched a bare `"403"`, which is also what a permission error and a bad token
return. Those never improve by waiting, so the loop spent its retries on hopeless failures and then
reported the same thing.

## The fix

- `retries` 3 → **6**; delay 2s → **15s**, doubling to a 240s cap: `15/30/60/120/240` — about
  7.5 minutes worst case, which covers a secondary-limit window and stays inside the job's
  60-minute timeout.
- Only rate-limit signatures retry: `rate limit`, `secondary rate`, `429`, or `403` **together with**
  `rate limit`. A permission 403, a bad token, or a 404 fails immediately.
- The sleep is logged (`rate limited (attempt n/6); sleeping Ns`) so the next reader can see the
  backoff happening rather than inferring it.

## Verification

`import sys` was missing from the module — my first patch would have raised `NameError` inside the
retry path, turning a rate limit into a crash. Caught by checking imports before committing.

Retry decision, 7 cases:

| error | retry |
|---|---|
| `HTTP 403: API rate limit exceeded` | **yes** |
| `secondary rate limit detected` | **yes** |
| `HTTP 429: Too Many Requests` | **yes** |
| `HTTP 403: Resource not accessible by integration` | **no** — fails fast |
| `HTTP 403: Bad credentials` | **no** — fails fast |
| `HTTP 404: Not Found` | **no** |
| empty | **no** |

`7/7` correct. Module imports cleanly; `run_gh` defaults verified as `timeout=120, retries=6`.
CRLF preserved.

## Not fixed here

The 403 itself. This makes the summary survive a limit it meets; it does not reduce the demand.
Worth noting for the report: our own concurrent sweeps contribute to the shared limit, so a
workflow that reads the whole fleet is inherently contending with the tools that watch it.
