# db-sync: a firewall 403 was read as a token mismatch

The shared host's mod_security answers **two different things with the same code 403**:

| Who answers | Body |
|---|---|
| `scripts/db_export_runner.php`, wrong token | `403` + JSON `{"error":"Forbidden"}` |
| mod_security, refused on request rate | `403` + `<!DOCTYPE html><p>denied by modsecurity` |

Measured 2026-12-24 at 20:32:48Z, on a one-database probe run under the self-hosted
runner: `ejaguiar1_news: table list failed: HTTP Error 403: Forbidden <- <!DOCTYPE
html><p>denied by modsecurity`. Nothing in the repo workflow produced that status file
(`{"total": 1}` is not a shape any of the five checkouts on the runner writes - all use
`total: len(databases)`, 8 names), so the probe was ad-hoc. That does not matter: it
proves the firewall uses 403 as well as 412, and both code paths that read 403 assumed it
could only be the token check.

## What was wrong

1. **Export step, `_refusal_code`.** `REFUSAL_CODES` is `(412, 429, 500, 502, 503, 504)`.
   A 403 returned 0 = "this table's own contract fault". The table was therefore dropped
   from `retryable` and recorded as a dead table; on the table **list** the ladder broke on
   its first rung. Exactly the shape the 412 fix (#2692) removed, still open for 403.
2. **Verify step, `Verify export script deployed`.** `if status == 403:` printed
   *"the token in the file does not match secrets.DB_SCRIPT_TOKEN"* and `sys.exit(1)`.
   A firewall 403 there aborts the run **before any export**, with a wrong diagnosis.

## What changed

`.github/workflows/db-sync-to-mirror.yml`:

- `WAF_BODY_MARKERS` (`denied by modsecurity`, `mod_security`, `One moment, please`,
  `blocked by security policy`) declared next to `REFUSAL_CODES`.
- `_is_waf_block(exc)`: true only for `code == 403` whose body (already cached in
  `exc._omp_reason` by `_reason`) contains a marker.
- `_refusal_code` returns `403` for a firewall block and `0` for the script's own JSON
  refusal - so the WAF 403 joins the wait-and-retry family, and a **wrong token stays
  fatal**. No wait can fix a bad secret.
- `site_busy()` also reads a firewall 403 as "not serving".
- The Verify step retries a firewall 403 (same `EXPORT_VERIFY_DELAY_S` ladder as a 5xx)
  and keeps the credential-mismatch error and `exit 1` for the JSON body.

`tests/test_db_sync_export_budget.py`:

- `_run_export` gained `waf403_at` / `waf403_requests` / `waf403_body`; the fake endpoint
  raises `HTTPError(403, body)` exactly as the host does.
- `test_a_firewall_403_is_waited_out_like_a_412` - list-call block, 3 refused requests,
  must reach `8/8`, must sleep at least once.
- `test_a_firewall_403_on_a_table_is_retried_not_read_as_a_dead_table` - table block,
  database must not end `partial`.
- `test_a_token_403_is_still_fatal_and_costs_no_wait` - `{"error":"Forbidden"}` body,
  database reported as failed, **zero** seconds of ladder spent.

## Verification

- Discriminator: workflow reverted to `origin/main` text with the new tests in place ->
  **2 failed, 1 passed**. Both firewall cases fail on the pre-fix text (`7/8`,
  `partial - [...] HTTP Error 403 ... denied by modsecurity`); the token case passes on
  both, which is the point - it is the anti-regression half that stops the body check
  from becoming "never fatal".
- `python -m pytest tests/test_db_sync_export_budget.py tests/test_db_sync_export_heal.py
  tests/test_db_sync_ftp_credential_pairing.py -q` -> **34 passed**.
- `actionlint -no-color -shellcheck= .github/workflows/db-sync-to-mirror.yml` -> rc 0.
- `yaml.safe_load` -> ok; the export heredoc compiles after `textwrap.dedent`.

## Not exercised

The live 8/8 proof is still blocked: `torontoevent.net` (`132.148.176.163`) answered on no
port (21/22/80/443 all timed out from the workstation and from gx10) at 20:35-21:00Z, and
the mirror deploy is step 6 of 12 - before the export. Run 51662400648 was cancelled for
that reason. This change is verified against the fake endpoint and the pre-fix
discriminator only.
