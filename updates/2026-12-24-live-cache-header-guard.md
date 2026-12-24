# Live cache-header guard: pinning an FTP-only policy that no review can see

Card: Agent Kanban `Home-81` ("50webs audit: add Cache-Control to .ca and tdotevent.ca")

## What the review claimed

The 2026-12-24 50webs performance review graded `findtorontoevents.ca` **F (30)** and
`tdotevent.ca` **D (49)**: *"images, CSS and JS have no Cache-Control/Expires, so every visit
re-downloads them"* (242 GB/month and 9.5 GB/month). It supplied this block:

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

The finding was **correct**. Measured at 19:23:49Z that day:

```
GET /next/_next/static/chunks/cd9d6741b3ff3a25.css   (findtorontoevents.ca)
HTTP/1.1 200 OK
Content-Type: text/css
   ... no Cache-Control, no Expires
```

## What changed, and when

The block was applied over FTP by another agent at **19:29–19:30Z** (documented in
`updates/2026-12-24-fc-user2-list-truncation.md`, commit `bce5772a52cc`): `/findtorontoevents.ca/.htaccess`
and `/tdotevent.ca/.htaccess`, 2,866 B → 4,093 B each, after proving `mod_expires` was actually
loaded with a throwaway probe directory (without that, the block would be a silent no-op inside
`<IfModule>`).

My own measurements run 19:25–19:45Z **straddle that upload**, which is why an early reading
looked like the finding was stale: some asset URLs already had the header (served after the
upload), some did not. The correct reading is that the header appeared at 19:30Z, not that it was
always there. The `updates/` note first written for this card claimed the latter and has been
corrected in the same commit as this file.

Current live state, both vhosts, GET:

| URL | status / type | Cache-Control |
| --- | --- | --- |
| `/next/_next/static/chunks/cd9d6741b3ff3a25.css` | 200 text/css | `max-age=2592000` + `Expires` +30 d |
| `/next/_next/static/chunks/806bdb8e4a6a9b95.js` | 200 javascript | `max-age=2592000` |
| `/fc/assets/main-C7753Yxi.css`, `/friendtracker/styles.css` | 200 text/css | `max-age=2592000` |
| `/MOVIESHOWS/_next/static/media/*.woff2` | 200 font/woff2 | `max-age=31536000` |
| `/WINDOWSFIXER/miracle_boot_logo.png` | 200 image/png | `max-age=31536000` |
| `/fc/vite.svg` | 200 image/svg+xml | `max-age=31536000` |

Dynamic routes stay clean: `/`, `/index.html`, `/fc/`, `/audit/audit2.html`, `/next/events.json`
and the PHP endpoints `db_test.php`, `cineplex_showtimes.php`, `creator_news_creators.php` all
return 200 with **no** `Cache-Control`. The two endpoints that set it (`events_get_sources.php`,
`crypto_picks_api.php` → `public, max-age=300`) do so from PHP `header()`, and `/audit/` gets
`public, must-revalidate, max-age=300` from the committed `audit_dashboard/.htaccess` — intended
values, not accidents. Ten consecutive GETs of the css return **exactly one** `Cache-Control`
header each.

## Why a guard, not a second config change

Nothing about the live policy is reviewable:

- neither root `.htaccess` is tracked in git (`git ls-tree -r origin/main` has no root
  `.htaccess`);
- no workflow deploys it — `deploy-fte-index.yml` pushes `next/.htaccess`,
  `audit-dashboard.yml` pushes `audit/.htaccess`, `deploy-fc-api-hotfix.yml` pushes the `api/`
  ones, `ops-htaccess-audit.yml` is read-only;
- the local FTP login returns `530` from this host, so even the current state can only be
  inferred from what the origin serves;
- nothing in the repo declares `ExpiresByType` anywhere.

So the cache policy is a 4 KB file on shared hosting that no review, diff, revert or test can
reach. Two concrete ways it breaks with nothing in the repo noticing:

1. someone re-uploads the pre-change 2,866 B `.htaccess` (the archived `ops-htaccess-audit`
   shape: 73 lines, 16 `RewriteRule`, 14 `RedirectMatch`, no `mod_expires`), silently returning
   every asset to a full re-download;
2. someone pastes the review's block a second time on top of the existing one, producing **two**
   `Cache-Control` values on the same response — which several CDNs treat worse than a missing
   header.

## What was added

`tools/live_cache_header_guard.py` + `.github/workflows/live-cache-header-guard.yml`
(`48 */6 * * *`, dispatchable) + `tests/test_live_cache_header_guard.py`. It probes 34 URLs
(17 paths × 2 vhosts) in ~5 s and enforces:

1. every static asset carries a lifetime of at least 1 day — satisfied by `max-age`, a future
   `Expires`, or both, so all three emission shapes pass;
2. **exactly one** `Cache-Control` header (regression 2 above);
3. the content-type at an asset URL still matches (`text/css`, `image/png`, `font/woff2`, ...), so
   a 404 page or SPA shell served at an asset URL cannot inherit the asset's caching and pass;
4. HTML/JSON/debug-PHP routes carry no cacheable lifetime, and the deliberate 300 s routes stay at
   or under 300 s — so a future `text/html` addition to the block, the exact regression the
   applying agent's note warns about, turns the job red.

Fail-closed: any probe that cannot be measured (DNS, TLS, timeout, non-200 on a route that must
exist) exits 2 and fails the job under `cache-header-guard-could-not-evaluate`. Exit 1 means the
property was measured and violated. A green run is evidence, not a no-op.

`urllib` GET rather than HEAD on purpose: `curl -sI -o /dev/null -D -` intermittently returned a
HEAD reply with no `Cache-Control` while every GET had one, so a HEAD-only probe reports a phantom
outage.

## Verification

- `tests/test_live_cache_header_guard.py` — 21 offline tests, all pass. They pin the three shapes
  that count as cached (max-age, Expires-only, both), the duplicate-header finding, the
  content-type swap, the HTML/JSON cap logic, the 300 s PHP cap, and that an unmeasurable probe
  yields exit 2 rather than a pass.
- Live run against both vhosts: `verdict: property-holds (14 static, 20 dynamic)`, exit 0,
  matching the curl table above line for line.
- `python3 -m py_compile tools/live_cache_header_guard.py` clean;
  `validate_workflows.py . --summary` over 429 files → `RESULT: PASS`;
  `actionlint -no-color -shellcheck=` on the new workflow in a config-free directory → exit 0;
  `tools/gha_stagger_minute_zero.py --verify` → 0 crons that can fire at minute 0;
  `tools/gha_dead_endpoint_guard.py` → 429 workflows, 0 dead-surface references;
  `tests/test_action_pin_baseline.py` + `tests/test_lint_workflow_masking.py` → 11 pass.

The first scheduled run will be the `:48` cron; a `workflow_dispatch` from this host returns HTTP
403 because the local PAT's Actions quota is exhausted, which is why the guard was proven by a
local run against the live origin instead.
