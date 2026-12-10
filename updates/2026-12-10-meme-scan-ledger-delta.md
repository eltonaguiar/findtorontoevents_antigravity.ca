# `Meme Coin Scanner v2`: a green scan does not mean the ledger moved

## The observation that started this

Two scheduled scan runs and one dispatched scan, all `Scan meme coins = success`:

| run | started | scanned? | `last_scan` afterwards |
|---|---|---|---|
| `48478620691` | 05:19 | yes (`Tier 1 found: 8/7`, `Deep analyzed: 12`) | **21:39 - unchanged** |
| `48487419637` | 06:26 (dispatch) | yes (`6/7`, `7` deep) | 06:26:50 - advanced |
| `48494947380` | 07:21 | yes | **06:52:40 - unchanged** |

So the counter does move (`total_scans` 130 -> 131 -> 133) but not on every run that reports success. Comparing numbers
across runs hours apart cannot tell "this run persisted nothing" from "another run did the work".

## Fix: measure inside one run

Two steps, both telemetry-only:

- **Capture ledger counters (pre-scan)** - runs on the same trigger as the scan, reads `action=stats` with a cache-buster
  (`&_=$(date +%s)`), writes `PRE_SCANS` to `$GITHUB_ENV`.
- **Verify the scan advanced the ledger** - runs `if: always()`, reads the counter again, prints
  `total_scans: before=X after=Y (scan step: ...)`, and emits
  `::warning title=scan reported success but total_scans did not advance::` when the scan step succeeded and the counter
  is identical.

A warning, not an error: a scan that finds nothing new is legitimate. What is not legitimate is a *successful* scan that
cannot show it persisted anything.

## Failure handling, deliberately not a blanket swallow

The counter read is:
`n=$( { curl ... || printf ''; } | python3 -c "...json.loads only if the body starts with '{'..." || printf '')`

An unreachable endpoint or a non-JSON body yields `unknown` and **never fails the job** - telemetry must not gate a
production scan. Verified under `bash -e` with a curl shim:

| case | pre | post | output |
|---|---|---|---|
| 10 -> 11 | 0 | 0 | `before=10 after=11 (scan step: success)`, no warning |
| 10 -> 10 | 0 | 0 | `before=10 after=10`, **`::warning ... did not advance`** |
| scan skipped | 0 | 0 | `before=10 after=10 (scan step: skipped)`, no warning |
| curl exits 7 | 0 | 0 | `before=unknown after=unknown`, no warning |
| non-JSON body | 0 | 0 | `before=unknown after=unknown`, no warning |

The first attempt put a multi-line `python3 -c` inside the shell string; the embedded newlines reset the YAML block and
the file stopped parsing at line 107. Restored with `git checkout --` and redone as a single-line guarded expression.
