# Deny public access to /audit/data/pf_registry.json

**Date:** 2026-12-29
**Card:** Home-229 (Orca item 9)

## What was broken

`https://findtorontoevents.ca/audit/data/pf_registry.json` returned HTTP 200 with the
full ~19.9 MB registry. The file is a build input only: every consumer
(`alpha_engine/money_ready_verdict.py`, `alpha_engine/emitter_whitelist.py`,
`tools/build_pf_registry.py`, `alpha_engine/bootstrap_verified_edges.py`,
`alpha_engine/strategies/crypto_paper_pilot.py`) reads the repo copy from disk, and no
browser-side code fetches the URL.

## What changed

`audit_dashboard/.htaccess` (deployed to `/findtorontoevents.ca/audit/.htaccess` by
`deploy_findtorontoevents()` in `.github/workflows/audit-dashboard.yml`) gained a
`<Files "pf_registry.json">` block:

```apache
<Files "pf_registry.json">
    <IfModule mod_authz_core.c>
        Require all denied
    </IfModule>
    <IfModule !mod_authz_core.c>
        Order allow,deny
        Deny from all
    </IfModule>
</Files>
```

Both the Apache 2.4 (`mod_authz_core`) and legacy 2.2 forms are present because the
50webs host's active authz module is not verified from here; Apache only evaluates the
branch matching the loaded module. The repo copy of `audit_dashboard/data/pf_registry.json`
is untouched.

The cache-header guard (`tools/live_cache_header_guard.py`) probes `/audit/` and a fixed
list of static assets/endpoints; it does not fetch `pf_registry.json`, so it needed no
change.

## How verified

- No test pins the content of `audit_dashboard/.htaccess`; the htaccess-related tests
  (`tests/test_served_php_no_db_password.py`, `tests/test_2330_files_only_deploy.py`,
  `tests/test_db_sync_tmp_reaper.py`, `tests/test_ftp_deploys_on_hosted_runners.py`):
  60 passed, 4 skipped.
- `tests/test_live_cache_header_guard.py`: 21 passed.
- Live behavior (403 after deploy) can only be confirmed after `audit-dashboard.yml`
  uploads the file; not run from this branch.
