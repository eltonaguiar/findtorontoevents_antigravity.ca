# GitHub Actions audit — bestiejob, antigravity_review_Nov192026, findtorontoevents_antigravity.ca

Date: 2026-12-02 (UTC) · Method: live REST via `gh api` + per-run job trees + log ZIPs
(not `gh run view`, which returns 0 bytes here).

## What was actually pulled (so this is not re-pulled)

| Dataset | Volume |
|---|---|
| Workflow records, all 3 repos | 427 (413 main + 12 bestiejob + 2 review) |
| Per-workflow latest runs (`/actions/workflows/{id}/runs?per_page=10`) | 419 returned; the 8 that hit the rate limit were re-queried successfully at the end |
| Latest-run job/step trees (`/actions/runs/{id}/jobs`) | 415 |
| Repo run window (main, newest first) | 1,500 runs = 2026-12-02 01:48 → 08:19 UTC |
| Failing-run log ZIPs | 8 downloaded, 7 readable, 1 `410 Gone` |
| Runs deleted (queue cleanup) | 45 |

Window composition for the main repo (1,500 runs): 1,425 success · 36 cancelled · 30 failure · 1 skipped.
That is ~230 runs/hour; the queue is dominated by high-frequency scanners, not by failures.

## Verdict by repo

| Repo | Workflows | Latest state | Issues |
|---|---|---|---|
| `eltonaguiar/bestiejob` | 12 (all active) | **12/12 success** | none found; no skipped-only runs, no failure streak, no stale workflow |
| `eltonaguiar/antigravity_review_Nov192026` | 2 (all active) | **2/2 success** | none found |
| `eltonaguiar/findtorontoevents_antigravity.ca` | 413 records (399 active, 13 disabled) | **main-branch**: 372 success · 6 in progress · **4 failure** · 2 cancelled · 29 with no main-branch run among their last 10 · 3 never ran at all | see below |

**Branch caveat (this changed the answer).** `/actions/workflows/{id}/runs` returns runs from every
branch, so a workflow's "latest" can be an experiment on a feature branch. Counting all-branch
latest gave 8 failures; restricting to `main` gives **4**, and 5 of the extra ones only ever ran
on `ops/*`, `wiring`, `fix/*` or `verify/*` branches. Everything below is main-branch unless the
row says otherwise.

## Failing workflows (latest run, log read)

Four workflows are red on `main`; one of them is the quality gate fixed in this pass.

| Workflow | Run | Evidence from the log |
|---|---|---|
| Refresh Movies Databases (50webs + GoDaddy) | 46832407335 | `ERROR: https://findtorontoevents.ca: HTTP 500 from /MOVIESHOWS3/log/api_status.php: {"success":false,"error":"SQLSTATE[28000] [1045] Access denied for user 'ejaguiar1_tvmoviestrailers'@'localhost' (using password: YES)"}` → `##[error]Process completed with exit code 1` |
| Deploy MOVIESHOWS3 Status Oracle (one file) | 46836094345 | `##[error].../api_status.php still answers OPTIONS with 500` and the same `1045 Access denied` body → exit 1 |
| gha-quality-framework | 46825825994 | Gate passed self-test (Q1–Q11 PASS) then `--check` found **4 NEW blocking violations** → exit 1. Details and fix below. |
### Branch-only failures (not main-branch state)

These records look red if you take the all-branch latest, but none of them has a main-branch run:

| Workflow | Run | Evidence |
|---|---|---|
| Mermaid Test Deploy | 43626365232 | `fatal: unable to access 'https://github.com/...git/': The requested URL returned error: 403` → exit 128, on branch `wiring`. **File deleted** (tombstone); last ran 2026-11-14. |
| Clear Channel Command | 45875893722 | `ERROR:__main__:Bot lacks permission to delete messages in channel 1476311595977150779` → exit 1. Streak 5 since 2026-11-26. Needs a Discord role change (Manage Messages), not a code change. |
| Ops - laptop SSH setup | 45780533385 | `schtasks : ERROR: Access is denied.` on the self-hosted Windows runner (not elevated) → exit 1, on `ops/laptop-ssh`. **File deleted** (tombstone). |
| Ops - laptop sshd in WSL + reverse tunnel | 45781436167 | `wsl : your 131072x1 screen size is bogus. expect trouble` → `NativeCommandError` → exit 1, on `ops/laptop-ssh`. **File deleted** (tombstone). |
| DB Secret Scan | 27000447160 | Log ZIP `410 Gone` (expired); only ever ran on `fix/md-action-items-2026-06-*`, never on main. Workflow is `disabled_manually` and has not run since 2026-06-05. |
| Won PNL Contradiction Backfill | 45767067594 | Latest all-branch run failed on `verify/self-hosted-routing`; its **main** run at 03:42 the same day succeeded. Not a main-branch defect. |

