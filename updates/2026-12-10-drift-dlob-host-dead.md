# Ten identical errors per run described one dead host

**Date:** 2026-12-10

## What was found

The latest **green** `copy-trader-intelligence` run (07:02Z) contains:

```
Scanning SOLUSDT (index 0)...   [ERROR] DLOB /l2: HTTPSConnectionPool(host='dlob.drift.trade', port=443):
                                Max retries exceeded with url: /l2
Scanning BTCUSDT (index 1)...   [ERROR] DLOB /l2: ... (same)
Scanning ETHUSDT (index 2)...   [ERROR] DLOB /l2: ... (same)
Scanning DOGEUSDT (index 7)...  [ERROR] DLOB /l2: ... (same)
... 10 lines, one per market ...
Active picks: 0
```

Checked the host directly rather than assuming a runner problem:

```
dlob.drift.trade                -> NO DNS (gaierror)
drift.trade                     -> 198.202.211.1
app.drift.trade                 -> 216.150.16.129
nslookup dlob.drift.trade 8.8.8.8 -> no answer
```

`dlob.drift.trade` no longer resolves **anywhere**. The Drift DLOB feed is gone, not degraded, so the
copy-trader scanner has been producing zero Drift picks while every run reported success.

## Change

`copy_trader_intel/drift_scraper.py` now resolves the host **once per process**:

- on failure it prints a single `[SKIP] dlob.drift.trade does not resolve (...) — Drift DLOB source
  unavailable for this run` plus a `::warning title=drift dlob unreachable::` annotation, and returns
  `None` immediately for every later call
- requests are not attempted at all against a host known to be gone (previously: 3 retries × 4 markets)
- `dlob_unavailable_reason()` exposes the cause so callers can record it

No behaviour changes when the host resolves.

## Verification

`tests/test_drift_dlob_unavailable.py` — 2 tests:
- dead DNS: five `dlob_get` calls produce **exactly one** `[SKIP]`, one `::warning`, **zero** `requests.get`
  calls, **one** DNS lookup, and `dlob_unavailable_reason()` names the host
- reachable host: the request still runs and returns the parsed JSON, reason is `None`

`py_compile` clean.

## What this does not fix

The endpoint is still dead. Wiring the scanner to Drift's current API (or disabling the source outright)
is a product decision that needs the new endpoint's documentation; this change makes the failure visible
and cheap instead of silent and noisy.
