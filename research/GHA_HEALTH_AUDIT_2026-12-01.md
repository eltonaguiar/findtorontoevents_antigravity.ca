# GitHub Actions health audit — 2026-12-01 04:25Z

**Repo:** `eltonaguiar/findtorontoevents_antigravity.ca` (default branch `main`)
**Window:** 1,000 runs, 2026-11-30 21:45Z → 2026-12-01 04:23Z (6.6 hours)
**Scale:** 214 distinct workflows ran in that window; 410 workflows registered on GitHub; 389 YAML files in the repo.

## Headline

| metric | value |
|---|---|
| success | 973 |
| failure | 13 |
| cancelled | 4 |
| skipped (run level) | 0 |
| workflows whose latest run failed with no later success | **4** |
| workflows failing 3+ consecutively | **2** |
| chronically cancelled | **0** |
| stalled (>90 min in progress) | **1** — but by design |
| manually disabled workflows | **13** |

The estate is not in bad shape: 97.3% of runs succeeded. The problems are concentrated and three of the
four are real bugs rather than flakes.

## 1. Stale failures (latest run failed, no success after)

| Workflow | Conclusion | Age | Run | Root cause | Class |
|---|---|---|---|---|---|
| CI | failure | 0.3h | 46573162168 | `audit_dashboard/data/feature_signals_latest.json: not strict JSON (NaN)` | **BROKEN** |
| Deploy Rise of the Claw Dashboard | failure | 0.5h | 46572209546 | `deploy-pages` found 0 artifacts though upload succeeded | **PLATFORM/FLAKY** |
| DB Freshness Guardian | failure | 1.0h | 46568611155 | Genuine RED: resolver_outputs and backtests stale | **DATA** |
| forward observations ingest | failure | 3.2h | 46551117794 | Watchdog B3: ledger not accruing | **BROKEN** |

### 1a. CI — invalid JSON on main (4 failures today)

`origin/main:audit_dashboard/data/feature_signals_latest.json` contains **3 bare `NaN` tokens**, which is
not valid JSON. Committed by `ff5be3625672 chore(audit): refresh feature_signals [skip ci]`.

The generator is `tools/feature_signals/orchestrator.py`, which writes with:

```python
path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
```

`json.dumps` defaults to `allow_nan=True`, so any `float('nan')` in the payload is emitted as the literal
`NaN`. Python reads it back; every strict parser (and the CI check) rejects it.

**Fix:** `json.dumps(payload, indent=2, allow_nan=False)` plus a sanitiser that walks the payload turning
NaN/inf into `None` (or drop the offending keys). Then regenerate the committed file. One line prevents
recurrence; the file itself needs one regeneration to clear the current failure.

### 1b. Deploy Rise of the Claw — upload succeeded, deploy found nothing

Step trace of run 46572209546:

| # | step | result |
|---|---|---|
| 14 | Upload artifact | **success** |
| 15 | Wait for the pages artifact to be addressable | **success** |
| 16 | Deploy to GitHub Pages | **failure** — "No artifacts named `github-pages` were found" |
| 17 | Verify deployment | skipped |
| 18 | Summary | skipped |

The workflow uploads `_site` via `actions/upload-pages-artifact@v4` and deploys in the *same job*, so the
structure is sound. Upload and addressability both passed, then the deploy API could not see the artifact.
`githubstatus.com` reports all systems operational at audit time, so this is most likely a transient
deploy-pages race rather than a code defect. **Action: one `gh run rerun` to confirm.** If it recurs, the
`deploy-riseoftheclaw` concurrency group (`cancel-in-progress: true`) is the suspect — a cancelled
sibling can leave the artifact unresolvable.

### 1c. DB Freshness Guardian — 7 consecutive failures, and it is right

```
DB freshness RED -- genuine staleness in: resolver_outputs, backtests.
resolver_outputs: minutes_stale=4313.9 (last=2026-11-28 04:04:26)
backtests:        minutes_stale=291114.6 (last=2026-05-13 00:03:45)
```

This is the guardian doing its job, not a broken workflow. But the numbers are serious:

- **backtests last written 2026-05-13 — 202 days stale**
- **resolver_outputs last written 2026-11-28 — 3 days stale**

A 202-day-old backtests table means every backtest-derived number in the dashboard is stale by more than
half a year. The guardian is the only thing surfacing it, and it has now failed seven times in a row —
which means it is at risk of being tuned out as "the noisy one".

**Action:** this is a data-pipeline fix, not a workflow fix. Root cause confirmed the same day — see
section 8 below. **The sync is healthy; there is no scheduled producer.**

### 1d. forward observations ingest — ledger not accruing

Failed step: `Forward-growth watchdog (B3)`. The workflow's own comment describes exactly this failure mode:

> Silent non-accrual is the failure mode this job exists to catch: eligible rows exist, the writer exits 0,
> and the ledger does not grow.

`gh run view --log` returned no output for this run, so the watchdog's specific complaint is not recoverable
from the API. **Action:** rerun with logs retained, or run `tools/forward_growth_watchdog.py` locally against
`reports/forward_observations.jsonl`.

