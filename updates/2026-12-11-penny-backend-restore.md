# 2026-12-11 — penny-stock-picks has no backend on the web host (#2143 follow-up)

## What the run proved

`penny-stock-picks` run `48788075167` went **green for the first time since 2026-12-10**
(fix in #2143: quoted heredoc, `sys.exit(0)`, `PENNY_ADMIN_KEY or SM_ADMIN_KEY`). It
still produced no data:

```
picks: HTTP 404 - skipping (transient API issue)
No active picks to track
```

## Root cause

The workflow is fine; the endpoint does not exist on the host it calls.

```
https://findtorontoevents.ca/findstocks/portfolio2/api/penny_stock_picks.php?action=picks   -> 404
https://findtorontoevents.ca/findstocks/portfolio2/api/penny_stock_picks.php?action=track   -> 404
https://findtorontoevents.ca/findstocks/portfolio2/                                          -> 403
https://findtorontoevents.ca/findstocks/portfolio2/index.php                                -> 404
https://torontoevent.net/findstocks/portfolio2/                                              -> 200
https://torontoevent.net/findstocks/portfolio2/api/penny_stock_picks.php?action=picks        -> 500 (empty body)
```

`git ls-files '*penny_stock_picks*'` on `main` returned only `scripts/penny_stock_picks.py`.
The PHP backend, its page and its deployer were **not in this repository** — they survive
only in the `_FEB162026backup` and `_CLONED` archive repos. So every deploy workflow run
had nothing to upload, and the endpoint has been missing for months.

## Changed

Restored from `eltonaguiar/findtorontoevents_antigravity.ca_FEB162026backup`:

- `findstocks/portfolio2/api/penny_stock_picks.php` (28,386 B — actions `picks`,
  `history`, `performance`, `detail`, `store_picks`, `track`; creates `penny_picks` and
  `penny_picks_daily` with `CREATE TABLE IF NOT EXISTS`, so it is safe on first hit)
- `findstocks/portfolio2/penny-stocks.html` (108,312 B)
- `findstocks/portfolio2/stock-nav.js` (18,107 B)
- `tools/deploy_penny_picks.py` (3,091 B — FTP uploader targeting
  `/findtorontoevents.ca/findstocks/portfolio2/...`)

New `.github/workflows/deploy-penny-backend.yml`: `workflow_dispatch` plus a `push` to
those paths, using the repo's existing 50webs FTP secrets
(`FTP_HOST`, `FTP_USERNAME_50WEBS`, `FTP_PASSWORD_50WEBS` — the names
`deploy-findcryptopairs-ftp.yml` already uses). `actionlint` clean.

## Verification limits — stated plainly

- The workflow file passes `actionlint`; the PHP is byte-identical to the archived copy
  that was last served.
- **Not deployed yet**: this PR only lands the files and the deployer. The upload happens
  when the workflow runs on `main`. Until then the endpoint is still 404 and
  `penny-stock-picks` will keep logging `HTTP 404 - skipping` while staying green.
- The deployer overwrites in place with no remote backup step; the archived copies in
  `_FEB162026backup` are the rollback source.
- `torontoevent.net` serves the same path with a 500, so that host has a PHP fatal at
  that path independently of this change and is not touched here.
