# `picks.active_raw` was 73% expired rows — bound it to the window

**Date:** 2026-12-10 · Issue #1896

## What the live payload showed

`https://findtorontoevents.ca/audit/data/dashboard_data.json` (fetched 2026-12-10, gzipped 1,266,127 B):

| field | value |
|---|---|
| `picks.active_raw` rows | 4,897 |
| status distribution | **expired 3,561** / open 1,321 / tp_hit 9 / sl_hit 6 |
| date span | 2026-03-26 → 2026-12-10 (283 days) |
| `picks.active` | 9 rows |
| duplicate `id`s | 463 extra rows over 4,434 distinct ids |

The name promises the active pool; 73% of it was dead rows going back nine months.

## Why it happened (and why the obvious fix is wrong)

`collect_all_picks()` snapshots the pool **before** the staleness/auto-expiry pass —
deliberately, per the 2026-05-19 note in `dashboard_generator.py`, so that picks the expiry pass
drops (ETF/BOND via `NON_CRYPTO_MAX_AGE`) still reach the "Show All Picks" tile. The snapshot is
correct; what was missing is a bound. Because the upstream `active_picks.json` still carries months
of expired rows, every one of them was inherited by `active_raw`.

## Change

New `_bound_active_raw(rows, max_age_days=None, now=None)` in `audit_trail/dashboard_generator.py`,
applied when the payload is assembled:

- **non-terminal rows are always kept**, regardless of age — that is the diagnostic value (gate
  rejects and freshly-stale picks must stay visible)
- terminal rows (`expired`, `closed`, `tp_hit`, `sl_hit`, `won`, `lost`, `cancelled`, `canceled`,
  case-insensitive) are kept only inside the window
- rows with **no parseable date are kept** — silently hiding a pick is worse than carrying one stale one
- window defaults to **30 days**, overridable via `ACTIVE_RAW_MAX_AGE_DAYS`; a non-positive or
  unparseable value falls back to the default

## Verification

Against the **real live payload**, using the shipped function:

```
before: 4897  after: 1558  dropped: 3339
statuses after: {'open': 1321, 'expired': 222, 'tp_hit': 9, 'sl_hit': 6}
```

A month of recently-expired picks survives for the toggle; the 283-day archive does not.

`tests/test_active_raw_bounded.py` — **12 tests**: old expired dropped, recent expired kept, open
kept at any age, undated kept, non-dict/empty preserved, five terminal statuses windowed
case-insensitively, `max_age_days` override, env parsing (valid / invalid / unset), default is 30.

Existing suite unchanged: `tests/test_dashboard_generator.py` + `tests/test_audit_dashboard_payload.py`
→ **23 passed, 10 skipped** (skips are the pre-existing "dashboard_data.json absent" guards).

## Not addressed here

The **duplicate `id`** half of #1896 (463 extra rows sharing 4,434 ids) is untouched: `id` is a
lifecycle key shared across emitting systems, so de-duplicating or suffixing it changes what the UI
uses to track a pick. That needs its own change with a consumer audit.
