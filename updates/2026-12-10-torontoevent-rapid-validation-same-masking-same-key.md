# torontoevent-rapid-validation: the same masking and the same literal key as its sibling

**Date:** 2026-12-10 · **File:** `.github/workflows/torontoevent-rapid-validation.yml`

Found by scanning all 444 stored workflow YAMLs for one idiom — an upload whose failure is discarded (`|| true`) followed by an
unconditional success echo. Four workflows matched; this one is the torontoevent.net twin of the workflow fixed in #1989/#1990,
and carries the same defects plus one the sibling did not have.

## What was broken

1. **`continue-on-error: true` on both the deploy and the trigger step**, with every `curl -T` ending in `|| true` and the
   block finishing with `echo " Files deployed to torontoevent.net"`. A deploy that uploaded nothing read as a success.
2. **The trigger step ended in `|| echo "$RESP"`**, so a validation response of `{"ok": false, "error": …}` printed
   `Status: FAILED` and the job still concluded success.
3. **A literal credential in the YAML** (`...?key=<value>`, redacted here) — and unlike the sibling, this workflow echoed it a
   second time in the `Summary report` step, so it appeared in every run's log twice by design.
4. **A parser bug:** the `except:` branch did `json.load(sys.stdin)` first and then `print(sys.stdin.read(), …)`, which reads
   from an already-consumed stream — the diagnostic it intended to print was always empty.
5. **A status check that could never fail:** `last_updated: Never` was printed and the step exited 0, which is precisely the
   condition worth failing on.
6. **Two stale comments** ("Auto-run every 15 minutes", "Every hour at :18") above a `57 * * * *` cron.

## What changed

- Uploads count failures (`|| UPLOAD_FAILED="${UPLOAD_FAILED:-} <name>"`) and the step ends `::error::FTP upload failed for:…`
  + `exit 1`; a missing local asset is a `::warning`, not a silent skip.
- `continue-on-error: true` and the `|| echo "$RESP"` tail removed from the trigger step; a non-JSON body or `ok: false` now
  exits 1 with `::error`.
- Key moved to the `RAPID_VALIDATION_KEY` secret (created for #1989); the Summary step no longer prints a query string.
- The parser reads stdin **once** into `raw`, so an unparseable response is actually shown.
- The status check exits 1 with `::error title=rapid-validation::the engine has never recorded an update (last_updated=Never)`.
- Comments corrected to match the cron.

## How it was verified

Both embedded programs were extracted from the edited file and run against three payloads each:

| program | input | exit |
|---|---|---|
| trigger | `{"ok":true,"rankings":{"promoted":2,"testing":5,"eliminated":1}}` | 0 |
| trigger | `{"ok":false,"error":"Database connection failed"}` | **1** |
| trigger | `<html>502</html>` | **1** |
| status | `{"initialized":true,"last_updated":"2026-12-10 11:00","rankings":{"promoted":3}}` | 0 |
| status | `{"initialized":true,"last_updated":"Never","rankings":{}}` | **1** |
| status | `<html>502</html>` | **1** |

The YAML re-parses, no step carries `continue-on-error`, and the literal key no longer occurs in the file.

## What the next run must show

Either `Status: SUCCESS` with `Last updated:` set to a real timestamp, or a red run naming the reason. A green run that prints
`Status: FAILED` or `Last updated: Never` must not appear again.
