# The freshness banner was downloading the 28 MB payload a second time

## What the deployed page does

#1955's shared loader landed (verified live: one `loadAuditDashboardData()` promise, no `?Date.now()` on the payload). In a
browser, after that deploy:

| metric | before | after |
|---|---|---|
| payload requests | 5 | **2** |
| payload decoded | ~5 x 28 MB | 40.7 MB |
| JS heap | ~120 MB (reported) | **48.9 MB** |
| DOMContentLoaded | 5 s+ / timed out once | **601 ms** |
| load event | - | **676 ms** |

Two requests remained, and the second was `data/dashboard_data.json?_=1796897518200` - 1.1 MB gzipped, 1,533 ms.

## Where it came from

`audit_dashboard/dashboard_freshness.js` tracks several freshness sources and fetches each one through:

```js
function fetchJSON(url, timeoutMs) {
  return fetch(url + '?_=' + Date.now(), { cache: 'no-store', signal: ctrl.signal })
```

Its own registry includes:

```js
{ id: 'dashboard-data', url: 'data/dashboard_data.json',
  extract: function(json) { return json && json.generated_at; } }
```

So the banner downloaded the entire 28 MB payload - twice, because the page had already fetched it - to read **one
timestamp**. `cache: 'no-store'` guaranteed it could not be reused.

## Fix

```js
if (typeof window.loadAuditDashboardData === 'function' && /(?:^|\/)data\/dashboard_data\.json$/.test(url)) {
  return window.loadAuditDashboardData().catch(function() { return null; });
}
```

The freshness banner now reads the same in-memory document the rest of the page uses; every other source keeps its own
timeout+`no-store` fetch, which is correct for small files that change independently.

## Verified

- `node --check audit_dashboard/dashboard_freshness.js` → rc 0.
- The guard regex matches `data/dashboard_data.json` and `/audit/data/dashboard_data.json`, and does **not** match
  `data/edge_stability/edge_stability_index.json`, `data/money_ready_verdict.json`, `data/theory_tracker.json`, or
  `data/dashboard_data.json.bak`.
- **Pending:** the file ships with the next `audit-dashboard` regen. Success condition: the browser shows
  `payload_requests: 1` and the heap drops again.
