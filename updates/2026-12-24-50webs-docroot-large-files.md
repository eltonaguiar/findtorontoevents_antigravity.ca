# Docroot dead weight: four families of oversized, un-served files

Date: 2026-12-24
Card: kanban `Home-77` — "Oversized files in findtorontoevents.ca docroots"

## What was measured

Raw `Content-Length` from a clean vantage (`curl -A 'Mozilla/5.0 Chrome/131.0'`,
run from the Windows temp dir). Sizes are the served bytes, not disk usage, so
they match what a visitor actually pays for.

| path | host | HTTP | bytes | Last-Modified |
|---|---|---|---|---|
| `/riseoftheclaw/data/rf_model.pkl` | findtorontoevents.ca | 200 | 6,661,081 | 2026-12-24 19:26 |
| `/riseoftheclaw/data/rf_model.pkl` | torontoevent.net | 200 | 6,568,281 | 2026-12-24 19:28 |
| `/riseoftheclaw/data/rf_model.pkl` | tdotevent.ca | 200 | 24,917,401 | 2026-12-24 18:30 |
| `/audit/data/dashboard_data.snapshot-2026-12-03.json` | torontoevent.net | 200 | 27,259,962 | 2026-12-10 |
| `/audit/data/dashboard_data.snapshot-2026-12-03.json` | tdotevent.ca | 200 | 27,259,962 | 2026-12-10 |
| `/audit_dashboard/data/dashboard_data.json` | findtorontoevents.ca | 200 | 13,066,569 | **2026-10-17** |
| `/audit_dashboard/data/claudes_test_state.json` | torontoevent.net | 200 | **3** | — |
| `/audit_dashboard/data/claudes_test_dashboard.json` | tdotevent.ca | 200 | **47** | — |
| `/_QUARANTINE_2026-11-25/…` | torontoevent.net / tdotevent.ca | 403 | 13 / 540 | — |
| `/audit/data/claudes_test_dashboard.json` | findtorontoevents.ca | 200 | 1,090,388 | — |
| `/audit/data/claudes_test_state.json` | findtorontoevents.ca | 200 | 2,883,852 | — |

Two of those rows are the finding, not the noise:

- `/audit_dashboard/data/dashboard_data.json` was **68 days stale**. The tree
  was a byte-duplicate of `/audit/`, but its pages fetched `data/...`
  **relatively**, so they resolved to `/audit_dashboard/data/` — which nothing
  had refreshed since October.
- `torontoevent.net/audit_dashboard/data/claudes_test_state.json` served **3
  bytes** and `tdotevent.ca/.../claudes_test_dashboard.json` served **47**. An
  interrupted upload had truncated them; the pages that read them parsed
  nothing and rendered empty state.

Every page `/audit_dashboard/` served also exists under `/audit/` with fresh
data, so the duplicate delivered no unique content — only a wrong generation of
it. GitHub Pages answers **404** for both `/audit/` and `/audit_dashboard/`, so
the `eltonaguiar.github.io/...` links in `updates/index.html` were already dead;
they are historical changelog entries and were left alone.

## Decisions (owner-approved, each asked before acting)

