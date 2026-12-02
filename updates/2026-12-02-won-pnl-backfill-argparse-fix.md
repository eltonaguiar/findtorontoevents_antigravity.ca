# won-pnl-contradiction-backfill: three defects, one fatal

**Date:** 2026-12-02
**Branch:** `fix/won-pnl-argparse-flag`
**Base:** `fb2a4f044acae677214e153c5fa56ffbaf00f2d7` (true `origin/main`)
**Files:** `.github/workflows/won-pnl-contradiction-backfill.yml`, `tools/audit_won_picks_auto.py`, `tests/test_won_pnl_argparse_fix.py`

## What was broken

The "Won PNL Contradiction Backfill" workflow had been showing as failed on
Actions since 2026-11-26. It is the on-demand repair job for a real data
defect: rows with `status='WON'` but a **negative** `pnl_pct`, which is
logically impossible (a win cannot lose money). The same defect family showed
up in this investigation as `iso_dna_revival_AVAXUSDT_1289135247` (status WON,
stored `+6.968`, recomputed `-0.9611`).

Because the repair never ran, that class of corruption was never cleaned up.

### Defect A - FATAL (the reason every run failed)

The workflow's shell block did this:

```bash
APPLY="false"
if [ "${{ inputs.apply }}" = "true" ]; then APPLY="--apply"; fi
python tools/audit_won_picks_auto.py $APPLY --report reports/...
```

`$APPLY` on a default dispatch expands to the literal string `false`, which
bash word-splits into a **bare positional argument**. The script's argparse
declares only `--apply` and `--report`:

```
usage: audit_won_picks_auto.py [-h] [--apply] [--report REPORT]
audit_won_picks_auto.py: error: unrecognized arguments: false
```

Exit code 2. The job died before it ever opened a database connection.
Note this was **not** a credentials, network or secret-mapping problem - the
argparse failure happens strictly before any DB work, which is why adding
secret env vars would never have fixed it.

### Defect B - DEAD CODE (latent crash)

The same block assigned `DRY_RUN="--dry-run-only"` and then never used the
variable. The script defines no such flag, so had anyone "fixed" Defect A by
actually interpolating `$DRY_RUN`, it would have crashed identically. Removed,
with a comment explaining why.

### Defect C - LATENT (silent empty artifact)

`run()` counted the bad rows and, on a clean ledger, did `return 0`
**before** the JSON report was written. Meanwhile the workflow uploads
`reports/won_pnl_contradiction_dryrun_*.json` as an artifact. So the healthiest
possible outcome - zero corruption - produced **no file**, and the artifact
step had nothing to upload. A green run left no evidence it had run. This is
the "succeeded but produced no artifact" silent-failure class: the check that
was supposed to prove the ledger was clean could not itself be verified.

## What changed

1. `APPLY=""` instead of `APPLY="false"`. An empty expansion yields **zero
   words**, which is exactly the intended "dry run, no `--apply`". This is the
   idiom already used safely by `pick-funnel-nightly.yml`,
   `ai-leaderboard-freshness.yml`, `audit-dashboard.yml`, `dxy-state-update.yml`
   and `momentum-tracker.yml`. It is the dominant safe pattern in this repo:
   a sweep of all 411 workflows found this bare-literal defect in exactly
   **one** file (this one), while 22+ other flag-variable workflows were
   already correct.
2. Removed the dead `DRY_RUN` assignment; the `else` branch now prints an
   explicit dry-run message so the log states the mode unambiguously.
3. `run()` writes a `status: "clean"` report with `total_bad_rows: 0` when
   there is nothing to fix, so every run produces its artifact.

Safety property preserved: with the default inputs (`apply=false`,
`dry_run=true`) the script still receives **no** `--apply`, so it cannot write
to the ledger. Nothing in this change makes the mutating path easier to reach
by accident.

## How it was verified

| Check | Method | Result |
|---|---|---|
| YAML still parses | `yaml.safe_load` on the workflow | `OK jobs: ['backfill']` |
| Old behaviour reproduced | `APPLY="false" python tools/audit_won_picks_auto.py $APPLY ...` | `exit=2`, `unrecognized arguments: false` |
| Fixed, default dispatch | `APPLY="" python tools/audit_won_picks_auto.py $APPLY ...` | `exit=0`, reached DB, `WON picks with negative PnL: 0` |
| Fixed, apply path | `APPLY="--apply" python tools/audit_won_picks_auto.py $APPLY ...` | `exit=0`, argparse clean |
| Live DB reachable | connect to `mysql.50webs.com` with `DB_PASS_STOCKS` | `CONNECTED`, real ledger queried |
| Regression tests | `pytest tests/test_won_pnl_argparse_fix.py` | `4 passed` |
| **Mutation test** | revert the Defect C fix, re-run suite | `1 failed, 3 passed` (test is real) |
| Restore | put the fix back, re-run suite | `4 passed` |

The mutation step matters: a new test that passes on broken code proves
nothing. Reverting the fix reproduced the "clean run produced no report file"
assertion, then restoring it went green.

## Not fixed here (deliberately)

- The `apply=true` path still performs a blind `UPDATE` over a `LIMIT 20`
  sample rather than all rows. That is a pre-existing scope question and a
  deliberate owner decision, not a bug this change should silently redefine.
- The ledger still contains the `iso_dna_revival` contradiction row mentioned
  above. Purging it requires the stocks DB host and an explicit owner go-ahead;
  this change only restores the tool that can find and fix such rows.
