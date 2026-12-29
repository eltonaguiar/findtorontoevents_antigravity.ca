# 50webs DB passwords: what is still live, and what this repo can fix itself

**Card:** Home-84 (audit of the 50webs MySQL passwords exposed in this public repository).
**Date:** 2026-12-24. **Owner action still outstanding:** rotation in the 50webs control panel —
nothing in this repository can do it (see *Why the rotation is panel-only*).

## What was broken

1. **The published passwords still authenticate, from any IP.** Ten of the ten
   `ejaguiar1_*` application accounts accepted their published `<service>1234560`
   value in a live `pymysql.connect` from this workstation (`142.126.185.227`) on
   2026-12-24. Every account is granted to `%`, so the remote-MySQL allowlist these
   values were assumed to hide behind does not apply to them:

   | account | `<svc>1234560` | account | `<svc>1234560` |
   | --- | --- | --- | --- |
   | `ejaguiar1_backtests` | live | `ejaguiar1_memecoin` | live |
   | `ejaguiar1_backups` | live | `ejaguiar1_news` | live |
   | `ejaguiar1_deals` | live | `ejaguiar1_sportsbet` | live |
   | `ejaguiar1_events` | live | `ejaguiar1_stocks` | live |
   | `ejaguiar1_favcreators` | live | `ejaguiar1_tvmoviestrailers` | live |

   Re-proved with the new probe on the same run:
   `DB_PASSWORD_CANDIDATES="[<stocks value>]" python tools/probe_db_password_liveness.py`
   → 1 of 10 probes authenticated, exit 1. The other nine rows read `dead` only because
   one candidate at a time is honest: the probe answers "is this value dead everywhere?",
   not "which value does each account use?".

   Also measured, same run: `ejaguiar1_movieshows` rejects the family value (`1045`) and
   `ejaguiar1_debuglog` rejects both `debuglog` and `<REDACTED-see-secret-rotation>` (`1045`) — the value
   published in the HTML (item 3) is dead.

2. **Two live credential files were committed, and the gate that exists to stop that was
   blind to their names.** `favcreators/docs/api/.env.events` and
   `favcreators/public/api/.env.events` (297 bytes each, addded in `a1f99c355562`,
   2026-12-17 "data: GHCOPILOT sealed prospective ledger") contain a full
   `EVENTS_MYSQL_*` block. `.gitignore` carried `.env` and `*.env`; `.env.events` matches
   neither. `tools/scan_credentials_git.py` enumerated `.env`,
   `.env.{local,prod,production}` — also no match — so the pre-commit hook, `--staged`
   and `--local` were all clean with a password committed in the tree.

3. **A password was published as page text.** `TORONTOEVENTS_ANTIGRAVITY/index.html:5624`
   carried `<!-- Debug logging: ... send events to ejaguiar1_debuglog -->`, served verbatim
   by `findtorontoevents.ca`, `tdotevent.ca` and `torontoevent.net`. (The value is the
   account name's own suffix; it authenticates for no account — item 1 — so this is a
   publication bug, not a usable credential.)

4. **Nothing paged the owner.** `docs/secret_rotation_registry.json` tracked exactly one
   credential (`GH_PAT`), so `.github/workflows/secret-rotation-check.yml` was green
   while ten live database passwords sat in the tree.

## What was changed

| File | Change |
| --- | --- |
| `tools/probe_db_password_liveness.py` (new) | The inverse of `tools/test_db_credentials.py`: fails when a *retired* password still works. Candidates arrive from an env var or stdin, never from the file (the repo is public); output names the account and verdict, and refers to a candidate only by 1-based index. Exit 0 all dead / 1 something live / 2 nothing conclusive — an unreachable account is exit 2, not green. Reuses `DBS` from `tools/test_db_credentials.py` so the repository has one list of the ten accounts. |
| `tools/scan_credentials_git.py` | `BAD_NAMES` rule for dotenv files widened from an enumeration to `^\.env(\.[a-z0-9_.-]+)?$`. `OK_NAME_RE` still exempts `.example/.sample/.template/.dist`, so `live-monitor/api/.env.example` stays committable. Verified against every tracked path: the widened rule flags exactly the two `.env.events` files, nothing else. |
| `.gitignore` | Added `.env.*` and `*.env.*` with `!` carve-outs for `.example/.template/.sample/.dist`, so the name rule and the scanner agree. |
| `docs/secret_rotation_registry.json` | New entry `DB_PASS_* (50webs MySQL: the ten ejaguiar1_* application accounts)`, `expiry 2026-12-17` (the last day a live value entered public git), `expiry_basis` marked EXPOSED rather than assumed, `owner eltonaguiar`, six `rotation_steps` including the panel step and the "prove the old values are dead" command. `updated_utc` bumped. |
| `TORONTOEVENTS_ANTIGRAVITY/index.html:5624` | Comment now reads `events are posted to fc/api/debug_log.php`; no account name, no value. |
| `favcreators/{docs,public}/api/.env.events` | `git rm --cached` — untracked, **still on disk**, so the deploy and the local PHP stack keep working. |
| `tests/test_probe_db_password_liveness.py` (new, 9 cases) | Pins the polarity: live → exit 1, dead → 0, unreachable → 2, one live among unknowns still 1, `1045` only is "dead", candidate parsing, no-candidates → 2 without opening a connection, artifact carries no value, and the tool file itself contains no `1234560` literal. |
| `tests/test_scan_credentials_env_variants.py` (new, 4 cases) | Pins the widened name rule in both directions and that a password value inside a dotenv file is still caught by content. |