| Target | Decision | Why |
|---|---|---|
| `riseoftheclaw/data/rf_model.pkl` | **stop publishing + delete remote** | Zero HTTP consumers: `rg '\.pkl'` over shipped pages finds nothing. It reached the docroots only because each deploy did `cp -r KIMI_RISEOFTHECLAW/data/*` then uploaded a directory glob. `KIMI_RISEOFTHECLAW/data/rf_model.pkl` is gitignored (`.gitignore:286`) and absent at HEAD. The 24.9 MB `tdotevent.ca` copy is legacy: no workflow publishes `riseoftheclaw/` there. |
| `audit/data/dashboard_data.snapshot-2026-12-03.json` | **delete** (both hosts + the tracked copy) | A frozen dated backup re-sent to two hosts on every run by a bare `*.json` glob — 81.8 MB per run for a file dated 2026-12-03. No tracked producer writes a `dashboard_data.snapshot-*` file, so the deleted copy cannot be regenerated; the blob remains at `subq/ml-scan-2026-12-03`. `trading_scan/pod_b_rerun.py` and `trading_scan/pod_b_forward_paper.py` both defaulted to the removed path — `pod_b_rerun.py` now fails with the `git show` recipe instead of a bare `FileNotFoundError`, and `pod_b_forward_paper.py` already had `--snapshot-git` plus an existence check. Neither script runs from CI. |
| `/_QUARANTINE_2026-11-25/` | **HELD — not deleted** | Owner decision (kanban Home-77): keep every file. It is listed by `plan` for the size record and marked `held`, so `delete-script` never emits an `rm` for it and the workflow's Delete step refuses to run if one appears. Removing it is an owner decision plus a code edit, not a `confirm` flag. |
| `audit_dashboard/` (remote) | **retire → 301 + meta-refresh to `/audit/`** | See the two truncation rows above. Replaced by a redirect rather than a bare 404 so deep links and bookmarks still land. |
| `/audit/data/dashboard_payload.json` | **keep** | Fetched by `audit_dashboard/summary.html:413` and `funds.html:1500-1502`; 29.9 MB → 1.27 MB over the wire via `audit_dashboard/.htaccess` deflate. |
| `/audit/data/dashboard_data.json` | **keep** | The primary payload (`index.html:951`, `template.html:3438-3470`, `dashboard_freshness.js:114`). |
| `/audit/data/pf_registry.json` | **keep** | No HTTP fetcher, but it is the canonical policy-clean-net per-class view cited by the money-goal banner, so the numbers stay auditable against a served artifact. 470 KB gzipped. |

## What changed in the deploy paths (this is what stops the recurrence)

Deleting a remote file without fixing its writer just moves the problem to the
next cron tick.

- `.github/workflows/deploy-riseoftheclaw.yml` — dropped the dead
  `git add KIMI_RISEOFTHECLAW/data/rf_model.pkl`, and the Pages staging dir now
  runs `find _site/riseoftheclaw/data -name '*.pkl' -delete` after the `cp -r`,
  so the model cannot enter the artifact either. Its Portfolio Challenge staging
  also stopped writing `_site/audit_dashboard/` and stages those five pages into
  `_site/audit/` instead, so the GH Pages artifact cannot re-create the mirror.
- The three FTP riseoftheclaw staging sites (`torontoevent-deploy-riseoftheclaw.yml`,
  `backtest-and-deploy.yml`, `torontoevent-backtest-and-deploy.yml`) do the same
  `find … -name '*.pkl' -delete` on `deploy_riseoftheclaw/riseoftheclaw/data`
  before the directory upload.
- `.github/workflows/audit-dashboard.yml` — all three `_snap` blocks (one per
  host) removed; the snapshot file is `git rm`'d. No writer of a
  `dashboard_data.snapshot-*` file is left anywhere in the repo — three scripts
  still *name* the path (`trading_scan/pod_b_rerun.py`,
  `trading_scan/pod_b_forward_paper.py`, `tools/fetch_audit_dashboard_snapshot.py`)
  and the retire tool lists the two remote copies, but none of them produces it.
  `pod_b_rerun.py` now refuses with the `git show` recipe instead of a raw
  `FileNotFoundError`; `pod_b_forward_paper.py` already had `--snapshot-git`
  and an existence check.
- `tools/deploy_to_ftp.py::deploy_audit_dashboard` — the five
  `for prefix in ("audit", "audit_dashboard")` loops collapsed to `/audit/`
  only, so the retired mirror cannot be re-created by the audit-only deploy.
- `.github/workflows/deploy-competition-to-site.yml` — the diff-gate sentinel,
  both lftp blocks (50webs and tdotevent) and the concurrency comment now point
  at `/audit/`; the `BLUEPRINT.md` / `LEARNINGS.md` puts are gone (those two
  were linked to GitHub blobs, not to the served copies). The `#2641` self-match
  `paths` entry is untouched — dropping it would make an edit to this file unable
  to trigger it, which `tests/test_workflow_self_match.py` pins.
