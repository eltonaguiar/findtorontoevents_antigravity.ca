# Why the Tiingo hourly quota vanished before the cron queue head

**Date:** 2026-12-08 · **Branch:** `fix/consult-multi-key-repair` · **PAPER ONLY**

## The symptom

The hourly fill kept ending with nothing to show:

```
ranked queue: CBS, TMK, CA, CTXS, TWX, TGNA, STJ, TIF ...
STOP: keyed source out of hourly quota after 3/40 (0 OK). No record written for CBS
```

Five consecutive hours recorded 3 records and 0 successes; the next hour recorded
0. The names at the head of the queue were not the problem — they were fine to ask.

## What the allocation actually is

Tiingo Starter (free) is **50 requests/hour, 1,000/day, 500 unique symbols/month**
([pricing](https://www.tiingo.com/about/pricing)). The refusal arrives as HTTP 200
with a text body, which the fetcher already treats as `BudgetExhausted` rather than
a data verdict.

Fifty requests should be ~50 names. It was recording 3–17.

## Root cause 1 — an empty CSV is an answer, but it was retried like a failure

`fetch_one_keyed()` retries up to `retries + 1` times (3 by default). That is right
for a network error and wrong for an empty answer: when the vendor returns a valid
CSV with no rows inside the window, the symbol has no history there, and asking
twice more cannot change that.

The ranked queue is ordered by member-months, so its head is the **longest-tenured
dead names** — exactly the symbols that answer empty. At 3 requests each:

```
15 dead names × 3 requests = 45 of the 50-request hour
```

which is the `15/40 (0 OK)` line, reproduced exactly. Once the allocation is gone
the run stops, so the queue never reaches a name that would have answered.

## Root cause 2 — settled answers were re-asked every hour

`fetch_prices_keyed()` treats every record with `status != OK` as unfinished,
including `FAILED` records that carry `source: tiingo` — i.e. the vendor already
answered them. On the current queue head that was 16 re-asks per hour, and because
the queue is rebuilt from the same weights, the same names came back every run.

## Root cause 3 — the schedule overlaps its own window

`--ranked 40 --sleep 75` spends 50 minutes in one run, so a run's tail lands inside
the next rolling hour. The allocation never gets a clean slate.

Also still possible: the hourly `qa-market-validation` GitHub Actions job uses
`secrets.TIINGO_API_KEY` (runs at 11:18 and 12:24 today, ~10 minutes each,
`tools/qa_ledger.py` walks a quote failover chain). **Whether that secret is this
same token cannot be read from here.** If it is, it is a second consumer of the
same 50 requests and no local scheduling change can create capacity.

## What was changed

| change | effect |
|---|---|
| Empty answer returns immediately (after the rename fallback) | a dead name costs **1** request, not 3 |
| Rename fallback still costs exactly one extra request, once | the BK/MMC/GPS discovery path is preserved |
| `settled_failed()` skips `FAILED` + `source: tiingo` unless `--retry-failed` | an hour cannot be spent re-learning known answers |
| Ranked queue filters settled names before taking N | the queue advances instead of restarting at the same head |
| `REQUESTS` counter printed as `N HTTP request(s)` at completion and at STOP | an exhausted hour can be attributed to the run that spent it |

## Effect

The same 50 requests now settle up to ~50 names per hour instead of ~15 names with
zero answers. The 263-record stale backlog drains in roughly 6 hours of normal cron
traffic rather than never.

## Verification

* `tests/test_index_constituents.py` → **22 passed**, including three new tests:
  an empty answer costs exactly **one** request; a rename still gets its extra
  request; a settled failure is not re-asked unless `--retry-failed`.
* The counter is exercised by the same tests (the stub counts calls through
  `_tiingo_rows`, which is where `REQUESTS` is incremented).

## Not changed

* The crontab. The `:05` job keeps `--ranked 40`; it is now simply not spending the
  hour on names that answer empty or were already answered.
* If the GitHub Actions key is the same token, the honest fix is a separate key for
  GHA — adding or rotating keys is an operator action, not something this session
  can do.

PAPER ONLY.
