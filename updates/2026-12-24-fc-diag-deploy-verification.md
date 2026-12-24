# FC API hotfix: assert the shipped diag gate against the live hosts

**Date:** 2026-12-24
**Workflow:** `.github/workflows/deploy-fc-api-hotfix.yml`, step `Verify endpoints`
**Follows:** PR #2659 (`649a6fd8`), PR #2669 (`85b9c18f`)

## What was broken

The hotfix workflow uploaded `db_test.php`, `debug_paths.php` and `diag_list_state.php`
to all six served directories (3 hosts x `fc/api`, `favcreators/api`) but its
`Verify endpoints` step never looked at them. It only checked `status.php` and
`google_client_id.php`, so nothing in CI could tell a re-leaked `db_test.php` from a
properly gated one, and the token-gated diagnostic read was never exercised.

The gap was visible immediately after #2669 merged (run `51656484521`, 19:52Z): the
upload succeeded, and yet the run told us nothing about whether the gate it shipped
was actually what the hosts serve.

## What changed

`Verify endpoints` now declares `env: DIAG_TOKEN: ${{ secrets.DB_SCRIPT_TOKEN }}` and,
for every host x `fc/api`/`favcreators/api`:

1. **Control — `db_test.php` must answer `200` with `ok` true and no extra keys.**
   An unauthenticated caller must see exactly `{"ok", "php"}`. Any extra key
   (`user`, `database`, `pass_len`, `pass_first3`, `connect_err`) is a hard failure:
   the pre-gate file is live again.
2. **`debug_paths.php` must not be readable** — the probe accepts the host's
   own block (`403`), an absent file (`404`), or `412 denied by modsecurity`.
   A `200` (or `500` leaking a path trace) is a failure.
3. **`diag_list_state.php?user_id=2` must not be readable** without a token, then,
   *when this run's own `.env` carries `FC_DIAG_TOKEN`*, the same URL with
   `X-Diag-Token` must answer `200` JSON with `ok is True`, `site` equal to the host
   that served it and `user_id == 2`, and the step prints the list state
   (`creator_count`, `creators_bytes`, `sync_version`, `updated_at`, `email`,
   `queued_rows`). The token is never printed.

### The control decides, not the absence

Three of the four hosts' directories cannot currently answer a PHP request at all:

| directory | observed | why |
|---|---|---|
| `findtorontoevents.ca/fc/api`, `/favcreators/api` | `412 denied by modsecurity` | host WAF blocks `/fc/api/` PHP for the default client |
| `torontoevent.net/fc/api` | `200` HTML `One moment, please...` (GoDaddy interstitial) | bot challenge instead of PHP |
| `torontoevent.net/favcreators/api` | `500` | that docroot's PHP is not executing |

So "the gate cannot be seen from here" had to be distinguishable from "the gate is
wrong". The step therefore gates every assertion on the `db_test.php` control: if the
control does not return JSON with `ok`, the directory emits
`::warning title=Diagnostic unverifiable::...` naming the state it saw, and no assertion
is made there. Nothing is skipped silently — the warning is in the run log and the
job summary — but an infrastructure outage is not reported as a gate regression.

Hard failures only fire on evidence about the gate itself: a `db_test.php` with extra
keys, a `debug_paths.php` that answers `200`, or a `diag_list_state.php` that answers
`200` without a token, or a tokened read that returns the wrong shape.

## Verification

- `python -c "yaml.safe_load(...)"`: step keys `['name', 'env', 'run']`, `env` carries `DIAG_TOKEN`.
- Extracted heredoc compiles (`compile()`), extracted shell body passes `bash -n`.
- `actionlint -shellcheck= .github/workflows/deploy-fc-api-hotfix.yml` → rc 0
  (shellcheck is disabled only in this local check because the shellcheck binary is not
  installed on this Windows host; CI runs actionlint with shellcheck enabled).
- `python -m pytest tests/test_diag_endpoints_gated.py -q` → 8 passed (unchanged; the
  source-level gate assertions still hold).
- The new block was executed against a stub HTTP layer with six scenarios:

| scenario | result |
|---|---|
| all six dirs healthy, `.env` carries the token | 0 failures, six `diag …: user_id=2 creator_count=118 …` lines |
| today's live state (`.ca` 412 modsec, `.net` challenge page / 500) | 0 gate failures, six `Diagnostic unverifiable` warnings |
| `db_test.php` re-leaked (`user`, `pass_len`) | 6 failures, one per directory |
| `diag_list_state.php` answering `200` without a token | 6 failures |
| `.env` without `FC_DIAG_TOKEN` | 0 failures, six "tokened read is unprovable here" lines |
| tokened read answers for the wrong host / wrong site | failures naming the misreport, no misleading proof line |

## Residual

The tokened read itself is still unproven against a live host: no host currently serves
`/fc/api/` PHP to an unauthenticated client, and the secret is not available outside
GitHub Actions. The next deploy run executes the block with the real token; when a
host's `db_test.php` control answers, its printed `diag …: creator_count=…` line is the
proof the card asks for. Until then the diagnostic is verified only as "refuses every
anonymous caller".
