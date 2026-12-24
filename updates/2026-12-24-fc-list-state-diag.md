# FC list-state diagnostic + the deploy allowlist that never shipped the gate

Date: 2026-12-24
Cards: `Home-68` (diagnostic), and the live disclosure found while writing it.

## What was broken

### 1. No scriptable read of a user's list state on torontoevent.net

`/fc/api/get_my_creators.php` correctly refuses an unauthenticated request for another user's
list (403), and a `.ca` session cookie does not transfer to `torontoevent.net`. So there was no
way to answer "how many creators does user 2 actually have on the server, and at which
`sync_version`" — which is exactly the measurement the `Home-66` changelog backlog needs.

### 2. The gated copies of `db_test.php` / `debug_paths.php` were never on any host

`deploy-fc-api-hotfix.yml` uploads an **explicit filename list per remote directory**, not a glob.
`db_test.php` and `debug_paths.php` appear in no list. The gated versions merged for issue #2269 sat
on `main` and were never uploaded, so the pre-gate files stayed live.

Measured unauthenticated, 2026-12-24 19:12Z:

```
GET https://torontoevent.net/fc/api/db_test.php              (no headers)
{"php":"8.3.38","env_exists":true,"env_readable":true,"host":"localhost","user":"johndoe",
 "db":"ejaguiar1_favcreators","pass_len":21,"pass_first3":"mKF...","connect_err":null,"ok":true}

GET https://torontoevent.net/fc/api/db_test.php              X-Diag-Token: wrong
<same full payload — the token is not consulted>

GET https://torontoevent.net/fc/api/debug_paths.php          (no token)
200 {"paths":{"__FILE__":"/home/od9pbhr321dt/public_html/fc/api/debug_paths.php",
     "DOCUMENT_ROOT":"/home/od9pbhr321dt/public_html",...}}

GET https://tdotevent.ca/fc/api/db_test.php                  (no token)
200 {"php":"5.2.17","env_exists":true,"env_readable":true,"host":"localhost","user":...
```

DB user, database name, password length and the first three password characters are being served to
any caller, plus absolute server paths. The `.env` itself is still refused (403 on both hosts), so
this is disclosure of the probe's own output, not of the credentials file.

## What changed

### `favcreators/docs/api/diag_list_state.php` (new)

Token-gated, read-only. `X-Diag-Token` must equal `FC_DIAG_TOKEN` (server env, else sibling `.env`);
no token configured refuses every request; the length comparison is checked before `===`. 403 JSON
`{"error":"Forbidden"}` otherwise. `get_my_creators.php`'s own 403 is untouched.

Reports, for `?user_id=` (default 2):

| Field | Source |
|---|---|
| `creator_count` | `count(json_decode(user_lists.creators, true))` |
| `parse_error` | true when the stored body is not a JSON array — distinguishes "no creators" from "unreadable blob" |
| `creators_bytes` | `strlen(creators)` |
| `sync_version`, `updated_at` | the same row (`sync_version` probed via `SHOW COLUMNS` first, since the base schema ships without it and `save_creators.php` adds it) |
| `email` | `users.email` for that id |
| `changelog_unsynced_rows` / `_bytes` | `sync_changelog` rows for `row_key = 'user_id=<n>'` with `synced_to` empty — the `Home-66` backlog |
| `changelog_total_unsynced_*` | the same over every key, for context |
| `site` | `HTTP_HOST`, so a response proves which domain answered |

Credentials come from the existing `db_config.php` resolver rather than a second `.env` parser: it
already prefers the deployed `.env` over a stale server env var, accepts the `DB_*` aliases, and
unquotes/cleans the password the way every other endpoint does. PHP 5.2-safe (`findtorontoevents.ca`
is 5.2.17, so a 5.4 construct is an empty 500). `set_charset('utf8')`, not `utf8mb4` — the 5.2 host's
MySQL client rejects `utf8mb4` as an unknown charset. Verified with `php -l` and
`tools/php52_compat_lint.py` (0 findings).

### `.github/workflows/deploy-fc-api-hotfix.yml`

- `db_test.php`, `debug_paths.php`, `diag_list_state.php` added to **all six** served directories:
  `findtorontoevents.ca/fc/api`, `findtorontoevents.ca/favcreators/api`, `tdotevent.ca/fc/api`,
  `tdotevent.ca/favcreators/api`, `fc/api` (GoDaddy), `favcreators/api` (GoDaddy).
- `FC_DIAG_TOKEN` emitted into the generated `.env` from `secrets.DB_SCRIPT_TOKEN`, appended **after**
  `FC_API_ENV_EXTRAS` and skipped when that secret already carries an `FC_DIAG_TOKEN=` line — the
  endpoints take the first `.env` match, so an earlier line would shadow the owner's own value.
  Before this, `FC_DIAG_TOKEN` was in the generated `.env` only if it happened to be inside
  `FC_API_ENV_EXTRAS`, i.e. the gate's behaviour depended on an unverified secret.

`.github/workflows/deploy-fc-api-env-godaddy.yml` gets the same token line, so a manual `.env`
redeploy does not silently drop the gate again.

### `tests/test_diag_endpoints_gated.py`

Three tests added on top of the existing static contract:

