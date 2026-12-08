# Retired: daily-stock-refresh.yml, track-quick-picks.yml, and the dead findstocks/api surface

Date: 2026-12-08
Task: Kanban t_f13e5c13 (sibling of t_da465d91 / t_9e534227)
Worktree evidence: probes run from this host on 2026-12-08 with
`curl -w '%{http_code} %{size_download}'`, plus `gh api` run history.

## The defect

Three scheduled workflows claimed work that cannot happen. The legacy
`findstocks/api/` PHP backend is gone from the live host and has **never existed
in this repository**: `git log -- findstocks/api` on `origin/main` is empty and
`git ls-tree -r origin/main findstocks/api/` returns nothing. The only
`findstocks/` tree in the repo is `.htaccess`, `index.html`, `kimis_claw/` and
`portfolio2/`.

Every failure was downgraded, so the runs were green:

| Workflow | Crons | How the failure was hidden |
|---|---|---|
| `daily-stock-refresh.yml` | `41 22 * * 1-5`, `41 14 * * 1-5` | `::warning::` on every non-200; `continue-on-error: true` on the refresh and both verify steps |
| `track-quick-picks.yml` | `57 23 * * 1-5`, `57 12 * * 0` | curl piped into `python3 -c` with bare `except:`/`except Exception:` -> a 404 HTML body prints "not JSON" and the step exits 0 |
| `alpha-engine-daily-picks.yml` (step 11) | n/a (cascade) | `curl ... > /dev/null 2>&1 || echo "::warning::..."` then prints "PHP daily refresh triggered." |

Run history for the two schedules (all `success`, `gh api
repos/eltonaguiar/findtorontoevents_antigravity.ca/actions/workflows/<wf>/runs`):

* `daily-stock-refresh.yml`: 2026-12-07 22:43Z, 2026-12-07 14:44Z, 2026-12-04 22:42Z, 2026-12-04 14:44Z, 2026-12-03 22:44Z
* `track-quick-picks.yml`: 2026-12-07 23:58Z, 2026-12-06 13:00Z, 2026-12-04 23:58Z, 2026-12-03 23:59Z, 2026-12-02 23:58Z

## Live probe (2026-12-08)

| URL | result |
|---|---|
| `/findstocks/api/` | 404 |
| `/findstocks/api/import_picks.php` | 404 |
| `/findstocks/api/fetch_prices.php` | 404 |
| `/findstocks/api/daily_refresh.php` | 404 |
| `/findstocks/api/get_report.php` | 404 |
| `/findstocks/api/tracked_portfolios.php` | 404 |
| `/findstocks/api/quick_picks.php` | 404 |
| `/findstocks/portfolio/` | 404 |
| `/findstocks/portfolio/report.html` | 404 |
| `/findstocks/portfolio/quick-picks.html` | 404 |
| `/findstocks/portfolio2/api/penny_stocks.php` | 200 (JSON quote list) |
| `/findstocks/portfolio2/api/stock_intel.php` | 200 (JSON, `ticker` required) |
| `/findstocks/alpha/latest_picks.json` | 200 (live picks JSON, unrelated surface) |

The 404 bodies are 50webs HTML error pages, not JSON - which is why the
`python3 -c` parsers in `track-quick-picks.yml` treated them as a parse error and
kept going.

## Consumer check (the decision this task required)

Nothing consumes what these workflows wrote, and every table they touched has a
live path that does not depend on them.

* **`daily_prices` (price records)** - read by live code:
  `findstocks/portfolio2/api/stock_intel.php` and
  `findstocks/kimis_claw/api/{competition,real}.php`. It is written by
  `daily-prices-yf-refresh.yml` -> `tools/refresh_daily_prices_yf.py`, whose own
  header says it *"Replaces the DEAD fetch_prices.php (HTTP 404) that froze
  daily_prices at 2026-04-29"*. Five most recent runs: success, latest
  2026-12-08 08:36Z.
* **`stock_picks` (picks import)** - `stock-picks-writer.yml` states the legacy
  table *"had NO writer in this tree"*; the equity pipeline now runs in-repo
  (`stocksunify2-ledger-port.yml` -> `data/daily-stocks.json` ->
  `tools/sync_stocksunify2.py`) and that workflow feeds the table from the
  canonical file. `import_picks.php` was not the writer of record here.
* **`tracked_portfolios`** - schema-only: `schema-baseline.sql` defines it and
  `docs/DB_SCHEMA_stocks_backtests_2026-05-15.md` records **0 rows**. No PHP, JS
  or Python file in the tree reads it; the only references are the dead workflow
  and schema/docs.
* **quick-pick cache / `quick_picks.php`** - no reader anywhere in the tree, no
  page: `/findstocks/portfolio/quick-picks.html` is 404 and the whole
  `/findstocks/portfolio/` directory is gone.
* **`report.html` page** - 404, and the workflow's own summary printed it as if
  it existed. No in-repo page links to it (`findstocks/index.html` links only to
  `/audit/`).

No alternative endpoint for these filenames exists: the same names under
`/findstocks/portfolio2/api/`, `/api/` and `/live-monitor/api/` were probed and
all return 404 in the sibling task's analysis.

## Decision

1. `daily-stock-refresh.yml` -> `daily-stock-refresh.yml.disabled`
2. `track-quick-picks.yml` -> `track-quick-picks.yml.disabled`
   (both `git mv`, with a `# RETIRED 2026-12-08` header recording the dead
   surface, the consumer check, and how to revive: same convention as the other
   retired `*.yml.disabled` workflows.)
3. `alpha-engine-daily-picks.yml` step 11 (the silent `daily_refresh.php`
   cascade) removed; its comment block records why.
4. New guard `tools/gha_dead_endpoint_guard.py`, wired into
   `workflow-lint.yml`, fails any active workflow that references
   `/findstocks/api/`, `/findstocks/portfolio/report.html` or
   `/findstocks/portfolio/quick-picks.html`. It also refuses to pass over fewer
   than 300 active workflow files, so a collapsed glob cannot read as a green
   guard. `tests/test_gha_dead_endpoint_guard.py` pins both properties.

Retiring is the correct branch of the task's decision tree: there is no consumer
to repoint at a live endpoint, and every candidate replacement that does exist
(`portfolio2/api/*`, `daily-prices-yf-refresh`) is already called by a different,
live workflow. The guard makes the "endpoint is dead -> step goes green" failure
mode fail the build instead.
