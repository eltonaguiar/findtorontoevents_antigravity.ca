# Weekly Exhaustive Stock Simulation: retired, because its endpoint never existed in git

**Date:** 2026-12-08
**Finding:** t_9e534227 — the only red workflow on `main`; `batch 0` failed twice, 0 combos tested
**Fix task:** t_da465d91 — "Apply fix for weekly exhaustive stock simulation dead endpoint"
**Chosen remedy:** (c) retire the workflow and its schedule

## Decision

The card offered three remedies. Two of them cannot be delivered honestly from this
repository, and the third is what a permanently-red weekly job deserves.

| remedy | verdict | why |
|---|---|---|
| (a) repoint the batch call at a real `portfolio2` endpoint | **rejected** | The only live endpoints are `findstocks/portfolio2/api/penny_stocks.php` (quote list) and `stock_intel.php?ticker=` (per-ticker intel). Neither runs a `direction x TP x SL x hold x commission` sweep, so a repointed batch would answer `ok:false` or `combos_ran=0` — a green-looking job that simulates nothing. Writing a *new* `exhaustive_sim.php` is a re-implementation of a script nobody has the source of, against a DB schema that is not visible from this host, and it stays red until someone deploys it. |
| (b) restore `findstocks/api/exhaustive_sim.php` on the host and commit it | **impossible** | There is nothing to restore *from*. `git log --oneline -- findstocks/api` on `main` returns **no commits at all**: the path has never existed in this repository (history was stripped 2026-05-23, but the tree has carried no `findstocks/api/` since). No tracked file anywhere mentions `exhaustive`. The endpoint was an unversioned host script that has since been deleted, so its source exists in no place we can reach. |
| (c) retire the workflow and its schedule | **done** | Fully verifiable here, reversible (the body is kept in git), and it stops a job that is red by construction from training people that red means nothing. |

## Evidence — live host (probed 2026-12-08T07:1xZ, `curl -w '%{http_code} %{size_download}'`)

| URL | result |
|---|---|
| `findstocks/` | `200` (133 495 B — but `.htaccess` 301s the landing page to `/audit/`) |
| `findstocks/api/` | `404` (992 B Apache body) |
| `findstocks/api/exhaustive_sim.php?key=…&batch=0` | `404` — the call batch 0 makes |
| `findstocks/api/daily_refresh.php?key=…` | `404` — step 4 of this workflow |
| `findstocks/portfolio/report.html` | `404` — the URL step 5 printed as "Full results" |
| `findstocks/portfolio2/` | `403` (exists, listing denied) |
| `findstocks/portfolio2/api/penny_stocks.php` | `200` (17 184 B JSON quote list) |
| `findstocks/portfolio2/api/stock_intel.php` | `200` (76 B — `{"ok":false,"error":"ticker parameter required"}`) |
| `findstocks/portfolio2/index.html` | `404` — portfolio2 ships no HTML page |

The same request pattern was probed against `findstocks/api/`, `findstocks/portfolio2/api/`,
`/api/` and `/live-monitor/api/` for every endpoint the legacy stock workflows call
(`exhaustive_sim`, `daily_refresh`, `import_picks`, `fetch_prices`, `get_report`,
`tracked_portfolios`, `quick_picks`): **all 404**. The legacy `findstocks/api/` surface is
gone from the host, not merely the one script.

## Evidence — repository (`origin/main`, `bc3315dc58e2`)

* `git ls-tree -r origin/main -- findstocks` → `.htaccess`, `index.html`, `kimis_claw/`,
  `portfolio2/api/{db_config,db_connect,penny_stocks,stock_intel}.php`,
  `portfolio2/data/penny_picks_latest.json`. No `findstocks/api/`, no `findstocks/portfolio/`.
* `git log --oneline -- findstocks/api` → empty (never tracked, on `main` or any ref reachable here).
* `findstocks/.htaccess` redirects only `^$` and `index.html` to `/audit/` — the product
  surface this workflow belonged to is being wound down.
* Outside archival directories (`2026-11-14/`, `final_2026_11_14/`, `GHACTIONS_*`) the only
  references to this workflow are two prose inventories (`docs/BINANCE_DEPENDENCY_AUDIT.md`,
  `docs/GITHUB_ACTIONS_INVENTORY_2026-05-15.md`). No gate, manifest or consumer lists it, so
  removing it breaks nothing downstream.
