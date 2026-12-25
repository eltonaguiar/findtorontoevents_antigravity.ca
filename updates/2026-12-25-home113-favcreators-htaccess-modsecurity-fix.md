# Home-113: /favcreators/ 500 on torontoevent.net — removed mod_security2 stanza from live .htaccess

**Date:** 2026-12-25 03:48–03:50 UTC
**Branch:** `eltonaguiar/task-f4cc4d380ee0` (only), commits `95cfb46979`, `f53ae289d5`, `e04fa92a6e`
**Card:** Home-113 (moved to review)
**Workflow runs:** `51719576012` (fix + HTTP before/after), `51719772743` (read-only readback + HTTP re-check)

## What was broken

`/favcreators/` on torontoevent.net (GoDaddy) answered cPanel's 500 "server misconfigured"
page on every path (static `index.html`, `/Favcreators/`, `/favcreators/api/db_test.php`,
`/favcreators/api/status.php`). The live GoDaddy `/favcreators/.htaccess` (350 B) and the
50webs `/findtorontoevents.ca/favcreators/.htaccess` (350 B, mirrored onto GoDaddy by
`mirror-site.yml`) both contained:

```apache
# Disable ModSecurity - remove ALL rules
# Required for Google OAuth callback (URL-encoded params trigger WAF)
<IfModule mod_security2.c>
  SecRuleRemoveById 1-999999
</IfModule>
```

GoDaddy Apache rejects `SecRuleRemoveById` at directory level at config-merge time, so the
whole directory 500s. The file is not in the repo and no workflow writes it.

## What changed (live FTP only, nothing in the repo's site source)

Both live files:
1. Original saved as `.htaccess.bak-20261225` in the same directory (350 B, readback verified).
2. Only the 179 bytes from `# Disable ModSecurity - remove ALL rules` through `</IfModule>`
   were removed. The `mod_rewrite` `.git` deny block was kept.

Before (both hosts, 350 B, sha256 `467f0478bc9c8524806e735d17291bf6f3026ad140adbe75269005b9b211d4f4`):

```apache
# --- deny .git metadata (source/history disclosure) - added 2026-11-25 ---
<IfModule mod_rewrite.c>
  RewriteEngine On
  RewriteRule (^|/)\.git(/|$) - [F,L]
</IfModule>

# Disable ModSecurity - remove ALL rules
# Required for Google OAuth callback (URL-encoded params trigger WAF)
<IfModule mod_security2.c>
  SecRuleRemoveById 1-999999
</IfModule>
```

After (both hosts, 170 B, sha256 `652f27069d0119aa0681ad9ba0fd3ffb34d0a98ee897402ca8ff09840f0226b4`):

```apache
# --- deny .git metadata (source/history disclosure) - added 2026-11-25 ---
<IfModule mod_rewrite.c>
  RewriteEngine On
  RewriteRule (^|/)\.git(/|$) - [F,L]
</IfModule>
```

## Verification (GitHub-hosted ubuntu-latest runner)

Before (run 51719576012, 03:48:02Z):
- `https://torontoevent.net/favcreators/api/db_test.php` → 500, 10,914 B, `<title>500 Internal Server Error</title>`
- `https://torontoevent.net/favcreators/index.html` → 500, 10,909 B, same
- `https://torontoevent.net/Favcreators/` → 500, 10,899 B, same
- `https://torontoevent.net/favcreators/` → 500, 10,899 B, same
- `https://torontoevent.net/favcreators/api/status.php` → 500, 10,913 B, same
- `https://torontoevent.net/fc/api/status.php` (control) → 200, 120 B, `{"ok":true,"db":"connected",...}`

After (run 51719576012 at 03:48:14Z and read-only run 51719772743 at 03:49:45Z):
- `https://torontoevent.net/favcreators/api/db_test.php` → 200, 26 B, `{"ok":true,"php":"8.3.38"}`
- `https://torontoevent.net/favcreators/index.html` → 200, 10,126 B, `<title>FavCreators</title>`
- `https://torontoevent.net/Favcreators/` → 200, 10,225 B, `<title>FavCreators</title>`
- `https://torontoevent.net/favcreators/` → 200, 10,126 B, `<title>FavCreators</title>`
- `https://torontoevent.net/fc/api/status.php` (control) → 200, 120 B, `{"ok":true,"db":"connected",...}`
- `https://findtorontoevents.ca/favcreators/api/db_test.php` → 200, 26 B, `{"ok":true,"php":"5.2.17"}`
- `https://findtorontoevents.ca/fc/api/status.php` (control) → 200, 120 B, `{"ok":true,"db":"connected",...}`

FTP readback (run 51719772743): both files 170 B, `has_SecRuleRemoveById=False`,
`has_mod_security2=False`, backup `.htaccess.bak-20261225` present at 350 B.

Desktop (Windows) re-probe: `torontoevent.net:21` and `:443` TimeoutError at 10 s; every
`torontoevent.net` URL times out at 20 s (same as before the fix);
`findtorontoevents.ca:21/:443` OPEN 13–31 ms.

## Residual findings (not the 500, not touched)

- Backup is publicly readable: `https://torontoevent.net/favcreators/.htaccess.bak-20261225`
  returns 200 / 350 B (contains no secrets).
- `/favcreators/api/status.php` → 404: `status.php` is not in `deploy-fc-api-hotfix.yml`'s
  `/favcreators/api` upload list (only `/fc/api/status.php` is deployed).
- `/favcreators/docs/api/status.php` → 200 `{"ok":false,"db":"unknown","error":"Access denied..."}`
  (old duplicate docroot with stale DB config).
- GoDaddy `/favcreations/api/.htaccess` (764 B, LF) has the same text as repo
  `favcreators/docs/api/.htaccess` (781 B, CRLF), differing only in line endings.
  GoDaddy `/favcreators/docs/api/.htaccess` (618 B) is comments-only and stale vs the repo
  (781 B) — reported only, not deployed.

## Note on the temporary workflows

`.github/workflows/zz_tmp_home113_fix_htaccess.yml` and
`.github/workflows/zz_tmp_home113_verify.yml` exist only on the branch (never merged); they
are the exact scripts that produced the runs above.
