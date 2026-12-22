# spike-scanner blamed the key for a transport failure

## What happened

Run `50937448975` (00:41:24Z, GitHub-hosted) failed:

```
##[error]Spike scan rejected or failed (body above). Reconcile secrets.LIVE_MONITOR_KEY with the server-side key.
##[error]Process completed with exit code 56.
```

The body was **empty**. `curl -s` suppresses the transport error, so nothing was printed and the
step's only remaining hypothesis was "the key is wrong".

## The key was fine

Two measurements:

| probe | result |
|---|---|
| bogus key against the endpoint | `{"ok":false,"error":"Unauthorized"}` in ~0.3s, HTTP 200 |
| the 22:27Z successful run's body | `{"ok":true,"action":"scan_all","crypto":{...}}` |

So a rejected key produces a **clean JSON body**, and this run produced **nothing**. curl exit 56
is `CURLE_RECV_ERROR` — a receive failure. The run was a network/TLS blip, not an auth problem,
and the error message sent the next reader to rotate a secret that works.

## The fix

Three changes, each closing one way this can mislead:

1. **`curl -sS` instead of `-s`** — the transport error now reaches the log instead of being
   suppressed, so the body and the error are distinguishable.
2. **Retry transport failures only.** A definitive server answer (auth/DB) breaks out immediately;
   an `rc != 0` or empty body retries 4 times with backoff (20/40/60s). Retrying a real auth
   rejection would just waste 2 minutes and still fail.
3. **Two distinct error messages.** `::error title=spike scan transport failure::curl exited N`
   versus `::error title=spike scan rejected::server answered: {...}`. The first explicitly says
   "not an auth error" and cites the 0.3s bogus-key probe as the reason.

## Verification

Retry logic run standalone against four stubs:

| scenario | attempts | result |
|---|---|---|
| immediate `{"ok":true}` | 1 | ok |
| transport failure (`rc=56`, empty) | 4 | `transport-failure (rc=56)` |
| `{"ok":false,"error":"Unauthorized"}` | **1** | `rejected` — fails fast, no wasted retries |
| flaky: 56, 56, then ok | 3 | ok |

YAML parses; all four steps preserved; CRLF kept.

## Note on the sibling workflow

`torontoevent-spike-scanner.yml` already has challenge-aware retry (my #2535). This file,
`spike-scanner.yml`, is a **different workflow** pointing at the same endpoint and had no retry at
all. Two files, one API, different resilience — worth remembering when one of them goes red and the
other does not.
