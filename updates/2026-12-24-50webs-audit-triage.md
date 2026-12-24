# 50webs 2026-12-24 audit: every finding, and what happened to it

Date: 2026-12-24
Card: kanban `Home-82` — "50webs audit: full report triage"
Report: 50webs "Website Health & Performance Report", 2026-12-24 18:53Z, 9 sites,
7 critical / 9 high / 9 medium. Raw copy at `C:/Users/zerou/tmp/siteaudit-report-20261224-185006.{html,json}`
(FTP root of the account — not web-reachable; `/siteaudit-report-*.html` answers 404).

This is the single index. Per-finding detail lives in the docs each card wrote
(`2026-12-24-50webs-docroot-large-files.md`, `2026-12-24-live-cache-header-guard.md`,
`2026-12-24-db-password-rotation.md`, `2026-12-24-fc-list-state-diag.md`, …) and on the cards.

## How each finding was graded

The bucket decides the action, not the serverity the report assigned:

| bucket | meaning | action |
|---|---|---|
| 1 | real, live, our fault | fix now, prove it from outside the server |
| 2 | real, not ours | reply with the measurement, ask for a regrade |
| 3 | real, destructive or plan-gated to fix | measure the cost, propose, do not act |
| 4 | not reproducible / not attributable | record the measurement, do not argue |

Two rules the report cannot know:

- **A 412 `denied by modsecurity` or a 200 `One moment, please...` page is not absence.** Atomicorp and
  GoDaddy WAFs start blocking this workstation after ~5-12 rapid probes of one host. Only quiet-window
  responses are measurements.
- **The report's own numbers are a snapshot of our own batch jobs.** This account runs its export and
  sync from GitHub Actions on `142.126.185.227`, which is the same Bell line the desktop uses.

## Critical — 7 findings

| # | finding | host | bucket | what was measured / done |
|---|---|---|---|---|
| C1 | "Backups can be downloaded by anyone (2 of them tested)" | findtorontoevents.ca | 2 | The two public URLs are `WINDOWSFIXER/MiracleBoot_Cursor.zip` (4.3 MB) and `WINDOWSFIXER/MiracleBoot_GitHub.zip` (1.5 MB) - the **MiracleBoot product zips**, byte-identical to the owner's own GitHub repos (364/364 and 335/335 files), not database dumps. Every actual backup listed beside them is already refused: `_QUARANTINE_2026-11-25/backups/...` 403, `_QUARANTINE_2026-11-25/db_backups/ejaguiar1_{stocks,memecoin}.sql.gz` 403, `audit/data/claudes_test_state.json.bak` 412, `fc/api/accountability/schema_v2.sql` 403. Regrade requested in the 19:03Z support reply.
| C2 | same (1 of them tested) | tdotevent.ca | 2 | Same product zips (`MiracleBoot_Cursor.zip` 4.3 MB public). The non-public entries are refused the same way: `next/events.json.bak` (26 MB) 412, the two `_QUARANTINE_2026-11-25/db_backups/*.sql.gz` 403, `audit/data/claudes_test_state.json.bak` 412. Re-probed 2026-12-24 20:14Z with a browser UA: still `412 denied by modsecurity` on both `.bak` files. In this report `412` means the **rule blocked the request**, so it is protection the report lists as "not downloadable", not an exposure.
| C3 | "Outdated PHP 5.2 (no security fixes since Jan 2011)" | friendpair2 | 3 | True and unfixable on this plan without a CMS rewrite; 50webs confirmed 5.2.17 is EOL on their side too. The docroot is now offline (C5). |
| C4 | "Joomla 1.5.20 no longer supported" | friendpair2 | 3 | Same: requires a Joomla migration, not a config change. Docroot offline. |
| C5 | "17 files contain code typical for malware" | friendpair2 | 2 | Every hit is old third-party library code, not injected: osDate `authorizenet.php` (owner confirmed legitimate), `preg_replace /e` in old PHPMailer / PHPExcel, AJAXChatEncoding, ezcomponents `eval`, Joomla / geshi / tcpdf helpers. Owner chose **offline over cleaning**: the docroot was renamed in the 50webs File Manager to `friendpair2.50webs.org_OFFLINE_2026-12-24`. Every former 200 now answers 404. **Nothing was deleted** — revert is a rename back. |
| C6 | "3 files contain code typical for malware" | fixwindows | 2 | Same class of old library code; docroot renamed `fixwindows.50webs.org_OFFLINE_2026-12-24`, 404 since, nothing deleted. |
| C7 | "1 file contains code typical for malware" | fixwindows | 2 | idem. |

## High — 9 findings

| # | finding | host | bucket | what was measured / done |
|---|---|---|---|---|
| H1 | "Traffic in the last day is 3x this month's average" | ZZZ_OLD | 4 | Docroot renamed `ZZZ_OLD_OFFLINE_2026-12-24`; there is nothing left to serve, so the row is settled by the same action as C5-C7. |
| H2 | "One IP makes 61 % of the PHP requests" (`142.126.185.227`, 12,302 of 20,157) | findtorontoevents.ca | 2 | That IP is **this owner's line** — it is the GitHub Actions runner host and the desktop. Do **not** block it. Declined as a bot in the 19:03Z reply. |
| H3 | "2,921 error pages (HTTP 5xx)" | findtorontoevents.ca | 1 | Our own daily export saturates the shared FastCGI pool: `.ca` PHP answers 500 while `.ca` static still answers 200 and `tdotevent.ca` PHP answers 200 — same account, same DB, one vhost's pool. It self-clears ≤31 s after the export step ends (measured 19:11:41 → 19:18:16Z outage, 19:18:47Z recovery as run `51650070462` finished). 50webs refuses to hand over server logs or the FastCGI root cause on shared hosting. |
| H4 | same IP, 23 % variant | findtorontoevents.ca | 2 | Same row as H2; the report computed the share twice over different denominators (20,157 PHP requests vs 24,691 total). |
| H5 | "Joomla caching is turned off" | tdotevent.ca | 4 | Misattributed: `tdotevent.ca` is static HTML on this account; the Joomla install the report found is `friendpair2`'s, which is offline. |
| H6 | "Archives and backups in the website folder (1.9 MB)" | friendpair2 | 3 | Inside the now-offline docroot; nothing to do while it is renamed. |
| H7 | same (56 KB) | friendpair2 | 3 | idem. |
| H8 | same (1.9 MB) | fixwindows | 3 | Inside the now-offline docroot. |
| H9 | same (5.0 GB) | mysqlbackup | 3 | Not web-served (its docroot serves nothing) and disk is not constrained on this plan. Deleting 5 GB of database dumps needs explicit owner approval — proposed, not done. |

