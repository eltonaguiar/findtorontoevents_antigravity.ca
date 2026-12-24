# FC list state: daily collection + absent-vs-present answer

Date: 2026-12-24. Follows `updates/2026-12-24-fc-diag-deploy-verification.md` and
`updates/2026-12-24-fc-list-state-diag.md`.

## What was broken

`diag_list_state.php` is the only scriptable way to ask a host "how many creators does
user 2 actually have, at which `sync_version`". It is asserted only by
`deploy-fc-api-hotfix.yml`, whose triggers are `push` on `favcreators/docs/api/**` and
`workflow_dispatch` — **no `schedule:`**. So the read only collects when someone happens
to deploy the API directory.

That is the wrong coupling. On 2026-12-24 `torontoevent.net` was unreachable from this
host and from the GitHub runner's path to `/fc/api/` for hours (source-IP blocking, not an
outage — see the measured table below). Every question about the served list state on
`.net` therefore had no instrument, and would have stayed that way until the next deploy.

## What changed

`.github/workflows/db-sync-bidirectional.yml` — one new step, `Read served FC list state
(token-gated, both hosts)`, at index 10, immediately after `Clean up temp scripts` and
before `Summary`. No new workflow: this job already runs on a daily cron
(`41 8 * * *`), already carries `DB_SCRIPT_TOKEN`, and already reaches both hosts'
`_sync_tmp`, so a step here is what makes the read collect itself.

- `if: always()` — a failed `.net` deploy or a stalled sync is exactly when the read
  matters most, so it must not be skipped by an earlier step's non-zero exit.
- Placement after cleanup keeps it out of the upload window.
- `cron: '41 8 * * *'` means the collection is now at most ~24 h stale, not
  "whenever someone deploys".

Behaviour, per `https://{site}/{docroot}/diag_list_state.php?user_id=2` for
`site in {findtorontoevents.ca, torontoevent.net, tdotevent.ca}` and
`docroot in {fc/api, favcreators/api}` (6 requests):

| response | handling |
|---|---|
| 200 JSON with `ok is True` | print the proof line, append it to `$GITHUB_STEP_SUMMARY` |
| 200 naming the wrong `site` or `user_id` | `::error title=FC list state misattributed::…` |
| non-200, non-JSON, or `ok` not true | `::warning title=FC list state uncollected::…` and continue |
| empty `DB_SCRIPT_TOKEN` | one warning, no requests, exit 0 |

Two deliberate non-decisions:

- **Uncollected is `::warning`, not a failure.** The job's purpose is the sync; an
  unreachable host must be visible but must not cancel the data work.
- **Misattribution is `::error`, not `exit 1`.** Same reason. Blocking a deploy already
  lives in `deploy-fc-api-hotfix.yml`, which does fail its run on a bad gate.
- The step ends with `collected N of 6 docroots; M misattributed` so a silently empty run
  is legible in the log rather than looking green.

`DB_SCRIPT_TOKEN` is read from the environment and sent as `X-Diag-Token`; it is never
printed, and the only proof emitted is the workflow step's own output.

## Verification

- `actionlint -shellcheck= .github/workflows/db-sync-bidirectional.yml` → rc 0.
  (Plain `actionlint <file>` hangs on this host, rc 124.)
- `yaml.safe_load` → 12 steps; new step at index 10, `if: always()`, env keys
  `['DB_SCRIPT_TOKEN', 'DIAG_USER_ID']`; heredoc `compile(body, 'step', 'exec')` OK, 66 lines.
- Repo workflow tests: `test_db_sync_verify_retry.py` 6 passed,
  `test_db_sync_apply_errors_gate.py` 6 passed, `test_db_sync_export_budget.py` 19 passed,
  `test_db_sync_import_failfast.py` 6 passed, `test_db_sync_ftp_credential_pairing.py`
  5 passed. (`tests/test_consistency_guards_workflow.py` has 4 pre-existing failures on
  this host — its temp `verdict.sh` is invoked through `C:\Windows\system32\bash.EXE` and
  is unreachable, rc 127. It fails identically with the change stashed.)
- 9 stub scenarios against the extracted step body, monkeypatching
  `urllib.request.urlopen` and `GITHUB_STEP_SUMMARY`, all pass: healthy (6 proofs, 6
  summary lines, rc 0) · today's live state (0 proofs, 6 warnings, rc 0) · misattributed
  site (1 error, 6 proofs) · wrong `user_id` (1 error) · token rejected 403 (6 warnings,
  rc 0) · 200 HTML challenge page (6 warnings, 0 proofs) · `{"ok":false}` (6 warnings) ·
  empty token (exactly 1 warning, rc 0) · mixed `.ca` collected + `.net` blocked (2
  proofs, 4 warnings).

## Absent vs present-but-untokened: the measured answer

Question asked of the reaper: can an **absent** PHP path be distinguished from a
**present-but-untokened** file — exact status, body, headers?

Yes — by **`X-Powered-By` and `Content-Type`, not by status**, and an absent path under a
docroot is **not a 404**: it is the SPA rewrite.

Measured 2026-12-24 from this host (WAF-blocked for the whole estate) and via neutral
egress `api.hackertarget.com/httpheaders/?q=<url>` (`-G --data-urlencode "q=$url"` is
mandatory; a pre-encoded URL in the query gives `curl: (3) URL rejected: Bad query`),
bodies via `api.allorigins.win/raw` and `r.jina.ai`.