Two independent workflows are red for the **same external cause**: the MySQL password for
`ejaguiar1_tvmoviestrailers` on the movies host is rejected. No repo change can fix that — the
secret/DB grant has to be corrected, then both runs will go green (the oracle asserts
`success:true` and `total_records`, so it will verify itself).

## Fixed in this pass (all verified locally)

1. **gha-quality-framework was red because its own baseline was frozen (Nov 22)** and the
   "Commit report" step is skipped when the gate fails — so it could never go green again.
   The 4 new findings were real:
   - `Q2 ETF Trend Forward Clock (month-end)`: `stefanzweifel/git-auto-commit-action@v7` unpinned
     → pinned to `d0b01107b5db882071f96de5dd4b54961ea93f4c` (v7).
   - `Q7 AI Tournament Pipeline`: `Run kill gate` masked with `continue-on-error: true`
     → mask removed; the five downstream steps are `if: always()` so they still run, and a
     failed gate now turns the run red.
   - `Q7 DNA Genome Daily Pipeline`: `Run promotion gate check` masked the same way
     → mask removed, `Commit picks` is `if: always()`.
   - `Q7 gha-summary-report`: `Verify summary pushed to origin/main` used `git push ... || true`
     → push result captured and surfaced as a warning; the re-read still decides pass/fail.

   A second pass on a clean `origin/main` worktree surfaced **two more Q7 hits** in the
   MOVIESHOWS3 oracle workflows (`Assert the oracle contract on both hosts`,
   `Verify api_status.php row-count oracle on both hosts`): they captured curl output with
   `|| true`. Those steps already `exit $failed`, so the hit was a false positive — fixed by
   giving curl an explicit fallback value (`|| echo "000"` / `|| echo ""`) instead of
   diluting the baseline.

   Verified on the worktree: `python3 tools/gha_quality_framework.py --check
   --baseline GHACTIONS_LIVE/gha_quality_baseline.json` → **0 NEW blocking violations**, exit 0
   (was 4 NEW on `origin/main`, exit 1).

2. **Signal Recorder's nightly combo gate is already fixed on `origin/main`** — it has both
   `33 * * * *` and `3 4 * * *`, so the documented 04:03 UTC nightly fires. No change was needed;
   the dead-gate note in `reports/GHA_DEAD_GATES_2026-12-02.md` is now stale. (The feature-branch
   working tree predates that fix, which is why the local copy still lacked the second cron.)

## Skipped work behind green runs (61 workflows)

No latest run was skipped-only, but 61 success runs contain steps that never executed. The ones
that matter, with cause:

| Workflow | Skipped | Cause (from the workflow file) |
|---|---|---|
| ML Model Auto-Training | 10 steps incl. both training steps and the report | `steps.check.outputs.needs_training == 'true'` was false — nothing trained, nothing reported |
| Meta-Strategy Permutation Engine | 9 incl. `Train ML meta-learner`, `Train meta-label filter` | `mode != full|ml-train`; the latest run was the `validate` cron |
| ALPHA ENGINE - Live Autonomous Scanner | 7 incl. `Train ML model`, `Validate open picks`, `Generate new picks` | those three steps only run under `mode == train-ml / validate-only / generate-only`; a scheduled run is `full-cycle`, so **ML training never happens on schedule** |
| KIMI_FEB172026 - Live Trading System | 6 incl. `Scan for signals`, `Optimize parameters` | mode strings compare against `0 */4 * * *` / `0 0 * * *`, but the crons are `32 */2`, `32 */4`, `32 0` — **they never match**, so every scheduled run falls through to `scan` and `validate`/`optimize` are unreachable |
| UEPS Value Resolver Quarterly | `Run value resolver` | guard requires `alpha_engine.value_resolver_runner`, which **does not exist** in the repo → the quarterly resolver is a permanent no-op that reports green |
| Signal Recorder | 3 combo steps | dead gate described above (now fixed) |

