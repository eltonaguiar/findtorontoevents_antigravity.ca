# `last_scan` came from the signals table, so a quiet scan looked like a dead scanner

**Date:** 2026-12-10 · relates to #1879

## Symptom

Scheduled run 48504254164 (08:24Z) failed:

```
Data Age: 92 min since last_scan (API emits no data_freshness; derived)
Data Freshness: STALE
##[error]Scan meme coins completed but last_scan/total_signals did not move -
  the scan is writing nothing the stats endpoint can see
```

The scan step itself succeeded, and it had just produced real work at 07:36 (`Tier 1 found: 8/7`,
`Deep analyzed: 12`). Since then nothing advanced the timestamps.

## Root cause

`_mc_action_stats()` derived both fields from the **signals** table:

```sql
COUNT(DISTINCT scan_id) as total_scans,
MAX(created_at) as last_scan
FROM mc_winners
```

A scan only reaches `mc_winners` when it produces a signal. On a quiet market a scan can analyse a dozen
pairs and produce none, so `total_scans`/`last_scan` stay frozen — indistinguishable from a scanner that
does nothing. The workflow's gate is then correct in form and wrong in fact: it blames the scanner for a
quiet market.

Meanwhile the endpoint already had the right record: `mc_scan_log` receives a row for **every analysed pair**
(`// Save ALL analyzed to scan_log`), so it is the true measure of scan activity.

## Change

Stats now reads scan activity from `mc_scan_log`:

```php
$scan_log = $conn->query("SELECT COUNT(DISTINCT scan_id) as scans, MAX(created_at) as last_at FROM mc_scan_log");
$stats['total_scans'] = ($log_scans > 0) ? $log_scans : intval($stats['total_scans_signals']);
$stats['last_scan']   = $log_last ?: $stats['last_signal_at'];
$stats['scan_activity_source'] = ($log_scans > 0) ? 'mc_scan_log' : 'mc_winners';
```

- signal-derived values are still computed and returned (`total_scans_signals`, `last_signal_at`)
- an empty `mc_scan_log` falls back to them, so older rows and a fresh table do not regress
- `scan_activity_source` makes the provenance explicit for the workflow and the UI

## Verification

- `php -l` clean.
- Behaviour must be confirmed against the deployed endpoint: `push` to `findcryptopairs/**` triggers
  `deploy-findcryptopairs-ftp.yml`, so after merge the stats payload should gain
  `scan_activity_source: "mc_scan_log"` and a `last_scan` that moves even when a scan finds nothing.

## Consequence to expect

`total_scans` will **jump**, because `mc_scan_log` retains 5 days of scans (`DELETE ... INTERVAL 5 DAY`) and
counts scans that produced no signal. That is the intended correction: the number now means "scans", not
"scans that happened to find something".
