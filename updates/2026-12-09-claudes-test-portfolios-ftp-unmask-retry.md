# claudes-test-portfolios: un-mask the FTP deploy and add a retry loop

## What was broken

`.github/workflows/claudes-test-portfolios.yml`, step "Deploy to findtorontoevents.ca via FTP"
was the only writer of the published page `findtorontoevents.ca/audit/claudes_test.html` (plus
`data/claudes_test_state.json` and `data/claudes_test_dashboard.json`) and it carried:

1. `continue-on-error: true` - a failed upload reported the run as green, and the page silently
   went stale (this is exactly how the live data was frozen at 2026-05-25 before the 2026-06-12
   resurrection).
2. No retry loop - a transient FTP error was both swallowed and not retried.
3. `if not all([host, user, pwd]): ... sys.exit(0)` - missing credentials skipped the deploy
   silently. The workflow only runs on main (schedule / push / dispatch), where the three FTP
   secrets must exist, so this is an error, not a skip.

## What changed

- Removed `continue-on-error: true` from the step.
- Wrapped the upload script in a 3-attempt loop with 10 s backoff; the step fails after the
  third failure.
- Missing credentials now emit `::error::` and exit 1.
- A missing `audit_dashboard/claudes_test.html` emits `::warning::` and exits 0 (nothing to
  publish; the generator step is expected to write it).

The tdotevent.ca mirror stays non-fatal by design (secondary surface, same host).

## Verification

- Evidence the step currently does deploy (so the fix preserves the working path):
  run `48349291194`, step "Deploy to findtorontoevents.ca via FTP", 2026-12-09T16:30:54Z:
  `Uploaded to findtorontoevents.ca/audit/claudes_test.html`,
  `Uploaded data/claudes_test_state.json (2767054B)`,
  `Uploaded data/claudes_test_dashboard.json (930862B)`,
  `Uploaded to tdotevent.ca/audit/claudes_test.html`.
- `python -c "yaml.safe_load(...)"` - parses.
- `bash -n` on the extracted step script - syntax OK.
- `actionlint .github/workflows/claudes-test-portfolios.yml` - exit 0.
- Post-merge: the next scheduled run (every 30 min) is the validation; its FTP step must show the
  Uploaded lines and the run must stay green.
