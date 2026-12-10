# `Total Scans: 133` counts scans that produced a winner, not scans performed

## The bug in the API's arithmetic

`findcryptopairs/api/meme_scanner.php`, `_mc_action_stats`:

```sql
SELECT COUNT(*) as total_signals, ... COUNT(DISTINCT scan_id) as total_scans, MAX(created_at) as last_scan
FROM mc_winners
```

and the scan only inserts into `mc_winners` when a pair scores at least 70:

```php
foreach ($scored as $s) {
    if ($s['score'] < 70) continue;      // line 421
    ...
    $conn->query("INSERT INTO mc_winners ...");   // line 430 - return value never checked
}
```

Every analysed pair *is* written to `mc_scan_log` (line 450), but no endpoint's counters read that table.

**So `total_scans` means "scans that produced at least one score >= 70", and `last_scan` means "when a winner was last
recorded".** When the market does not produce a >= 70 score, both freeze - and the scan step, whose own log shows a
successful analysis, is blamed for not persisting.

## Measured

`action=scan_log`, 2026-12-10T07:50Z:

```
Scans recorded (last 20): 20  | with >=1 winner: 3
Latest scan: 2026-12-10 07:38:10  (12 pairs, winners 0)
Best score in the latest scan: 68 (signal threshold 70)
```

`total_scans` was **133** at the same moment. Seventeen of the last twenty scans produced nothing, and the best score seen
is 68 - below the 70 gate. So the scanner has been effectively silent, and the counter that looked "frozen" was in fact
faithfully counting winners.

That also explains the anomaly left open in the previous cycle: a run can be green, scan 12 pairs, and move no counter -
because no pair cleared 70.

## Fix

1. **Relabelled the two fields in the workflow** to what they measure:
   `Scans with >=1 winner (API total_scans)` and `Last winner recorded (API last_scan)`.
2. **Added "Report true scan activity"**, which reads `action=scan_log` - the only endpoint that records every analysed
   scan - and prints scans recorded, how many produced a winner, the latest scan, and the best score. When the best score
   is below 70 it emits
   `::warning title=scanner produced no signal::best score this scan is N, below the 70 threshold - mc_winners receives
   nothing, so total_scans and last_scan freeze even though the scan ran`.

Verified with the live payload and three shims:

| case | output |
|---|---|
| live payload | `Scans recorded (last 20): 20 | with >=1 winner: 3`, `Best score ... 68`, warning fires |
| winners present | `with >=1 winner: 1`, `Best score ... 82`, no warning |
| endpoint unreachable | `::warning title=scan_log unreachable::` |

## Not fixed here, and why

The API itself should compute `total_scans`/`last_scan` from `mc_scan_log`. `meme_scanner.php` is **not deployed by any
workflow** - step 2 uploads `meme_scanner_fixed.php` only - so a repo edit would not reach the server and could not be
validated. Also worth noting: `$conn->query()` at line 430 and 450 both discard the result, so a failed INSERT still
returns `ok: true` with `winners_saved` incremented. Both need a deploy path before they can be fixed honestly.
