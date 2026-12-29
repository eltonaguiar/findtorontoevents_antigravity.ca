# audit_dashboard/.htaccess now deploys to tdotevent.ca and torontoevent.net

Card: Home-249. Follow-up to PR #2883.

## What was broken

PR #2883 added a `<Files "pf_registry.json">` deny block to
`audit_dashboard/.htaccess`, but `.github/workflows/audit-dashboard.yml` only
uploaded that file inside `deploy_findtorontoevents()`. The other two deploy
functions never sent it, so the deny existed on one of three surfaces:

| URL | Before | After |
|---|---|---|
| https://findtorontoevents.ca/audit/data/pf_registry.json | 403 | 403 |
| https://tdotevent.ca/audit/data/pf_registry.json | **200 (leak)** | 403 after next deploy |
| https://torontoevent.net/audit/data/pf_registry.json | **200 (leak)** | 403 after next deploy |

Measured 2026-12-29. The Apache config also carries the payload cache-control,
so these two surfaces were missing that too (it comes from the same file).

## What changed

- `deploy_torontoevent_net()` uploads `audit_dashboard/.htaccess` to `/audit/.htaccess`
  (this function's root is `/`).
- `deploy_tdotevent_ca()` uploads it to `/tdotevent.ca/audit/.htaccess`
  (`SITE_ROOT` prefix, like findtorontoevents.ca).
- Both are wrapped in try/except printing a non-fatal error, matching the
  existing findtorontoevents.ca block.
- `tools/tests/test_audit_deploy_per_target.py` gains two tests: every deploy
  function uploads `.htaccess` to its own remote dir and keeps the upload
  non-fatal, and the deny block keeps both the mod_authz_core (`Require all
  denied`) and legacy (`Order allow,deny` / `Deny from all`) forms.

The deny block content in `audit_dashboard/.htaccess` is unchanged: `<Files>`
matches by basename at any depth, so a file in `/audit/` covers
`/audit/data/pf_registry.json`.

## Verification

- `python -m pytest tools/tests/test_audit_deploy_per_target.py tests/test_live_cache_header_guard.py -q` -> 36 passed
- `actionlint -shellcheck= .github/workflows/audit-dashboard.yml` -> exit 0
- `python -m pytest tests/test_workflow_lint_gate.py -q` -> 13 passed

Live confirmation needs a deploy run after merge; no merge in this task.

## Separate finding: run 52480527341 (2026-12-29T08:19Z)

The run's "Verify deploy freshness" failure for torontoevent.net
(`no generated_at in the first 7212 bytes`) was a repeat of the deploy step's
own surface read-back failure (`no generated_at in the first 256KB`, 4/4
attempts, 09:10:40-09:12:11). By 09:13:30 a manual fetch of
https://torontoevent.net/audit/data/dashboard_data.json returned
`generated_at 2026-12-29T09:00:51.007490+00:00` - the same payload the other two
sites served - so the payload did land; the read-back window saw a stale or
partial response (CDN/proxy cache, or the file mid-upload). This is transient,
not a deploy gap. Not changed in this PR.
