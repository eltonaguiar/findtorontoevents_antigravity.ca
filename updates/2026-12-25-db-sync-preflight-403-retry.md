# db-sync preflight: an HTTP 403 JSON refusal was not retried

Date: 2026-12-25
Run: 51773891102 (`DB Sync: findtorontoevents.ca  torontoevent.net`, workflow_dispatch, main `fa10c9a0`, 10:56:01Z -> 10:57:10Z, failure)

## What happened

The "Preflight import permissions on torontoevent.net" step died on its first attempt:

```
attempt 1: HTTP 403, 107 bytes
##[error]Probe returned no per-database results. Is the import runner deployed?
```

The step's retry loop (`for attempt in range(1, 5)`) was meant to wait out the
mirror host's anti-bot / WAF answers. It retried only non-JSON bodies. Any body
that started with `{` was parsed and accepted as the answer, regardless of the
HTTP status and regardless of whether it carried a `probe` list.

* The import runner (`scripts/db_import_runner.php`) does not emit an HTTP 403
  at all: a nonce mismatch answers **HTTP 404 with an empty body**, and a missing
  login answers HTTP 400 with JSON. So the 403 came from the host/firewall, not
  from the runner's nonce check.
* Because the 107-byte 403 body was a JSON object without `probe`, the loop set
  `data` to it and `break`ed on attempt 1, then failed with the misleading
  runner message "Is the import runner deployed?" and never spent attempts 2-4.
* The next dispatch, run 51774908476 (11:04:21Z), got `attempt 1: HTTP 200` and
  succeeded (8/8 databases, including `ejaguiar1_stocks` across 5 chunks), so
  the 403 was transient.

## What changed

`.github/workflows/db-sync-to-mirror.yml`, "Preflight import permissions on torontoevent.net":

* A response is accepted only when it is an HTTP 2xx JSON object whose `probe`
  list is non-empty. A JSON error body (HTTP 4xx, or a JSON reply with no
  `probe`) is now retried on the same ladder as a non-JSON body.
* Every failed attempt prints `non-JSON body head: ...` or
  `JSON body without probe results: ...` so the actual body is visible in the log.
* When all 4 attempts fail, the error names the failure kind:
  * anti-bot interstitial ("One moment, please...") - unchanged message;
  * JSON error with no probe results: `Probe returned no per-database results
    after 4 attempts (last HTTP 403)`, with an explicit note that an HTTP 403
    with a body is the host/firewall blocking the request (a nonce mismatch
    answers 404 with an empty body) rather than a missing/deployed runner;
  * non-JSON: `Probe response is not JSON after 4 attempts (last HTTP ...)`.

## Tests

New `tests/test_db_sync_preflight_probe_retry.py` executes the step's
`python3 - <<'PYEOF'` heredoc against a fake `urllib.request.build_opener`:

* `test_http_403_json_refusal_is_retried_and_then_succeeds` - 403 (107-byte JSON)
  then 200 valid probe -> exit 0, 2 calls;
* `test_all_four_attempts_403_try_all_attempts_and_name_the_cause` - 4 x 403 ->
  exit 1, 4 calls, error names HTTP 403 and the firewall;
* `test_anti_bot_challenge_is_still_detected_and_retried` - 4 x "One moment,
  please..." HTML -> exit 1, 4 calls, anti-bot message;
* `test_valid_probe_on_attempt_one_succeeds_once` - 200 valid probe -> exit 0,
  1 call.

Before/after check: against `origin/main`'s workflow the two 403 tests fail with
`expected all 4 attempts to be used, made 1` and `attempt 1: HTTP 403, 107 bytes
/ ::error::Probe returned no per-database results. Is the import runner deployed?`;
with the fix all 4 pass, and the db-sync test family is 118 passed.
