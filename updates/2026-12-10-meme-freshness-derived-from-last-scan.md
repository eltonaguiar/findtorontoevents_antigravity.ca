# `Meme Coin Scanner v2`: the freshness gate read a field the API has never emitted

## Three defects stacked

**1. The gate could never pass.** `Print stats` read `s.get('data_freshness')`. The live endpoint
(`findcryptopairs/api/meme_scanner.php?action=stats`) does not return that key at all:

```
keys: ['avg_pnl','best_trade','last_scan','overall_win_rate','pending','resolved',
       'significance','total_losses','total_scans','total_signals','total_wins','unique_pairs','worst_trade']
data_freshness: None
scanner_version: None
```

`meme_scanner_fixed.php` (25,502 B) *does* emit `data_freshness` and `scanner_version`; the served
`meme_scanner.php` (73,105 B) emits neither, and contains no occurrence of either string. Step 2 of this very workflow
deploys the fixed file hourly to `29 * * * *` - and the endpoint still returns the old shape.

**2. My own change turned the failure into a warning.** Wakeup #298 rewrote the cron `6-59/10 * * * *` -> `7 * * * *`,
updating every `if:` reference. It did not update the Python guard inside the step, which read:

```python
if _trigger.startswith('6-59/10'):   # <-- the cron string it replaced
    print('::error:: data_freshness is not fresh ...'); sys.exit(1)
```

After that merge the test never matched, so the stale-data error became a warning. A cron string is not a stable signal
for "did this run scan".

**3. The scanner is not advancing.** `total_scans` is frozen at **130** and `last_scan` at **2026-12-09 21:39:27** across
six hours of runs whose `Scan meme coins` step concluded **success** (06:17, 05:19, 04:56, 04:51, 04:44, 04:39).

## Fix

- Freshness is derived from `last_scan` (which the API does emit) when `data_freshness` is absent: <=90 min fresh,
  <=180 stale, else critical, and the log says the value was derived.
- The scan-scoped test now uses the scan step's own outcome: `id: scan` plus
  `env: SCAN_OUTCOME: ${{ steps.scan.outcome }}`, so changing the cron can never disconnect it again.
- When the scan step succeeded but the data is still stale, that is now an **error**, because the run's own claim
  ("I scanned") is contradicted by its own measurement ("the ledger did not move").

## Verified under `bash -e` with a canned API

| case | exit | output |
|---|---|---|
| `last_scan` 30 min old, scan success | 0 | `Data Age: 30 min ... (derived)` |
| `last_scan` 525 min old, scan success | **1** | `::error title=scan succeeded but the ledger did not advance::...` |
| `last_scan` 525 min old, scan skipped | 0 | `::warning title=meme scanner data stale::...` |

## Consequence, stated plainly

Hourly `7 * * * *` runs will now **fail** while the scanner is not advancing. That is the correct signal: the scan step
reports success and the counter does not move. The scanner outage itself is a server-side defect (`total_scans` 130,
`last_scan` 2026-12-09 21:39) that this workflow cannot repair.