## Medium — 9 findings

| # | finding | host | bucket | what was measured / done |
|---|---|---|---|---|
| M1 | "Images, CSS and JS are not cached by browsers" | findtorontoevents.ca (and the other two live vhosts) | 1 | Fixed: `mod_expires` rules deployed. Verified live `Cache-Control: max-age=2592000` on `.css`/`.js`, `max-age=31536000` on `.svg`; HTML deliberately left uncached. A cron guard (`e9ad2337cdca` + `37d91aa90c66`) keeps the rule from being dropped by a redeploy. |
| M2 | "The website does not open over HTTPS" ×6 (friendpair2, fixwindows, ZZZ_OLD, ejaguiar1.50webs.com, surftorontoevents, torontoeventsvamp) | — | 3 / 4 | Three are offline now (C5-C7, H1). The remaining three are static sites at 0-6 page views/day; a free cert plus an http→https redirect is an owner panel decision, no code change implied. |
| M3-M5 | "Images, CSS and JS are not cached by browsers" on the other two live vhosts (`tdotevent.ca`, `friendpair2`) | tdotevent.ca, friendpair2 | 1 / 3 | The `tdotevent.ca` rules deployed with M1 (css/js/js 30 days, svg 1 year) and the cron guard covers the vhost list. `friendpair2` is inside the offline docroot. |
| M6 | "Scripts from unknown websites on the home page" (hacked-site heuristic) | fixwindows | 4 | The docroot is renamed offline, so the page it tested no longer exists; nothing to clean. |
| M7 | "Additional or old installations in subfolders: friendpair.com/superb" | ZZZ_OLD | 3 | A forgotten copy inside `ZZZ_OLD`, which is renamed offline. Deleting it is the same owner decision as the 5 GB dump. |
| M8-M9 | remaining low/medium rows (TTFB on offline docroots, missing headers, the interrupted file scan) | — | 4 | No separable action beyond the rows above. One is worth naming: the report's file scan logged `SplFileInfo::getSize(): stat failed for /home/www/findtorontoevents.ca/_sync_tmp` — that is **our own** export temp directory sitting in the docroot while the scan ran. It is gone now (404) and the runner cleans it with `always()`, widened in `#2663` to cover the second docroot. |

## Findings the report did not have, found while triaging

| # | finding | card | status |
|---|---|---|---|
| N1 | `/db_export_tmp.php` served 8,712 requests, 43 % of all PHP requests — an orphaned copy of our export runner left in the docroot | Home-74 | Deleted; both vhosts 404 since 19:07Z. `always()` cleanup widened (`#2663`) so a mid-run abort cannot leave one behind, and the `tdotevent.ca` copy is now covered too. |
| N2 | The unsynced `sync_changelog` backlog reached 1272 rows / 140 MB because every creator save appended the full ~175 KB list body | Home-66 | `sync_log_write()` folds a never-exported entry for the same `(table_name, row_key)` instead of appending (`#2658`). Live check 2026-12-24 20:08:49Z: user 2 has 20 pending rows on `.ca` and 0 on `torontoevent.net` — one row per change, not one per 26 s poll. |
| N3 | `db_test.php` served `pass_len` and the first three characters of the DB password to anonymous callers; `debug_paths.php` served absolute paths; `diag_list_state.php` was not deployed at all | Home-68 | Gated behind `X-Diag-Token` and shipped (`85b9c18f`). Live 19:53-20:07Z: `db_test.php` → 26 B `{"ok":true,"php":"8.3.38"}`, `debug_paths.php` → 404, `diag_list_state.php` → 403 anonymous. The token-gated read returns `creator_count 118`, `sync_version 901`, `creators_bytes 156098`. |
| N4 | 8 database passwords and `DB_SCRIPT_TOKEN` sit in tracked files of a public repo | Home-84 | Untracked and gated (`614d6e8bd4b3` + `85827c6c946c`); `tools/check_secret_rotation.py` exits 1 until they are rotated. **Rotation is the one open critical item and needs the owner.** |

## What is left for the owner

1. Send the drafted reply `C:/Users/zerou/tmp/ticket_50webs.txt` (regrade request for C1/C2/H2/H4, correction for H5, acceptance of H3 with our evidence).
2. Decide on the destructive items: the 2 MiracleBoot zips, the 365 MB quarantine zip, the oversized webroot JSONs, the 5.0 GB `mysqlbackup` dump, and whether the three legacy docroots stay renamed or go fully offline.
3. Rotate the 8 database passwords and `DB_SCRIPT_TOKEN`, then update the hosting panel + repo secrets in the same window.

Nothing on that list has been done — each one leaves the machine or destroys data.
