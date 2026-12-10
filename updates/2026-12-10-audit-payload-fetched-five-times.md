# `/audit` fetched its 28 MB payload five times per visit

## Measured on the live page

`https://findtorontoevents.ca/audit/`, Chrome, after a settled load:

```
resource entries matching dashboard_data:  5
each: transfer 1,237 KB  decoded 28,202 KB   (gzip works: 22.8:1)
start times: 395 / 440 / 441 / 441 / 1,745 ms
DOMContentLoaded 442 ms   load 448 ms   JS heap 120 MB
```

**Five fetches of the same 28.2 MB document - ~141 MB of JSON parsed on one page visit.** Transfer is not the problem:
the server already gzips (28,878,457 -> 1,266,127 bytes, `Content-Encoding: gzip`). The cost is repeated download, parse
and memory.

## Why

Two call sites, both defeating HTTP caching on purpose:

```js
fetch('data/dashboard_data.json?' + Date.now())                                  // line 972
await fetch('data/dashboard_data.json?' + Date.now(), { cache: 'no-store' })     // line 3419
```

`?Date.now()` makes every request a unique URL; `cache: 'no-store'` forbids reuse outright. The server's
`Cache-Control: public, max-age=300, must-revalidate` can never apply, so any second consumer - and every reload - pays
for the whole document again.

## Fix

One single-flight loader, used by both sites:

```js
function loadAuditDashboardData() {
  if (!window.__auditDDPromise) {
    window.__auditDDPromise = fetch('data/dashboard_data.json')
      .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); });
    window.__auditDDPromise.catch(function () { window.__auditDDPromise = null; });  // allow retry after failure
  }
  return window.__auditDDPromise;
}
```

The failure path is preserved: the catch resets the promise so a later call retries, and
`loadExternalDashboardDataIfFresher` still falls back to the embedded payload and reports it through
`setAuditDataSource`.

Staleness is bounded by the server's `max-age=300`, and the page already compares `generated_at` and shows the source it
used.

## Verified before shipping

- all **19** inline `<script>` blocks pass `node --check`
- no `dashboard_data.json?' + Date.now()` remains; no `cache: 'no-store'` for this document
- the loader is defined before both call sites, and the kill-switch block still renders from the shared data

## What is not addressed

The payload itself is 28.9 MB decoded because `picks` is 25.2 MB of it:

| slice | rows | bytes |
|---|---|---|
| `picks.active_raw` | **4,897** | 13.12 MB |
| `picks.recent_closed` | 3,500 | 12.01 MB |
| `picks.active` (what the page renders by default) | 9 | 0.06 MB |

`active_raw` is entirely gate-rejected rows (`_gate_passed: False` on 4,897 of 4,897) collapsing to **417 distinct
symbol/direction** pairs, kept for a "show-all" toggle whose own comment says "~170 picks". Capping or splitting that is a
product decision; this change only stops paying for it five times.
