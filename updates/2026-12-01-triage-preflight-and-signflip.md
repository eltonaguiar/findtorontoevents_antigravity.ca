# Three nightly problems: a triage tool, a fail-fast preflight, and one explained sign-flip

**Date:** 2026-12-01
**Files:** `tools/gha_triage.py` (new), `.github/workflows/db-sync-to-mirror.yml`,
`scripts/db_import_runner.php`

## 1. `tools/gha_triage.py` — check a triage claim in one command

Every per-workflow claim I was handed today (failure rates, durations, "this is the
minutes hog") had to be re-derived by hand. This tool makes that one command:

```bash
python3 tools/gha_triage.py --limit 200 --drill 10        # this repo
python3 tools/gha_triage.py --repo owner/name --since-days 7
```

One `gh run list` call for the window, then at most `--drill` job lookups, so it is
~3 seconds and ~10 API calls. Per workflow it reports runs, failures, failure rate,
average duration, minutes burned on failures (fails x avg), last conclusion, and the
name of the last failing step (`gh run view --json jobs` — no log downloads).

It deliberately uses the `gh` CLI rather than `GITHUB_TOKEN`: `tools/gha_health_audit.py`
reads the environment token and died 401 on a host where `gh` was authenticated and the
exported token was stale.

Verified live: `--limit 60 --drill 3` produced 60 workflows in 3.5s and correctly named
`DB Freshness Check :: Freshness verdict` as DB Freshness Guardian's failing step.

## 2. db-sync-to-mirror now fails in seconds instead of minutes

The job exported all eight databases (~55 minutes) and only then learned the import user
could not write the target databases. 13 of its last 15 runs died that way, so it was the
single largest minutes sink in the repo — while carrying a 45-minute job timeout, meaning
many of those runs were killed before they could even reach the failure.

`db_import_runner.php` gains a probe mode, `?db=__diag__&dbs=a,b,c`, which opens a PDO
connection per database and performs a real DDL write against `_wprobe_perm` (created and
dropped immediately, a name the script owns). A read-only user fails with 1142 there and
the JSON names it.

The workflow gains "Preflight import permissions on torontoevent.net", placed between
deploying the import runner and exporting anything, so the blocker surfaces before the
expensive work.

Verified: `php -l` clean; the workflow parses and the step order is
`Deploy import runner -> Preflight import permissions -> Verify export script deployed`;
the preflight's parser was run against three fixtures — all-writable (exit 0), one denied
(exit 1, names `ejaguiar1_deals`), and an empty probe (exit 1, "is db_import_runner.php
deployed?"). Not yet observed against the live server.

## 3. The AVAXUSDT sign-flip, explained without DB access

The gate has been red for six consecutive nights on **one** row. The committed reports
(all six, 2026-11-26 .. 2026-12-01, `n_sign_flips=1`, `n_scanned` 32970 -> 32967) contain
enough to settle it:

```
pick_id       iso_dna_revival_AVAXUSDT_1289135247
source_system genome
strategy      st_fear_greed_contrarian (Revival)
symbol        AVAXUSDT   direction LONG
entry 8.74 -> exit 8.656            (-0.961% price move)
stored        pnl_pct +6.968   status WON   exit_reason PRICE_RESOLVED
recomputed    -0.9611
```

A LONG that exits **below** entry cannot be `WON` at +6.968%. Note that 8.74 x 1.06968 =
9.349, so +6.968% is a take-profit *distance*, not a realised return: the resolver wrote
the intended TP magnitude into `pnl_pct` and stamped `WON` while the actual exit was a
-0.96% loss. That is the failure mode `sign_coherence_check` was built to catch, caught.

Two consequences worth recording:

- The gate's message, "Sign-flip count regressed: N > baseline. The resolver corruption is
  growing", is wrong here. The count has been exactly 1 for six nights against a
  zero-tolerance baseline of 0. Nothing is growing; one row is stuck. A gate that cries
  "growing" on a flat count trains people to ignore it.
- The repair needs the DB row (`trading_picks.exit_price` vs `at_pick_outcomes.pnl_pct`;
  `audit_trail/sign_flip_purge.py --apply` is the operator-approved tool). Raising the
  baseline to 1 would hide a wrong-sign PnL, so the baseline is untouched.
