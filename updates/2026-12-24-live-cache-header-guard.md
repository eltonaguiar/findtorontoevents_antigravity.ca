# 50webs caching finding: already satisfied live — pinned with a guard

Card: Agent Kanban `Home-81` ("50webs audit: add Cache-Control to .ca and tdotevent.ca")

## What was claimed

The 2026-12-24 50webs performance review graded `findtorontoevents.ca` **F (30)** and
`tdotevent.ca` **D (49)** with the finding *"images, CSS and JS have no Cache-Control/Expires,
so every visit re-downloads them"*, and supplied this block to paste into each vhost's
`.htaccess`:

```apache
<IfModule mod_expires.c>
ExpiresActive On
ExpiresByType image/jpeg "access plus 1 year"
ExpiresByType image/png "access plus 1 year"
ExpiresByType image/webp "access plus 1 year"
ExpiresByType image/svg+xml "access plus 1 year"
ExpiresByType text/css "access plus 1 month"
ExpiresByType application/javascript "access plus 1 month"
ExpiresByType font/woff2 "access plus 1 year"
</IfModule>
```

## What was measured (2026-12-24 19:25–19:45Z, `curl -s -D - -o /dev/null`)

Both vhosts already return the review's own recommended values, on the exact asset URLs the
review cited as evidence:

| URL | status / type | Cache-Control |
| --- | --- | --- |
| `/next/_next/static/chunks/cd9d6741b3ff3a25.css` | 200 text/css | `max-age=2592000` + `Expires` +30 d |
| `/next/_next/static/chunks/806bdb8e4a6a9b95.js` | 200 javascript | `max-age=2592000` |
| `/fc/assets/main-C7753Yxi.css`, `/friendtracker/styles.css` | 200 text/css | `max-age=2592000` |
| `/MOVIESHOWS/_next/static/media/*.woff2` | 200 font/woff2 | `max-age=31536000` |
| `/WINDOWSFIXER/miracle_boot_logo.png` | 200 image/png | `max-age=31536000` |
| `/fc/vite.svg` | 200 image/svg+xml | `max-age=31536000` |

Identical results on `tdotevent.ca`.

Nothing leaks onto dynamic routes: `/`, `/index.html`, `/fc/`, `/audit/audit2.html`,
`/next/events.json` and the PHP endpoints `db_test.php`, `cineplex_showtimes.php`,
`creator_news_creators.php` all return 200 with **no** `Cache-Control`. The two endpoints that
do set it (`events_get_sources.php`, `crypto_picks_api.php` → `public, max-age=300`) do so from
PHP `header()`, and `/audit/` gets `public, must-revalidate, max-age=300` from the committed
`audit_dashboard/.htaccess` — intended values, not accidents.

Ten consecutive GETs return **exactly one** `Cache-Control` header each, with byte-identical
header sets apart from `Date`/`Expires`.

## Why the report's block was NOT applied

- The live `/findtorontoevents.ca/.htaccess` is 2866 B / 73 lines with 16 `RewriteRule` and 14
  `RedirectMatch` entries (shape taken from `ops-htaccess-audit` run 45884314421) and contains
  no `mod_expires` and no `Header` directive. Nothing in this repo declares `ExpiresByType`
  either. The headers therefore come from **50webs' server-level config** for the box behind
  `162.210.101.36`, which we do not own and cannot review.
- Adding `ExpiresByType` on top of a config that already emits a lifetime produces a
  **second** `Cache-Control` value on the same response. Several CDNs treat a duplicated
  header more harshly than a missing one, so the paste would be a regression.
- The finding is still real on a different box: `friendpair2.50webs.org` (`162.210.101.53`)
  serves `/awesome.css`, `/mm_spa.css` and `/date/fancybox/.../*.js` with no `Cache-Control`.
  Same account, different server, no policy. That is `Home-78`'s legacy-site decision, not
  this card's.

## What was added instead

`tools/live_cache_header_guard.py` + `.github/workflows/live-cache-header-guard.yml`
(`48 */6 * * *`, dispatchable). It probes 34 URLs (17 paths × 2 vhosts) and enforces the
property the review actually wanted:

1. every static asset carries a lifetime of at least 1 day (`max-age` or a future `Expires`);
2. **exactly one** `Cache-Control` header — the two-emitter regression above;
3. HTML/JSON/debug-PHP routes carry no cacheable lifetime, and the deliberate 300 s routes
   stay at or under 300 s;
4. the static asset still has the content type it is supposed to have (`text/css`,
   `image/png`, ...), so a 404 page or SPA shell served at an asset URL cannot inherit the
   asset's caching and pass.

Fail-closed: any probe that cannot be measured (DNS, TLS, timeout, non-200 on a route that
must exist) exits 2 and fails the job under `cache-header-guard-could-not-evaluate`. Exit 1
means the property was measured and violated. A green run is therefore evidence, not a
no-op.

`urllib` GET rather than HEAD on purpose: `curl -sI -o /dev/null -D -` intermittently returned
a HEAD reply with no `Cache-Control` while every GET had one, so a HEAD-only probe reports a
phantom outage.

## Verification

- `tests/test_live_cache_header_guard.py` — 21 offline tests, all pass. They pin the three
  shapes that count as cached (max-age, Expires-only, both), the duplicate-header finding, the
  content-type swap, the HTML/JSON cap logic, the 300 s PHP cap, and that an unmeasurable
  probe yields exit 2 rather than a pass.
- Live run against both vhosts: `verdict: property-holds (14 static, 20 dynamic)`, exit 0,
  matching the curl measurements above file for file.
- `python3 -m py_compile tools/live_cache_header_guard.py` clean;
  `validate_workflows.py . --summary` over 429 files → `RESULT: PASS`;
  `actionlint -no-color -shellcheck=` on the new workflow in a config-free directory → exit 0;
  `tools/gha_stagger_minute_zero.py --verify` → 0 crons that can fire at minute 0;
  `tools/gha_dead_endpoint_guard.py` → 429 workflows, 0 dead-surface references;
  `tests/test_action_pin_baseline.py` + `tests/test_lint_workflow_masking.py` → 11 pass.

No live file was modified and no FTP credential was needed: the fix is the invariant, not
another header emitter.
