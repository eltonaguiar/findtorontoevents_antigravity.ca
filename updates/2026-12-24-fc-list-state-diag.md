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

Re-run on the merged tree (`85b9c18f2c4c`), after `origin/main` was merged in and the fleet pin floor
fix `#2671` landed:

```
pytest tests/test_action_pin_baseline.py                              → 9 passed
pytest tests/test_diag_endpoints_gated.py tests/test_workflow_lint_gate.py → 21 passed
actionlint 1.7.7 -no-color -shellcheck= .github/workflows/*.yml (431 files) → rc 0, no output
```

## Deployed state, measured after merge

#2669 squash-merged as `85b9c18f2c4c` (2026-12-24T19:52:43Z); `deploy-fc-api-hotfix.yml` run
`51658321527` (push to `main`, 20:05Z) finished success and uploaded all three files.

`secrets.DB_SCRIPT_TOKEN` was present, so the gate is live rather than 403-by-construction.
`https://torontoevent.net/fc/api/diag_list_state.php?user_id=2` with `X-Diag-Token`, no cookie:

```json
{"ok":true,"site":"torontoevent.net","user_id":2,"database":"ejaguiar1_favcreators",
 "found":true,"creator_count":118,"parse_error":false,"creators_bytes":156098,
 "updated_at":"2026-12-24 12:48:08","sync_version":901,
 "email":"zerounderscore@gmail.com","changelog_unsynced_rows":40,
 "changelog_unsynced_bytes":7064520,"changelog_total_unsynced_rows":97,
 "changelog_total_unsynced_bytes":7073868}
```

No header and a wrong token both return `403 {"error":"Forbidden"}`.

The disclosure is closed on every served directory that answers: `db_test.php` without the token now
returns only `{"ok":true,"php":"…"}` — `user`, `db`, `pass_len` and `pass_first3` are gone —
`debug_paths.php` returns `404`, `diag_list_state.php` returns `403`.

### Host faults found while verifying (pre-existing, not from this change)

- **`torontoevent.net/favcreators/api` (GoDaddy) 500s on every path**, including `vite.svg` and the
  `/favcreators/` parent. The deploy step succeeded, so this is the host tree, not the upload. The
  three diag files are on that tree but unverifiable until it serves again.
  Twenty minutes later the whole host stopped answering from this IP: DNS still resolved to
  `132.148.176.163`, but TCP 443 and 80 both timed out at 20s on repeated tries, while
  `findtorontoevents.ca` and `tdotevent.ca` kept answering 200 from the same machine. An external
  proxy got Cloudflare `521` for the apex and `r.jina.ai` got a "One moment, please…" WAF challenge
  page, so this is not local DNS and not one blocked client — the origin behind that WAF is not
  serving. Every `torontoevent.net` result above was measured before that, at 20:05Z.
- **`tdotevent.ca/fc/api/diag_list_state.php` now returns `412 denied by modsecurity`** on 5/5 tries,
  ~6 minutes after the same URL returned 200 there. The WAF learned the URL; the sibling
  `tdotevent.ca/favcreators/api` path still returns the full payload, so the capability is intact.
- **`findtorontoevents.ca/fc/api` is intermittently 500 on PHP** (`mod_fcgid: error reading data from
  FastCGI server`) and intermittently `412` from modsecurity, while static files serve 200. This
  flakiness is also why deploy run `51656484521` attempt 1 failed `Verify endpoints` on two
  `status.php` / `google_client_id.php` checks; a re-run at 20:05 passed the same checks.