- `mirror-site.yml` and `docroot-retire.yml` both declare
  `concurrency: group: mirror-site`, so both carry `queue: max`: with the default
  (`single`) each member holds one pending run and a newer trigger cancels the
  other's, which is the silent-skip failure
  `tests/test_concurrency_queue_policy.py` pins.
- `mirror-site.yml` — `--exclude='^audit_dashboard/'`, `--exclude='^_QUARANTINE_'`,
  `--exclude-glob=*.pkl`, `--exclude-glob=dashboard_data.snapshot-*` on the
  download mirror and both reverse mirrors. Without this the 6-hourly full-site
  mirror re-uploads the tree and the 3 B / 47 B stubs come back.
- `audit_dashboard/index.html` + `template.html:4067` — the
  `super_signals` link target moved from `/audit_dashboard/index.html` to
  `/audit/index.html`; `research_sidecars.html` canonical + back-link likewise;
  `updates/index.html:6852` no longer advertises the second live path.

## The remover: `tools/ftp_docroot_retire.py` + `docroot-retire.yml`

Local FTP from this host is dead (530 on every 50webs vhost), so the deletes run
in CI. The target table is data in the tool, not shell in the workflow, so `--plan`
can be reviewed and asserted with no credentials and no network.

`.github/workflows/docroot-retire.yml` is `workflow_dispatch`-only, `gx10` pool,
`confirm` defaulting to `"false"`. False = plan + live `ls`/`find -l` of every
target. True = delete, store the redirect, then re-list and fail on any survivor.
It shares the `mirror-site` concurrency group so a 6-hourly mirror cannot run
mid-purge.

Design points that matter, each exercised below:

- **Idempotent deletes.** `rm -f` / `rm -r -f` tolerate a missing path, and
  `set cmd:fail-exit no` keeps one already-gone target from aborting the rest.
  This is not about the owner-held tree: 50webs answers 403 for any path it will
  not serve, so a 403 was never evidence either way.
- **One target family is owner-held.** `_QUARANTINE_2026-11-25/` carries
  `held=True` in the `Op` table: `plan` prints it with a `HELD` mark, and
  `delete-script` / `verify-script` skip it, so no delete line can name it.
  The workflow asserts the same property on the generated script before running it.
- **`audit_dashboard/` is a `dump`, not a `tree`.** The redirect needs the
  directory to exist again, so "the directory is gone" is the wrong post-condition.
  The check instead probes the seven artifacts that used to be served there
  (`data/dashboard_data.json`, `data/dashboard_payload.json`,
  `data/claudes_test_state.json`, `data/pf_registry.json`, `claudes_test.html`,
  `funds.html`, `BLUEPRINT.md`) and fails if any survived.
- **Fail-closed verification, path-anchored.** Every lftp command in the scripts
  is absolute and there is **no `cd`** anywhere: a failed `cd` would leave the
  session at the FTP root, where a relative `rm -r -f audit_dashboard` deletes a
  different tree than the one verified.
- **No markers, no shell escape.** The verify script emits only `ls -l <abs>`
  (plus `find -l 2 <abs>` for the two trees). lftp names the object in *both*
  outcomes — `-rw-r--r-- … /path` when it exists, `ls: Access failed: … (/path)`
  when it does not — so a command that ran always leaves a path-bearing line.
  A path that appears **neither** as a record nor as an error means the session
  never reached it, which exits **3** (*absence unproven*), distinct from **1**
  for a real survivor and **0** for clean. This replaced an earlier design that
  used `echo "@@ …"` separators; lftp `-f` scripts have no `!` escape, so those
  markers never printed.
- **One check vocabulary for both kinds of target.** Redirect files must be
  *present*; everything else must be *absent*; the same parsed `ls -l` /
  `find -l` output decides both. Record matching requires the path to *end* the
  line (or contain `<path>/`), so a sibling whose name ends the same way cannot
  satisfy the check.

## How it was verified

Tool, no network (`python tools/ftp_docroot_retire.py …`):

