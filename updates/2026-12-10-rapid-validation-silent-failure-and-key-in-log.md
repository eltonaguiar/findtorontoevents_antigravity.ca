# rapid-validation-CLAUDECODE_Feb152026: green while validation was failing, and a key printed on every run

**Date:** 2026-12-10
**Workflow:** `.github/workflows/rapid-validation-CLAUDECODE_Feb152026.yml`
**Evidence run:** 48505311263 (concluded `success`)

## What was broken

Three defects, all visible in that one green run.

### 1. The workflow reported success while the engine reported failure

The step `Trigger validation on server` had `continue-on-error: true` and ended its shell block with `|| echo "$RESP"`. The
server answered:

```
Status: FAILED
Error: Database connection failed
```

and the "deployed status" step added:

```
Initialized: True
Last updated: Never
Promoted: 0
Testing: 0
Eliminated: 0
```

`Last updated: Never` with all three counters at zero is the tell: the engine had never produced a single ranking. The run was
still green, so this had been failing invisibly on every schedule tick (4-hourly).

### 2. A credential was written into the workflow and reprinted in the summary

The endpoint needs a key. It was a **literal** in the YAML (`...?key=<value>`), which means it appeared in the Actions
`##[group]Run` echo of every run — and the `Summary report` step echoed the same URL again. The value is redacted here and
must be treated as compromised; rotation is an operator action on the PHP side.

### 3. "Files deployed" printed unconditionally

Both `curl -T` uploads ended in `|| true`, and the step then echoed `Files deployed` regardless. A run whose uploads all
failed still read as a success, so the deploy log could not be trusted either.

## What changed

- **Key leaves the YAML.** New repository secret `RAPID_VALIDATION_KEY`, consumed as `env: VALIDATION_KEY`. Nothing in the
  file contains the literal any more (verified by string search), so the `Run` block echo now shows `***` or nothing.
- **Validation failure fails the step.** `continue-on-error: true` removed, the trailing `|| echo "$RESP"` removed, and the
  inline parser now `sys.exit(1)` when `ok` is false **or** when the response is not JSON at all.
- **Upload failures are counted.** `|| true` → `|| UPLOAD_FAILED="${UPLOAD_FAILED:-} <name>"`, and the step ends with
  `::error::FTP upload failed for:...` + `exit 1` instead of an unconditional `Files deployed`.
- **The missing-credential guard warns** with `::warning::` instead of a plain echo.
- **The stale header comment** ("Run every 15 minutes", above a `19 */4 * * *` cron) now matches the cron.

## How it was verified

The inline program was extracted from the edit and run against three payloads:

| input | exit | output |
|---|---|---|
| `{"ok":true,"rankings":{"promoted":1,"testing":2,"eliminated":3}}` | 0 | `Status: SUCCESS`, `Promoted: 1`, `Testing: 2`, `Eliminated: 3` |
| `{"ok":false,"error":"Database connection failed"}` | **1** | `Status: FAILED`, `Error: Database connection failed` |
| `<html>502</html>` | **1** | `Response (unparseable): <html>502</html>` |

The YAML re-parses with `yaml.safe_load`, and `<REDACTED-ROTATED>` no longer occurs in the file.

## What the next run must show

- Either `Status: SUCCESS` with a non-zero `Promoted`/`Testing` count, **or** a red run with
  `Error: Database connection failed`. Red is the honest outcome until the server-side DB problem is fixed — that is the
  point of the change. A green run whose body says `Status: FAILED` must never appear again.

## Follow-up the same hour: the dashboard upload could never have worked

While recording where this workflow's output goes, I checked whether
`rapid_validation/dashboard_CLAUDECODE_Feb152026.html` exists. It does not — `git ls-tree origin/main rapid_validation/` returns
only two PHP files:

```
rapid_validation/api/rapid_signal_engine.php
rapid_validation/api/run_validation.php
```

So the dashboard `curl -T` had been failing on every run and `|| true` hid it, while the summary still printed a Dashboard URL
for a page this workflow never deployed.

The first version of this fix would have turned that into a permanent `::error::FTP upload failed for: dashboard` on every
run — accurate but useless, because the file is not going to appear on its own. The step now distinguishes the two cases:

- **asset absent from the repo** → `::warning::... is not in the repository - nothing to upload for the dashboard`
- **upload of an existing file fails** → `::error::FTP upload failed for:<file>` + `exit 1`

The API loop also got `[ -e "$file" ] || continue`, so an empty glob skips instead of curling the literal pattern.