## Why the rotation is panel-only

`SHOW GRANTS` for a live account: `GRANT USAGE ON *.*` plus `GRANT ALL PRIVILEGES ON
'ejaguiar1_<svc>'.*`. No global `CREATE USER` / `ALTER USER`; reading `mysql.user`
returns errno **1142** ("SELECT command denied"). A password change has to happen in the
50webs hosting control panel, then be pushed to GitHub Actions secrets
(`DB_PASSWORDS_JSON`, the per-DB `DB_PASS_*` / `MYSQL_PASS_*`) and to the host env files
the FTP deploy reads. That is the owner's step 1-3 in the registry entry.

Live evidence that the web tier and the published value had already diverged:
`https://findtorontoevents.ca/fc/api/db_test.php` returns
`{"user":"ejaguiar1_favcreators","pass_len":18,"pass_first3":"fav...","ok":true}` — the site
connects from `localhost` with an 18-character value, while the published 11-character one
was still live for the same account from any IP. So the public pages never broke, which is
exactly why the exposure went unnoticed.

## How it was verified

Run on 2026-12-24, after the last edit:

- `python tools/probe_db_password_liveness.py --self-test` → 0 failures.
- `python tests/test_probe_db_password_liveness.py` → **9/9** cases passed.
- `python tests/test_scan_credentials_env_variants.py` → **4/4** cases passed.
- `python tests/test_scan_credentials_utf8.py` → exit 0 (the scanner's existing test still green).
- `python tests/test_check_secret_rotation.py` → **9/9** cases passed. The replay case runs
  `--today 2026-12-08`, before the new entry's expiry, so it stays green; the real-registry
  shape case only requires `GH_PAT` to be present and owned.
- `python tools/check_secret_rotation.py` → **exit 1**, `DB_PASS_*` reported `expired`,
  `-7 days left`, owner `eltonaguiar`. That is the intended new state: the daily
  `secret-rotation-check.yml` fire now opens the sticky `[security]` issue.
- Live probe against `mysql.50webs.com` with the `DB_PASS_STOCKS` value →
  1 of 10 authenticated (`ejaguiar1_stocks@%`), exit 1, no value in output.
- `git check-ignore -v --no-index favcreators/docs/api/.env.events` → matched
  `.gitignore:80 *.env.*`; `.env.example`, `live-monitor/api/.env.example`,
  `x/.env.template` → not ignored (still committable).
- Widened `bad_path()` over `git ls-files` → exactly 2 hits, both the files untracked above.

## What is still open (owner)

1. Rotate all ten account passwords in the 50webs panel; update the GHA secrets and the
   host env files; then `DB_PASSWORD_CANDIDATES='[...]' python tools/probe_db_password_liveness.py`
   must exit 0 and set `confirmed_at` in the registry entry.
2. `TORONTOEVENTS_ANTIGRAVITY/index.html` is deployed by FTP — the public pages keep
   serving the old comment until the next deploy of that file.
3. `favcreators/docs/api/events_db_config.php:73` still carries a hardcoded fallback
   password (`'event123'`, dead per the probe) and eight tracked PHP files under
   `findcryptopairs/`, `findforex2/`, `findmutualfunds2/`, `findstocks/` carry
   `$password = 'stocks'`-style literals. Out of scope for this card, unchanged here:
   they are dead values, but they are the same pattern and deserve the same treatment.
4. History: the values remain in ~371k commits. Rewriting history is an owner decision,
   not a CI action (prior art: `updates/2026-12-08-remove-committed-credentials.md`).
5. `gh` is unauthenticated on this host, so no secret was set and no workflow dispatched
   from here; the registry entry is the handoff that survives this session.