KIMI and UEPS are deliberately **reported, not patched**: both change live-trading behaviour, and
rewriting KIMI's cadence needs a decision about how often outcomes should be validated. The
UEPS guard is at least loud (it prints a warning), but the workflow has never resolved a pick.

## Never ran / stale / ghosts

- **3 records with no run at all**: `_dynamic-runner-template.yml` and `gha-scan-job.yml`
  (both `workflow_call`, expected), and `resolver-step7-apply.yml` (real: a weekly APPLY job that
  has never executed). Eight other workflows first looked "never ran" only because the
  per-workflow query was rate-limited; re-querying them showed recent, successful runs
  (World-Class Intelligence, Weekly Exhaustive Stock Simulation, Weekly score quartile spread,
  Weekly Strategy Scorecard, weekly-scorecard, What Worked Active Picks Insights,
  Winner Pattern Precursor Scanner, Won PNL Contradiction Backfill).
- **29 workflows have no main-branch run among their last 10** — PR-only checks
  (Conflict Marker Check, DB Password Leak Guard, Secret Scan, masking-policy-lint,
  Tribunal Runtime Gate, Validation Gates, Quant Auditor, walkforward-gate), ops workflows that
  ran on `ops/*` branches, and dispatch-only jobs. Their state cannot be judged from main runs.
- **Duplicate producers**: `weekly-scorecard.yml` and `weekly-strategy-scorecard.yml` both exist
  and both run; one should be retired.
- **Stale > 7 days**: 5 sports workflows (16–23 d, already `disabled_manually`), Dependency Graph
  (17 d), Mermaid Test Deploy (18 d, tombstone), and five 172–190-day zombies
  (Real-Time Battle Test, DB Secret Scan, AI Tournament Pipeline, strategy_performance guard,
  Copilot cloud agent).
- **Tombstones** (records without a file, so they can only stay red): Mermaid Test Deploy,
  Ops - laptop SSH setup, Ops - laptop sshd in WSL + reverse tunnel.

## Queue cleanup performed

Deleted **45 runs** from `findtorontoevents_antigravity.ca` (all completed, none referenced by an
open investigation):

- 35 **cancelled** runs that were superseded by a later success of the same workflow — pure
  cancel-cascade noise (top producers: CI Tests, No stale DB passwords, Secret Scan, Claw deploy).
- 10 older **failed** runs of the three unfixable tombstones and Clear Channel Command, keeping the
  newest failure of each so the current state stays visible.

Deliberately **kept**: today's 27 failed runs (CI Tests ×11, Backtest Trades Import ×7,
DB Sync ×3, Claw ×3, plus one each of masking-policy-lint / Portfolio Trackers / crypto intraday /
QA Market Validation / Deploy Rise of the Claw Dashboard). They are today's evidence for active
flapping and would be needed to fix it.

No run belonging to another repo was touched.

## Still open (needs a human / another system)

1. Fix the `ejaguiar1_tvmoviestrailers` MySQL password → unblocks 2 workflows.
2. Discord: grant Manage Messages to the bot in channel `1476311595977150779` → unblocks Clear Channel.
3. Decide KIMI's cron semantics (validate/optimize are unreachable today).
4. Either implement `alpha_engine/value_resolver_runner.py` or disable the UEPS quarterly workflow.
5. Retire one of the two weekly scorecard workflows, and decide what `resolver-step7-apply.yml`
   (never run) and the 29 workflows with no main-branch run are supposed to do.
6. Cron-minute collisions remain (17–18 workflows share minute `:41`, 14 share `:35`, 12 share
   `:35`/`:41` per Q1) — the main driver of the 36 cancellations per 6.5 h.
7. CI Tests flapped 11 times this morning before going green; the log shows no failed step in the
   final success, so the flake is in the intermediate attempts.