| Command | Expected | Result |
|---|---|---|
| `plan` | 3 scopes, 13 rows (2 HELD), ~190.7 MB deletable | matches |
| `groups` | `50webs\tfindtorontoevents.ca`, `godaddy\t`, `50webs\ttdotevent.ca` | matches |
| `delete-script --scope 50webs --root findtorontoevents.ca` | `rm -f …rf_model.pkl`, `rm -r -f audit_dashboard` — and **no** `_QUARANTINE_` line | matches |
| `verify-script --scope godaddy` | 11 `ls -l` (2 files, 7 probes, 2 redirects), no `find` (the tree is held) | matches |
| `verify-script --scope 50webs --root findtorontoevents.ca` | 10 `ls -l` (1 file, 7 probes, 2 redirects), no `find` (the tree is held) | matches |
| `verify-script --scope 50webs --root tdotevent.ca` | 2 `ls -l`, no `find` (that root has no tree target) | matches |
| `redirect --host torontoevent.net` | both files, host substituted | matches |

`check`, on synthetic `lftp` logs in real lftp's output shape
(`Access failed: … (/path)`), across all three scope/root pairs:

| Case | Expected | Result |
|---|---|---|
| everything gone, redirects present | rc=0 | rc=0 ×3 |
| `rf_model.pkl` survived | rc=1 | rc=1 ×3 |
| `_QUARANTINE_2026-11-25/` present (`find` lists a child) | rc=0 (held: never verified, never deleted) | rc=0 ×2 |
| one redirect missing | rc=1 | rc=1 ×2 |
| `data/dashboard_data.json`, `BLUEPRINT.md` or `funds.html` survived under `audit_dashboard/` | rc=1 naming the artifact | rc=1 each |
| log truncated mid-session / empty log | rc=3 | rc=3 |
| a decoy record for `/other/riseoftheclaw/data/rf_model.pkl` | rc=0 (does not count as the target) | rc=0 |

End-to-end harness (throwaway, not committed): the three workflow `run:` bodies
executed with a fake `lftp` backed by a real tree seeded with all four families
on all three roots plus `/audit/index.html` and `/audit/data/dashboard_data.json`,
which must survive.

| Case | Expected | Result |
|---|---|---|
| A happy path, `confirm=true` | verify rc=0; 13 targets gone; both redirects per host; `/audit/` untouched on all 3 roots; GoDaddy gets the `.net` variant, 50webs the `.ca` | rc=0, 13 `ok`, all post-state assertions pass |
| B `audit_dashboard/` unremovable | verify rc=1 naming the survivors | rc=1, lists all 7 artifacts |
| C redirect `put` rejected | delete rc=1 with `::error::…`, verify rc=1 `redirect missing` | rc=1 / rc=1 |
| D `python3` cannot run | every step rc=2, `::error::expected 3 scope/root pairs, got 0` | rc=2 on live, delete, verify |
| E re-run over a retired tree | verify rc=0 | rc=0 |
| F verify log truncated | `check` rc=3 | rc=3 |

Static checks on the final tree: `ast.parse` clean on `tools/ftp_docroot_retire.py`
and `tools/deploy_to_ftp.py`; `yaml.safe_load` clean on `audit-dashboard.yml`,
`deploy-competition-to-site.yml`, `deploy-riseoftheclaw.yml`,
`torontoevent-deploy-riseoftheclaw.yml`, `backtest-and-deploy.yml`,
`torontoevent-backtest-and-deploy.yml`, `mirror-site.yml` and `docroot-retire.yml`
(`on:` read as `doc.get(True) or doc.get("on")`); CRLF parity asserted on every
edited file (`grep -c $'\r'` == `wc -l`); the `find … -name '*.pkl' -delete`
line run against a throwaway staging dir with one `.pkl` and three siblings —
only the `.pkl` disappeared, including a `*.pkl` one level up outside the
targeted subdirectory.

## Status

Everything above is committed to `main`; the removals have **not** run.
`docroot-retire.yml` must be dispatched by the owner with `confirm=true` (run it
once with the default `confirm=false` first — it prints the live sizes). Nothing
has been deleted. The 412 responses `findtorontoevents.ca` gives this Windows
host are a WAF challenge, neither presence nor absence, so the real inventory has
to come from the gx10 runner.
