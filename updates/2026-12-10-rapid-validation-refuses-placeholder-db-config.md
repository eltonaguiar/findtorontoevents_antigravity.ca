# rapid-validation deployed a `db_config.php` that could only crash

**Date:** 2026-12-10 · **File:** `.github/workflows/torontoevent-rapid-validation.yml` · **Context:** the HTTP 500 from #2000

## What the direct probes showed

Probing the live endpoints with **no key at all** separates the auth layer from the crash:

| URL | status | bytes |
|---|---|---|
| `torontoevent.net/rapid_validation/api/run_validation.php` | **401** | 35 |
| `torontoevent.net/rapid_validation/api/rapid_signal_engine.php?action=status` | **500** | 0 |
| `findtorontoevents.ca/rapid_validation/api/run_validation.php` | **200** | 181 |

So `run_validation.php` **authenticates** (401 without a key — the 500 in the workflow happens *after* the key is supplied), while
`rapid_signal_engine.php` **crashes unconditionally**. All six relevant secrets exist (`TORONTOEVENT_DB_USER`, `_PASS`,
`FTPGODADDY*`, `RAPID_VALIDATION_KEY` — checked by name only), so this is not a missing-secret problem.

## The latent defect this exposed

The step that writes `rapid_validation/api/db_config.php` has placeholder fallbacks:

```python
db_user = os.environ.get('TORONTOEVENT_DB_USER', 'admin')
db_pass = os.environ.get('TORONTOEVENT_DB_PASS', '')
config = f"… define('DB_USER', '{db_user}'); define('DB_PASS', '{db_pass}'); …"
```

If either secret were ever empty, the workflow would **deploy a config with an empty password to the live webroot**, and the PHP
would fatal exactly the way `rapid_signal_engine.php` is fataling now. Nothing checked the generated file before upload.

## What changed

After the generator runs, the step now refuses to continue when the file contains a placeholder or an empty credential:

```bash
if grep -qE "PLACEHOLDER_|define\('DB_USER', ''\)|define\('DB_PASS', ''\)" rapid_validation/api/db_config.php; then
  echo "::error title=rapid-validation::db_config.php contains a placeholder - … the deployed PHP would return HTTP 500"
  exit 1
fi
```

Verified against three shapes: a `PLACEHOLDER_*` file → blocks; `admin` with an empty password → blocks; a real user + real password
→ allows.

## What is still not fixed

`rapid_signal_engine.php?action=status` returns **HTTP 500 with 0 bytes** regardless of credentials. That is a server-side PHP
fault (or a schema/DB problem on that host) and cannot be repaired from this repository. The workflow now fails loudly and names
it; the fix has to happen where the code runs.