* The repo already retires workflows this way: **12** `.github/workflows/*.yml.disabled`
  files were present before this change (now 13).

## Change

1. `git mv .github/workflows/weekly-stock-simulation.yml .github/workflows/weekly-stock-simulation.yml.disabled`
   — GitHub only registers `.github/workflows/*.yml`, so both the `56 6 * * 0` cron and the
   `workflow_dispatch` entry point are inert. The body is kept so the exact surface the sweep
   needs stays documented.
2. A retirement header at the top of the file records the dead URLs, why "repoint" cannot
   work, and the restore path.
3. The "Full results" line now prints `https://findtorontoevents.ca/findstocks/portfolio2/`
   instead of the 404ing `findstocks/portfolio/report.html`. `portfolio2` has no HTML report
   (it answers `403` as a directory and has no `index.html`), so this is the API root, not a
   report — stated in the header so nobody re-enables the workflow believing otherwise.
4. Side effect: one fewer scheduled writer with `cancel-in-progress: true`. The advisory
   census moves from `scheduled workflows: 341 / still cancel-in-progress: true -> 107` to
   `340 / 106` (measured by renaming the file back and running the same gate).

## Verification performed here

| check | command | result |
|---|---|---|
| workflow still structurally valid (so a re-enable is not blocked by syntax) | `actionlint 1.7.7 -shellcheck= -config-file .github/actionlint.yaml` on the retired body | **0 findings** (same actionlint version the `workflow-lint.yml` gate pins) |
| no cron fires at minute 0 | `python3 tools/gha_stagger_minute_zero.py --verify` | `0` |
| no dead `github.event.schedule` guards | `python3 scripts/schedule_guard_lint.py` | `419 workflows scanned, 0 dead` (was 420) |
| no new silent maskers | `python3 scripts/lint_workflow_masking.py` | `31 baselined, 0 NEW` |
| advisory scheduled-writer census | `python3 tools/gha_queue_scheduled_runs.py --verify` | `scheduled workflows: 340`, `still cancel-in-progress: true -> 106` (was `341` / `107`; gate is advisory and non-zero both before and after) |
| live workflow files no longer call the dead endpoint | `git grep exhaustive_sim -- .github/workflows` | only the `.disabled` copy matches |

**Not verifiable from here:** that GitHub's workflow list drops it and that no further red
weekly run appears. Both need a push, which is out of scope under the standing no-push
instruction; the filename is the mechanism and it is deterministic.

## Same dead surface — three *other* live workflows (not fixed here)

`findstocks/api/` being gone breaks more than the weekly sweep. These are live and scheduled:

| workflow | calls | schedule | failure handling |
|---|---|---|---|
| `daily-stock-refresh.yml` | `import_picks.php`, `fetch_prices.php`, `daily_refresh.php`, `get_report.php` + verifies `findstocks/portfolio/report.html` | `41 22 * * 1-5`, `41 14 * * 1-5` | every failure downgraded to `::warning::` / `continue-on-error` → **green run that refreshes nothing** |
| `track-quick-picks.yml` | `tracked_portfolios.php` (setup / refresh_all / list), `quick_picks.php` + verifies `findstocks/portfolio/quick-picks.html` | `57 23 * * 1-5`, `57 12 * * 0` | `curl` under `python3 -c` with `except:` → **green run that tracks nothing** |
| `alpha-engine-daily-picks.yml:289` | `daily_refresh.php` (cascade) | daily | `\|\| echo "::warning::…"` |

Those are a different remedy problem (the data those jobs refreshed has no live replacement
either), so they are filed as a follow-up card rather than folded into this one.

## Restore path, if the sweep is wanted again

1. Put the sweep in version control — either `findstocks/portfolio2/api/exhaustive_sim.php`
   (and deploy it) or run it inside the workflow against portfolio2 data.
2. Prove `batch 0` answers `ok:true` with `combos_ran > 0` before anything is scheduled.
3. Rename `.disabled` back to `.yml`, re-check the results URL, and only then re-enable a cron.