## 2. Recurring failures

| Workflow | Consecutive failures | Note |
|---|---|---|
| DB Freshness Guardian | **7** | genuine staleness, see 1c |
| CI | **4** | single root cause, see 1a |

## 3. Chronic cancellations

**None.** No workflow matched the chronic-cancellation pattern (latest cancelled, ≥4 cancellations in the
last 15 runs, zero successes). The 4 cancellations in the window are ordinary `cancel-in-progress` siblings.

## 4. Stalled jobs

One: **Discord Bot Persistent**, `in_progress` for 165 minutes at audit time.

**Not a problem.** `.github/workflows/discord-bot.yml` sets `timeout-minutes: 355` (5h55m, just under
GitHub's 6-hour cap). A bot that runs for hours is the design. 165 minutes is normal operation.

## 5. Skipped

- **Run level:** zero skipped conclusions in 1,000 runs.
- **Job level:** zero skipped jobs in a 12-run sample.
- The only skips found are consequential — `Verify deployment` and `Summary` skipped *because* the deploy
  failed. That is correct behaviour, not a defect.

## 6. Warnings

No run carried a `neutral` or `action_required` conclusion. The only warning path in the audited workflows
is `forward-observations-ingest.yml`:

```yaml
echo "::warning title=forward-observations::no DB secret — ledger not accruing"
```

That warning is the designed graceful path when DB secrets are absent. Worth confirming it is not what is
firing on the 1d failure, since a missing secret would produce exactly this symptom with no log output.

## 7. Manually disabled workflows (13)

| Workflow | Note |
|---|---|
| AI Leaderboard Refresh | |
| AI Tournament Pipeline — Daily Picks + DB Ingest | |
| Real-Time Battle Test - Eliminate Losers, Optimize Winners | |
| Battleground Mass Backtest (Part 2 - Babies) | |
| **DB Secret Scan** | security-relevant; confirm this was deliberate |
| Fast Stocks Competition High Frequency Scanner | |
| Mermaid Test Deploy | |
| Pick Flow Snapshot (Fast) | |
| Sports Betting Odds Refresh & Auto-Settle | |
| Sports data snapshots | |
| Sports Forensics Weekly | |
| Sports Prediction Market Sync | |
| Sports endpoint smoke + Playwright | |

Twelve of these look like deliberate cost control. **DB Secret Scan** is the one worth a second look: a
disabled credential scanner is a different kind of risk from a disabled backtest.

## Recommended order of work

1. **CI NaN** — one-line generator fix plus one regeneration. Unblocks 4 failures immediately.
2. **Deploy Rise of the Claw** — single rerun to classify flaky vs broken.
3. **backtests 202 days stale** — find why the writer stopped; this affects every dashboard number.
4. **forward observations ingest** — confirm whether the DB secret is present before chasing the watchdog.
5. **DB Secret Scan** — decide whether the disable is still intended.

Nothing here was changed. This is a read-only audit; no workflows were rerun and no code was modified.

---

## 8. Root cause of the 202-day staleness (verified against the live DBs, 2026-12-01)

I initially suspected the sync workflow. **That was wrong**, and the live data says so:

| | max_id | newest row |
|---|---|---|
| `ejaguiar1_stocks.bt_backtest_trades` (source) | **32,724,171** | id=32724171, entry_time 2026-03-28 04:32:16 |
| `ejaguiar1_backtests.bt_backtest_trades` (target) | **32,724,171** | id=32724171, entry_time 2026-03-28 04:32:16 |

**Identical.** The sync is fully caught up and has nothing to copy. Its `MAX(id)` pre-flight correctly
prints "No-op — backtests-side already current" and exits 0. The green job is not the bug.

The bug is that **no scheduled job produces backtest trades at all**:

- `bt-backtest-trades-sync.yml` is the **only** workflow in `.github/workflows/` that references
  `bt_backtest_trades`, and it is a *copier*.
- The producers — `audit_trail/import_backtest_trades.py`, `sync_all_picks_to_mysql.py`,
  `alpha_engine/backtest_justin_bravo.py` — exist in the main tree but are **manual scripts with no
  schedule**.
- The workflow's own header already said this: *"Root cause: tools/migrate_backtests_to_backtests_db.py is
  a manual one-shot and has never been scheduled."* The comment was right and nobody acted on it.

So the DB Freshness Guardian is **correct and will stay RED** until a producer is scheduled. It is not a
noisy alarm; it is the only thing reporting that the backtest pipeline has no heartbeat.

**The fix is a schedule, not a code change:** add a cron that runs the importer against the stocks DB. Note
the constraint from the `db-schema` skill — `ejaguiar1_stocks` refuses external connections, so the
producer has to run on the 50webs side, not on a GitHub runner. That is very likely *why* it was never
scheduled.

### Also corrected: the schema doc is stale

`ejaguiar1_backtests` now has **16 tables**, not the 6 recorded in the `db-schema` skill and
`docs/DB_SCHEMA_stocks_backtests_2026-05-15.md`. New since then: `bt_ml_metrics`, `bt_ml_runs`,
`bt_ml_trades`, `bt_ml_trials`, `eagle2_consensus_picks`, `eagle2_methodology`, `pattern_candidates`,
`pattern_trials`, `stocks_backup_runs`, `stocks_backup_table_log`. The skill needs regenerating.

One anomaly: `COUNT(*)` on those ten newer tables returns `(0, '')` — a MySQL error with no message —
while `SHOW TABLES` lists them. That is consistent with them being **views** whose base tables are missing,
and it is worth checking before anything reads them.

---

## 9. CORRECTION: the Pages deploy is not transient, it is structurally wrong

> **RETRACTED 2026-12-01 ~06:20Z. This section's conclusion is wrong.**
>
> The structural argument was that `build_type: legacy` + `source: gh-pages` makes
> `actions/deploy-pages` unable to deploy, so the workflow had to be rewritten to push `_site`
> into `gh-pages`. The empirical record contradicts it: on `origin/main` the workflow now
> **succeeds**, and the success is not cosmetic — run `46586407639` (2026-12-01T05:54Z) has
> *Upload artifact* → *Wait for the pages artifact to be addressable* → **Deploy to GitHub Pages
> = success** → *Verify deployment = success*, with the site serving HTTP 200. 7 of the last 8
> runs are green.
>
> What actually fixed it was not a change of deployment mode. Main added a wait step that polls
> until the `github-pages` artifact is addressable before calling `deploy-pages` — the same race
> §1b originally (and correctly) suspected, before §9 talked itself out of it. `deploy-pages`
> works in this repository; the artifact simply was not visible yet when it was called.
>
> **Consequence: do not land the `gh-pages` rewrite.** Replacing a green deploy path with an
> untested one is a regression risk with no upside. My commit `5ff5b82652c0` contains that
> rewrite and it is withdrawn.
>
> The process lesson below is still worth keeping, but it now cuts both ways: I was wrong first
> by calling the failure flaky, then wrong again by promoting a plausible configuration story
> into a structural certainty without checking whether the thing currently worked. The check that
> settles it is `gh run view <id> --json jobs` — the per-step conclusions, not the job verdict.

---

*(original section 9 follows, preserved for the record)*

## 9 (as originally written). CORRECTION: the Pages deploy is not transient, it is structurally wrong

In section 1b I called the Rise of the Claw deploy failure "most likely a transient deploy-pages race" and
said to rerun it. **I reran it and it failed again**, which makes my classification wrong. The rerun's error
is different from the original and more informative:

| attempt | error |
|---|---|
| original | `Found 0 artifact(s)` — no artifacts named `github-pages` |
| after `--failed` rerun | `Found 2 artifact(s)` — **Multiple artifacts named "github-pages" were unexpectedly found** |

The second error is self-inflicted: rerunning a deploy-pages job **re-uploads** the artifact, so the run now
holds two. A rerun can never fix this class of failure; it makes the artifact count worse.

But the real cause was sitting in the repo settings the whole time:

```json
"build_type": "legacy",
"source": {"branch": "gh-pages", "path": "/"}
```

**Pages is configured for branch deployment from `gh-pages`, not for GitHub Actions deployment.**
`actions/deploy-pages@v4` is the *Actions* deployment API; it cannot deploy a repository whose Pages source
is a branch. That is not a race and will not clear on retry.

The evidence lines up: four workflows reference `gh-pages`
(`deploy-bestiejob-page.yml`, `fix-battleground.yml`, `live_tracker.yml`, `stale-branch-cleanup.yml`),
the `gh-pages` branch exists (`ab862fc`), and **`deploy-riseoftheclaw.yml` is the only workflow in the repo
that uses `deploy-pages`**. It is a lone straggler on a deployment mode this repository does not use.

**Two ways to fix it, and they are not equivalent:**

1. **Switch the workflow to push `_site` to `gh-pages`** — consistent with how the other four already
deploy. Minimal blast radius.
2. **Switch Pages to `build_type: workflow` (source: GitHub Actions)** — would make `deploy-pages` work, but
   would likely **break the four `gh-pages`-based deploys**. Not recommended without auditing them first.

Option 1 is the right one. Not applied here: rewriting a production deploy path is a change the operator
should approve, not a drive-by.

### Process lesson

I classified a failure as flaky on the strength of a plausible-sounding platform explanation and an
operational-status page showing green. The status page reports *platform* health; it says nothing about
whether **this repository** is configured to use the API being called. A retry is a diagnostic, and it gave
a better error — but "retry it" was a guess dressed as a fix, and the configuration that answered the
question was one `gh api` call away the entire time.

---

## 10. Follow-up #4 answered: the ingest secret IS present

`forward-observations-ingest.yml` gates its watchdog step on
`if: env.DB_PASS_STOCKS != '' || env.DB_PASSWORDS_JSON != ''`. In the failing run the step conclusion is
**`failure`, not `skipped`** — which means the guard evaluated true, which means **the database secret is
configured**. The `::warning::no DB secret` path is not what fired.

So the ingest failure is a genuine non-accrual: the ledger is not growing even though credentials exist.
That is exactly the condition the watchdog exists to catch, and it is doing its job.