- **every served api directory carries every diag file** — asserts the six directories and their
  three filenames are present in the workflow. This is the test that would have caught the live
  leak: the gated source was on `main` and the gate read green while the ungated file kept serving.
- the new endpoint's auth check precedes `new mysqli(`.
- the new endpoint reports `creator_count`, `sync_version`, `creators_bytes`, `email`, `site`, and a
  distinct `parse_error` rather than folding a bad blob into `0`.

## Verification

```
wsl php -l favcreators/docs/api/diag_list_state.php   → No syntax errors detected
python tools/php52_compat_lint.py …/diag_list_state.php → 1 file, 0 new findings (rc 0)
pytest tests/test_diag_endpoints_gated.py             → 8 passed
yaml.safe_load on both touched workflows              → OK
```

## Deployed-state follow-up, not done here

Merging this makes the next `deploy-fc-api-hotfix.yml` run (push to `main` under
`favcreators/docs/api/**`, or `workflow_dispatch`) overwrite the ungated live files. **No deploy and no
live request with the token was performed in this change.** Confirming the token end-to-end needs the
secret present and a run finished; if `DB_SCRIPT_TOKEN` is empty in the repo the endpoint 403s by
construction, which is the safe direction but leaves `Home-68` unproven live.

## Post-deploy verification (2026-12-24 19:53-20:07Z)

Merged as `85b9c18f`. The push-triggered `deploy-fc-api-hotfix.yml` run `51656484521` logged
`Uploaded .../db_test.php`, `.../debug_paths.php`, `.../diag_list_state.php` for
`findtorontoevents.ca/fc/api`, `findtorontoevents.ca/favcreators/api` and `tdotevent.ca/fc/api`
at 19:53:00Z. Measured after that timestamp, with `curl -o file -w '%{http_code} %{size_download}'`:

| URL | before | after |
|---|---|---|
| `findtorontoevents.ca/fc/api/db_test.php` | 200, 185 B, `pass_len` 21 + `pass_first3 "mKF..."` | 200, **26 B** `{"ok":true,"php":"8.3.38"}` |
| `findtorontoevents.ca/fc/api/debug_paths.php` | 200, 1,058 B of absolute paths | **404**, 21 B `{"error":"Not found"}` |
| `findtorontoevents.ca/fc/api/diag_list_state.php` | 200, 10,078 B SPA `index.html` | **403**, 21 B `{"error":"Forbidden"}` |
| `findtorontoevents.ca/favcreators/api/db_test.php` | 200, ungated payload | 200, 26 B `{"ok":true,"php":"5.2.17"}` |
| `findtorontoevents.ca/favcreators/api/debug_paths.php` | 200, absolute paths | 404, 21 B |
| `tdotevent.ca/fc/api/db_test.php` | 200, ungated payload | 200, 26 B `{"ok":true,"php":"5.2.17"}` |
| `tdotevent.ca/fc/api/diag_list_state.php` | 200, SPA HTML | 403, 21 B |
| `torontoevent.net/fc/api/db_test.php` | ungated | 200, 26 B `{"ok":true,"php":"8.3.38"}` |
| `torontoevent.net/fc/api/diag_list_state.php` | SPA HTML | 403, 21 B |

No body on any host now contains `pass_len`, `pass_first3` or `DOCUMENT_ROOT` (grepped per response).

Two caveats, recorded rather than papered over:

- **Run `51656484521` concluded `failure`** on its own post-deploy verification:
  `findtorontoevents.ca status.php HTTP 500` and `google_client_id.php no client_id`. Those ran at
  19:53:24Z, after the uploads at 19:53:00Z, and `.ca` PHP answered 500 on 12/12 probes
  19:55:39-19:57:55 before recovering at 19:59 - the FastCGI outage documented in
  `2026-12-24-db-sync-fastcgi-outage-wait.md`, not a deploy defect. `tdotevent.ca/fc/api/google_client_id.php`
  returns a `client_id` (200, 88 B), so the `.ca` half of that check is host state, not the workflow.
- **Repeated probing trips the WAF.** After ~20:00Z `findtorontoevents.ca` and `tdotevent.ca` begin
  answering `412 denied by modsecurity` and `torontoevent.net` answers 200 with a
  `One moment, please...` bot-challenge page (7,088-7,269 B HTML, no JSON). Those are not absence and
  not evidence; only the 19:53-19:59Z window and later quiet windows (e.g. 20:05:44Z
  `findtorontoevents.ca/fc/api/status.php` 200, 120 B `{"ok":true,"db":"connected",...}`) are measurable.

The token-authenticated read is now exercised by the `Diagnose synced user lists (read-only)` step in
`db-sync-bidirectional.yml` (`DIAG_USER_ID=2`), which prints the per-host creator count, byte size,
`sync_version`, pending changelog rows and `last_queued` into the job summary. Run `51658107615`
(20:04:04Z, `workflow_dispatch`, `dry_run=true`) reported
`findtorontoevents.ca user 2: creators=118 bytes=156098 row_sv=901 pending=20 last_queued=2026-12-24 19:48:09`
and `torontoevent.net user 2: creators=118 bytes=156098 row_sv=901 pending=0 last_queued=None`
- identical list bodies on both hosts, and the `.ca` pending backlog is the changelog coalesce working
as designed (one folded entry per row, not one per save).
