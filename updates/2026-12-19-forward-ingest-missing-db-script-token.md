# forward-observations-ingest: name the missing DB_SCRIPT_TOKEN instead of a 403

## What was broken

`.github/workflows/forward-observations-ingest.yml` failed on every scheduled run
(8 consecutive failures, each ~49 s). The log ended with:

```
RuntimeError: forward read endpoint HTTP 403: {"error":"Forbidden"}
```

The 403 is the PHP endpoint rejecting the token, and the cause is that the repo
secret **`DB_SCRIPT_TOKEN` does not exist**: `gh secret list` shows DB_PASS_STOCKS,
FTP_* and GH_PAT, but no DB_SCRIPT_TOKEN. GitHub substitutes an empty string for a
missing secret, so the deploy step uploaded `_fwd_read_tmp.php` carrying an empty
token (over whatever token was there before), and every read then answered
`{"error":"Forbidden"}` - which reads exactly like a WAF block and sent earlier
diagnoses after the User-Agent.

## What changed

- Job-level `env: DB_SCRIPT_TOKEN: ${{ secrets.DB_SCRIPT_TOKEN }}` so the value is
  visible to every step.
- A first step `Require DB_SCRIPT_TOKEN` that fails with a named `::error::` when
  the secret is empty, instead of deploying a tokenless endpoint and dying later
  with an opaque 403.

## What is NOT fixed by this

The secret must be set by the owner to the token `_fwd_read_tmp.php` expects:

```
gh secret set DB_SCRIPT_TOKEN -R eltonaguiar/findtorontoevents_antigravity.ca
```

After that the next run can deploy the endpoint with a real token and the ingest
can accrue rows again.

## Verification

- `yaml.safe_load` round-trip: triggers unchanged, 10 steps, guard second.
- Landed via the git data API; the next scheduled run should now fail with the
  named error (until the secret exists) instead of `HTTP 403`.