### findtorontoevents.ca (50webs, PHP 5.2.17)

| probe | status | discriminating headers / body |
|---|---|---|
| `/fc/api/zzprobe9f31.php` (absent, bare) | `412` | `Apache`, `CL: 21`, `text/html; charset=iso-8859-1`, `denied by modsecurity` |
| `/fc/api/zzprobe9f31.php?probe=9f31` (absent, with query) | `200` | `text/html`, **no `X-Powered-By`**; body is the SPA `<!doctype html>…<title>FavCreators</title>` |
| `/fc/api/diag_list_state.php` (present, bare) | `412` | same WAF page |
| `/fc/api/diag_list_state.php?zz=1` (present, untokened) | `403` | **`X-Powered-By: PHP/5.2.17`**, `Content-Type: application/json`, body `{"error":"Forbidden"}` |
| `/fc/api/db_test.php?zz=1` | `200` | `X-Powered-By: PHP/5.2.17`, `application/json` |
| `/fc/api/nope9f31.txt` (absent, non-PHP) | `200` | `text/html`, `Last-Modified: Sun, 13 Dec 2026 03:50:58 GMT`, `ETag: "2598-6627bd53a27de-gzip"`, `CL: 2715` (same SPA) |
| `/zzprobe9f31.txt` (absent, **site root**) | `404` | `Apache`, `text/html; charset=utf-8` — a genuine 404 |

### torontoevent.net (GoDaddy, PHP 8.3.38)

| probe | status | discriminating headers / body |
|---|---|---|
| `/fc/api/zzprobe9f31.php` (absent, bare **and** with query) | `200` | `text/html`, **no `X-Powered-By`**, `Last-Modified: Sun, 13 Dec 2026 03:50:58 GMT`, `ETag: "4be028f-2598-6627bd5384c80-gzip"`, `CL: 2976` → SPA |
| `/fc/api/diag_list_state.php?user_id=2` (present, untokened) | `403` | **`X-Powered-By: PHP/8.3.38`**, `Cache-Control: no-store, no-cache, must-revalidate, max-age=0`, `Transfer-Encoding: chunked`, `application/json` |
| `/fc/api/db_test.php` and `?x=1` | `200` | `X-Powered-By: PHP/8.3.38`, `application/json` |
| `/fc/api/status.php` | `200` | `X-Powered-By: PHP/8.3.38`, `Access-Control-Allow-Origin: *` |
| `/fc/api/debug_paths.php` (bare and `?x=1`) | `404` | `X-Powered-By: PHP/8.3.38`, `application/json` — the script ran and refused |
| `/zzprobe9f31.txt` (absent, site root) | `404` | `Apache`, `CL: 1699`, `text/html` |
| `/favcreators/api/*` (any PHP) | `500` | `text/html` — pre-existing, unchanged |

### What this means for a probe

1. **`X-Powered-By` is the discriminator.** PHP executed ⟺ `X-Powered-By: PHP/5.2.17`
   (`.ca`) or `PHP/8.3.38` (`.net`). An absent path never carries it, on either host —
   the SPA fallback serves `index.html` with no such header.
2. **An absent PHP path is `200 text/html`, not `404`.** `favcreators/docs/.htaccess`
   rewrites every non-file, non-directory request to `/fc/index.html`. So status alone
   cannot tell an absent path (200 HTML) from a real PHP success (200 JSON) — but
   `Content-Type` can, and `X-Powered-By` confirms it.
3. **Probe with a query string on `.ca`.** A bare `.php` name gets `412 denied by
   modsecurity` regardless of whether the file exists, which hides both outcomes. Adding
   any query string gets the request through to origin (measured 3× identically:
   `db_test.php` `412` bare → `200` JSON with `?x=1`; `diag_list_state.php` `412` bare →
   `403` JSON with `?zz=1`). The rule's mechanism was not confirmed; the behaviour was.
4. **A `404` means the path is outside the rewrite**, e.g. `/fc/api/debug_paths.php` on
   `.net` (PHP ran, refused) or any absent file at the site root (no SPA there). A `404`
   is therefore evidence of "PHP ran and said no" *or* "no SPA here" — only the presence
   of `X-Powered-By` separates those.
5. **This host cannot answer the question at all.** From here every path on `.ca`,
   `tdotevent.ca` and `/audit/` returns identical `412 Precondition Failed`,
   `Server: Apache`, `CL: 21`, `text/html; charset=iso-8859-1`, body
   `denied by modsecurity`, no `X-Powered-By` — absent path, present path, untokened diag
   and directory index all collapse to one response. `.net` times out (HTTP `000`) after
   20 s. Any probe run from a blocked egress, comparing status codes only, will conclude
   "nothing distinguishable", which is a property of the egress, not of the host.

### `.net` is not down

It serves PHP 8.3.38 to a neutral egress — `db_test.php` returns `200 application/json`,
`diag_list_state.php` returns its gate's `403 {"error":"Forbidden"}`. The timeouts are
source-IP/route specific: this host and the runner's path to `/fc/api/` are blocked, while
`db-sync-bidirectional` run `51664264024` did reach `.net/_sync_tmp`
(`creators=119 bytes=156880 row_sv=904 pending=0`). Reporting `.net` as "all ports timing
out since ~20:23Z" is true only of those paths.
