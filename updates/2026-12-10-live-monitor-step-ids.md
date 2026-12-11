# live-monitor-refresh: the outcome gate read step ids that did not exist

**Date:** 2026-12-10

## One bug, two failures

Both failures traced to `.github/workflows/live-monitor-refresh.yml`:

| run | workflow | symptom |
|---|---|---|
| [48475977323](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/48475977323) | Workflow lint (actionlint) | `actionlint` step exit 1 |
| [48476015030](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/48476015030) | Live Trading Monitor Auto Refresh | `##[error]Fetch live prices concluded '' - its output for this hour is missing` (×7) |

`actionlint` said exactly why:

```
.github/workflows/live-monitor-refresh.yml:189:22: property "fetch_prices" is not defined
  in object type {breakers: {conclusion: string; outcome: string; outputs: ...}} [expression]
```

The "Gate: step outcomes" step read `${{ steps.fetch_prices.outcome }}` … `${{ steps.portfolio.outcome }}`,
but of the seven steps it gates only one (`Check circuit breakers`) had an `id:` at all. The
others were referenced by *name* as if names were ids.

At runtime a reference to a non-existent step yields an **empty string**, so the gate
reported all seven as `concluded ''` and failed the job — while actionlint flagged the same
seven lines as structural errors. One missing block of `id:` keys caused both.

## Change

Added `id:` to the seven steps that the gate reads:

| step name | id |
|---|---|
| Fetch live prices | `fetch_prices` |
| Track positions | `track` |
| Scan signals | `scan` |
| Auto-execute signals | `execute` |
| Expire old signals | `expire` |
| Recalculate Kelly fractions | `kelly` |
| Portfolio summary | `portfolio` |

No `if:` conditions on any of them (verified), so none can be skipped and turn into a false
`skipped` failure.

## Verification

Ran the real linter locally — `actionlint 1.7.7` (the version the workflow installs):

```
BEFORE patch: rc 1, 7 "property ... is not defined" errors
AFTER  patch: rc 0, clean
```

## Why the gate is worth keeping

The gate is correct in intent: the seven steps carry `continue-on-error: true` so an API blip
cannot abort the hourly refresh, and the gate re-reads their pre-mask outcomes afterwards so a
crash is loud. The bug was that it read outcomes that could never exist.
