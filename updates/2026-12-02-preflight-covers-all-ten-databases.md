# db-sync preflight now probes all ten production databases

**Date:** 2026-12-02
**File:** `.github/workflows/db-sync-to-mirror.yml`

The production set is ten databases:

```
ejaguiar1_backtests  ejaguiar1_backups  ejaguiar1_deals  ejaguiar1_events
ejaguiar1_favcreators  ejaguiar1_memecoin  ejaguiar1_news  ejaguiar1_sportsbet
ejaguiar1_stocks  ejaguiar1_tvmoviestrailers
```

The preflight previously probed only the eight that this workflow exports, so the two it
never touches (backtests, backups) were invisible — including `backtests`, the database whose
dormancy keeps the freshness guardian red.

It now probes all ten, and separates the verdict from the information:

- `REQUIRED_DBS` = the eight exported databases. Only these can fail the job.
- Anything else that is unwritable is reported as an `::warning::` tagged `info`, because a
  job must not fail on a database it does not write.

Verified by extracting the step's heredoc and running it against two fixtures:

| fixture | result |
|---|---|
| live shape: 7 required denied + `backtests` denied | exit 1, names the 7, warns that `backtests` is informational |
| only `backtests` denied | exit 0, `All 8 exported databases writable`, warning emitted |

`bash -n` passes and the net diff against `main` only replaces lines inside this step.
