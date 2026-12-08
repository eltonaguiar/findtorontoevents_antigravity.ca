# GHA review — final verification (2026-12-08T22:30Z)

Closer card: `t_a4d309cd`. This is the only card in the cycle allowed to call the estate
"reviewed", so every claim below is tied to a run id and a quoted log line or a step-level
API read. Where a fix is **not landed on `main`**, it is marked as such instead of being
counted green.

- Repo: `eltonaguiar/findtorontoevents_antigravity.ca`
- `origin/main` at verification time: `b9db37ee9` (gx10 fetch 22:27Z)
- Tracker snapshot: `sqlite3 .backup` taken over ssh from
  `~/findtorontoevents_antigravity.ca/reports/gha_tracker/gha_job_tracker.sqlite3`
  at **2026-12-08T22:24Z** (tracker `last_run` 22:21:20Z, 4,053 run rows).
  The live file was not read.
- Local copy: `cache/scratch/gha_final/snap_20261208T2224Z.sqlite3`
- Post-snapshot live drift was checked against the Actions API (last check 22:29Z).
- Method note: the shared PAT's core REST quota was exhausted (0/5000) during the run, so
  per-run step reads used (a) the tracker DB, (b) the tracker's stored job logs on gx10
  (`reports/gha_tracker/logs/<run_id>/<job_id>.log.gz`), and (c) the anonymous API while it
  lasted. No figure below is inferred from a non-executed job.

---

## 1. Estate verdict (fresh snapshot, 22:21:20Z)

Registry: **438 rows = 420 live workflow files on `main` + 14 ghost rows + 4 dynamic
pseudo-entries** (dependabot ×2, pages, copilot).

| bucket | all 438 rows | live 420 only |
|---|---|---|
| success | 388 | 379 |
| failure | 6 | **1** (`quan-engine-live`) |
| cancelled | 3 | 3 |
| skipped | 1 | 1 |
| in-flight / queued | 32 | 32 |
| no run at all | 8 | 4 (all `workflow_call`-only) |

The 6 failures are 5 ghosts + 1 live workflow:
`db-secret-scan` (file deleted), `mermaid-test-deploy` (deleted),
`ops-laptop-ssh-setup` (deleted), `ops-laptop-ssh-tunnel` (deleted),
`weekly-stock-simulation` (renamed `.disabled`), and **`quan-engine-live`** (live, new red at
22:16:56Z). Ghost rows can never turn green — the fix is deleting the tracker rows, not code.

The 8 no-run rows are legitimate: `_schedule-fields.yml`, `gha-scan-job.yml`,
`_dynamic-runner-template.yml`, `resolver-step7-apply.yml` (dispatch-only) + the 4 pseudo-entries.

### Delta vs the 2026-12-08T20:50Z snapshot

Task baseline: **395 success / 16 failure / 5 cancelled / 1 skipped / 21 no-run** (438 rows).

| bucket | 20:50 (task baseline) | 22:21 (fresh) | change |
|---|---|---|---|
| success | 395 | 388 | −7 |
| failure | 16 | 6 | **−10** |
| cancelled | 5 | 3 | −2 |
| skipped | 1 | 1 | 0 |
| no-run | 21 | 8 | −13 |
| in-flight | 0 | 32 | +32 |

Recomputing the 20:50 cut from *this* DB gives 398/15/6/1/9-no-run/9-in-flight: the difference
from the task's 395/16/5/21 is tracker backfill since 20:50 (12 collection-gap paths got their
runs, and in-flight was not a bucket then). Both agree on the direction: **21 "no-run" → 8 real
no-run, 13 ghosts → still red, failures collapsed.**

Live-workflow transitions in the window (16 red/cancelled at 20:50):
15 resolved — `automated-reporting`, `backfill`, `clear-channel-command`, `etf-forward-tracker`,
`gha-quality-framework`, `gha-summary-report`, `money-ready-snapshot`, `mutation-lab`,
`obi-snapshot`, `signal-recorder`, `smart-money-tracker`, `worldclass-intelligence`,
`wsl-runner-manager` → green; `eq-forward-tracker` failure → cancelled (different defect, see §2);
`queue-reaper-selftest` cancelled → cancelled (0-job harness, by design).
1 did **not** resolve: **`ci-tests`** (still failing, §3).

### Post-snapshot drift (22:24–22:29Z) — changes the verdict

Two more live workflows are red on `main` after the snapshot was taken:

- **`workflow-lint`** — green at 21:56:59Z and 22:12:21Z, **red at 22:14:58Z** (run 48174283757,
  step *Pin floor ratchet*), and red earlier at 22:02:25Z (run 48171906304, step *Contract test —
  the queue exemption set equals the queue users*). The actionlint step itself now passes; two
  adjacent gates in the same job are red. Its newest concluded run is a `cancelled`
  (concurrency) at 22:25:34Z.
- **`ci-tests`** — failing step 13 on `main` at 22:02:25Z and again on a `main` dispatch at
  22:10:47Z (run 48173506223, both legs). Not fixed.

So the live red set at 22:29Z is **3**: `quan-engine-live`, `ci-tests`, `workflow-lint`.

---

## 2. Final table — workflow → before → after

`landed` = the fix commit is an ancestor of `origin/main` (checked with
`git merge-base --is-ancestor` on gx10). Runs marked **branch** are verification dispatches on
PR branches and are *not* counted as estate evidence.

| workflow | before (run, failing step) | after (run, conclusion, that step) | landed | residual risk |
|---|---|---|---|---|
| `gha-quality-framework` | 48129000161 failure — *Gate on NEW blocking violations (baseline)* ("10 NEW of 89") | **48160131098 success** (main, 21:00:02Z) — *Gate on NEW* → success; log: `--check (baseline): 0 NEW blocking violation(s) of 77 total`, `exit 0`, plus `SELF-TEST PASS` | **yes** (`6fe0e4bc`) | none observed; next cron 00:13Z |
| `gha-summary-report` | 48135287854 failure — *Commit summary artifacts* (push budget 1500s exhausted) | **48160140991 success** (main, 21:00:05Z) — *Commit summary artifacts* → success; log: `Pushed d74822bb1 on index-only attempt 1`, then origin/local timestamp equality check passes | **yes** (`6fe0e4bc`) | none observed; next cron 00:50Z |
| `workflow-lint (actionlint)` | 48102295972 / 48102292047 failure — actionlint `if-cond` constant-false in `db-backup-email.yml` | **48170898865 success** (main, 21:56:59Z) and **48173799953 success** (main, 22:12:21Z) — actionlint job green | **yes** (`7cc34301`) | **workflow is red again on adjacent gates**: 22:02 *Contract test (queue exemption set)*, 22:14:58 *Pin floor ratchet* → §3 |
| `gha-job-census` | 48160136216 failure — *Commit the census and the ledger* (helper called with no args → exit 2, 0s) | **48168564354 success** (main ancestor `5447355e2`, 21:44:19Z) — log: `[main e87f1e03] chore(gha): job census 2026-12-08T21:45Z`, `Pushed successfully on attempt 1` | **yes** (`7cc34301`) | first cron tick after the fix is 00:41Z; only a dispatch has been observed |
| `eq-forward-tracker` | 47997149507 failure — *Replay rules, fill panel, emit forward observations* (gap-through-stop filled at stop; EQ-04 mean 1.3945 vs hub 1.3423) | **48168566690 cancelled** (branch `7d0c9e3bf`, 21:44) — replay gate itself passed: `EQ-04: replay n=218 (hub 218) OK`, `EQ-05: replay n=405 (hub 405) OK`, then hung in *Commit state…* until the 25-min timeout | **yes** (`ea7770abd`, merged 22:03:06Z) | **no run on `main` since the merge** (next cron 12-09T05:47Z); the commit-step hang is a new defect (card `t_4b9cf0ae`), so a schedule run may still be cancelled |
| `etf-forward-tracker` | 47996598990 failure — same *Replay rules…* step (stale-hub race) | **48168581966 success** (branch, 21:44) — all steps green, replay OK | no code change | newest **main** run is still the 05:44 failure; first post-fix main observation is 12-09T05:43Z |
| `backfill` | 48132615132 cancelled — uncapped `git pull --rebase` in commit step, 32.9 min | **48165446148 success** (main ancestor `837d2e4b2`, 21:27:44Z) — *Run backfill for missing sources* executed, no failed step | **NO** (PR #1644 open, mergeable) | root cause unlanded: recurrence on the next slow `main` push; next cron 00:34Z |
| `signal-recorder` | 48144022597 cancelled — same unbounded pull, 27.9 min | **48167217745 success** (main, `8fa2a9425`, 21:37Z scheduled run) | **NO** (PR #1644) | hourly cron 23:33Z will exercise it; fix not landed |
| `money-ready-snapshot` | 48006222230 cancelled — `timeout 75 git pull … \| sed` held by `git-remote-https` | **48165414919 success** (main ancestor `837d2e4b2`, 21:27:34Z); **48168237110 success** on the PR branch (21:42) | **NO** (PR #1644) | daily cron 06:52Z |
| `mutation-lab` | 48132240019 cancelled — same class, promote step | **48167084243 success** (main, `99a871e36`, 21:36Z scheduled run, 11/11 jobs); branch 48169575440 success (promote 95s) | **NO** (PR #1644) | next cron 00:31Z |
| `wsl-runner-manager` | 48072872087 failure — *manage-runner / Checkout* (doomed checkout) | **48165216814 success** (main, `b0111cbf9`, 21:26Z) but **`manage-runner` was SKIPPED — only `check-status` ran**; the fixed path is green only on the PR branch (48168243155) | **NO** (PR #1644) | **blind on `main`**: dispatch-only workflow; the Checkout fix has not executed on main |
| `ci-tests` | 48146690991 failure — *13. Run all tests (gating — known-drift quarantined)*, both legs (DSR BOND/ETF window + `test_forward_progress_carries_both_counts`) | **48173506223 failure** (main dispatch `016da8249`, 22:10:47Z), both legs, **same step 13**; 48171906394 also failure at 22:02 | **NO** — PR #1656 is now CONFLICTING/DIRTY (was mergeable); #1665 (open) fixes only the horizon-stamp fixture in `tests/test_cost_readers_fail_loud.py`, not the DSR baseline test | **estate stays red**; the DSR fix is verified only on branch `a7fe1955f` (run 48168732737 success) |
| `alpha-engine-live` (#1645) | findings family: read `data/active_picks.json`, so 3 steps scored/enriched nothing (50 findings) | no run since merge (last 48153850394 success 20:26:49Z) | **yes** (`0abb5e71f`, 21:25:05Z) | first post-fix run due 00:25Z |
| `torontoevent-backtest-and-deploy` (#1645) | scikit-learn missing → 24 findings | **48170285777 success** (main, `08d618515`, 21:53:37Z); 48168663591 success 21:44:52Z | **yes** | fix is absence-of-findings, not a step flip; no step assertion available |
| `backtest-and-deploy` (#1645) | `_symbol_to_yf` turned `ZW=F` into `ZW=F-USD` | 48164959807 success 21:25:09Z; 48168663446 success 21:44:52Z | **yes** | same: behavioural, no gating step |
| `deploy-riseoftheclaw` (#1645) | coinglass premium requested from spot hosts | 48170359373 success 21:54:01Z; 48173601684 success 22:11:17Z | **yes** | ditto |
| `torontoevent-deploy-riseoftheclaw` (#1645) | `live_scanner.py` `ALPHA_ENGINE` import | 48168663748 success 21:44:52Z; 48169834387 success 21:51:10Z | **yes** | ditto |
| `forward-tracking-v2` (#1645) | `transaction_costs` import from non-existent dir (0.007 fallback) | **48166051460 success** (main, `293408635`, 21:30:57Z) | **yes** | ditto |
| `coinglass-scanner` (#1645) | premium index from spot hosts | **48166879461 success** (main, `9cdafbcd4`, 21:35:14Z) | **yes** | ditto |
| `automated-reporting` | 48102292752 failure = push run on a PR branch (false red) | **48168590856 success** (branch dispatch 21:44); last main scheduled run 48022467452 success | n/a (no code change) | main cron 08:40Z tomorrow |
| `smart-money-tracker` | 48102277933 false red (branch push) | **48168597774 success** (branch); main scheduled 48049172980 success 11:22Z | n/a | main cron 12-09T11:20Z |
| `worldclass-intelligence` | 48102287384 false red (branch push) | **48168606221 success** (branch); main scheduled 48050435286 success 11:30Z | n/a | main cron 12-09T11:30Z |
| `worldclass-pipeline` | 48102289921 false red (branch push) | **48157445404 success** (main schedule 20:45:42Z) and **48168614995 success** (branch, 7/7 jobs) | n/a | main cron 12-09T20:45Z |
| `clear-channel-command` | 48072975550 failure — Discord 403 MANAGE_MESSAGES | 48174718291 / 48174926668 **success** (dispatch, 22:17–22:18Z) | no code change | external permission; any agent can't fix; still unverified against a real clear |

---

## 3. Regressions and new reds

| workflow | class | evidence |
|---|---|---|
| `smart-picks-tracker` | **regression** (green → cancelled) | 48153501287 success 20:25Z → **48164781835 cancelled 21:34:29Z**, log: `Rebase failed or timed out…` / `Pre-push rebase failed or timed out…` / `##[error]The operation was canceled.` — same commit-push contention class PR #1644 addresses; `cancel-in-progress: false`, so this is a job-level timeout, not a concurrency replacement |
| `workflow-lint` | **regression** (fixed step green, workflow red again) | green 21:56:59Z (48170898865) and 22:12:21Z (48173799953) → **48174283757 failure 22:14:58Z**, step *Pin floor ratchet (no pin below its floor; floor not stale)*; earlier 48171906304 failure 22:02:25Z, step *Contract test — the queue exemption set equals the queue users* |
| `ci-tests` | **not fixed** | 48173506223 failure 22:10:47Z on `main`, step 13 both legs; PR #1656 flipped to CONFLICTING |
| `quan-engine-live` | **new red** (was in-flight at 20:50) | **48174648881 failure 22:16:56Z**, step *Verify audit trail persisted to MySQL*: log `MySQL verification: {'status': 'partial', 'expected': 5, 'rows': 4, 'reasons': ['expected 5 rows, found 4']}` → `##[error]Process completed with exit code 2` |
| `eq-forward-tracker` | **still red, new shape** | 48168566690 cancelled 22:09:38Z in *Commit state + observations* after the replay gate passed (25-min job timeout) |

`queue-reaper-selftest` cancelled (47993546618) is not a regression: 0 jobs, pending replaced by
the next dispatch, harness working as designed.
`clear-channel-command`, `ops-laptop-ssh-*` were external/retired, not code regressions.

---

## 4. Blind-gate check

A step that prints nothing on success is not evidence. For every workflow claimed green above,
either a quoted log line proves the gate executed, or the entry is marked *unproven*.

| workflow | gate step | proof it executed | next fire within 24h |
|---|---|---|---|
| `gha-quality-framework` | *Gate on NEW blocking violations (baseline)* | `--check (baseline): 0 NEW blocking violation(s) of 77 total`, `exit 0`; self-test lines `Q9..Q11: PASS`, `SELF-TEST PASS` | 12-09T00:13Z ✔ |
| `gha-summary-report` | *Commit summary artifacts* | `Pushed d74822bb1 on index-only attempt 1`; origin/local timestamp equality enforced (`::error::Summary artifact not committed to origin/main` not raised) | 12-09T00:50Z ✔ |
| `gha-job-census` | *Commit the census and the ledger* | `[main e87f1e03] chore(gha): job census 2026-12-08T21:45Z`, `create mode … gha_job_census.json`, `Pushed successfully on attempt 1` | 12-09T00:41Z ✔ (first cron since the fix) |
| `eq-forward-tracker` | *Replay rules, fill panel, emit forward observations* | `EQ-04: replay n=218 (hub 218) end=2026-11-25 (hub 2026-11-25) OK`; `EQ-05: replay n=405 (hub 405) … OK` | 12-09T05:47Z ✔ |
| `etf-forward-tracker` | *Replay rules…* | same run shape, all steps success on branch 48168581966 | 12-09T05:43Z ✔ |
| `backfill` | *Run backfill for missing sources* | step executed and concluded success in 48165446148 (no failed step in the job) | 12-09T00:34Z ✔ |
| `mutation-lab` | *promote / Commit picks* | 11/11 jobs success in 48167084243 incl. `promote` → `Commit picks` | 12-09T00:31Z ✔ |
| `money-ready-snapshot` | *Generate money-ready snapshot* + *Commit snapshot + archive* | both steps present and success in 48165414919 | 12-09T06:52Z ✔ |
| `signal-recorder` | *record-signals* | job success on a scheduled `main` run (48167217745) | 12-08T23:33Z ✔ |
| **`wsl-runner-manager`** | *manage-runner* | **UNPROVEN on main** — 48165216814 ran only `check-status`; `manage-runner` was `skipped`. Green only on branch 48168243155 | dispatch-only; no cron |
| `alpha-engine-live` | scoring steps (no gate) | **UNPROVEN** — no run since the 21:25Z merge | 12-09T00:25Z ✔ |
| `torontoevent-backtest-and-deploy` | none (findings family) | workflow success at 21:53:37Z; the defect was silent, so green is weak evidence | 12-09T00:22Z ✔ |
| `automated-reporting` | none | main schedule 48022467452 success; next run is the real proof | 12-09T08:40Z ✔ |
| `smart-money-tracker` | none | main schedule 48049172980 success | 12-09T11:20Z ✔ |
| `worldclass-intelligence` | none | main schedule 48050435286 success | 12-09T11:30Z ✔ |
| `worldclass-pipeline` | none | main schedule 48157445404 success 20:45Z | 12-09T20:45Z ✔ |
| **`ci-tests`** | *Run all tests* | **FAILS** — 22:10:47Z on main, both legs | n/a (push-triggered) |

All 13 scheduled workflows listed above have a cron fire inside the next 24h, so every
"fixed" claim is observable by 12-09T22:30Z at the latest.

---

## 5. Residual risk / what is not green

1. **PR #1644 (cancelled-ops fixes) is not merged.** `backfill`, `signal-recorder`,
   `money-ready-snapshot`, `mutation-lab`, `wsl-runner-manager` are green on `main` only because
   the self-heal ran; the unbounded-push root cause is still on `main`, and `smart-picks-tracker`
   reproduced it at 21:34Z. Until #1644 lands, treat this family as "green by luck".
2. **PR #1656 (ci-tests DSR fix) re-conflicted** and was not merged; `ci-tests` is red on `main`
   at HEAD (`48173506223`). #1665 (branch `fix/ci-gate-queue-and-horizon`, commit `380330c7e`) fixes
   only the horizon-stamp fixture (`test_cost_readers_fail_loud.py`); the DSR-baseline test and
   `test_forward_progress_carries_both_counts` are untouched, so step 13 stays red.
3. **`workflow-lint` is red again on `main`** for two gates the actionlint fix did not touch
   (*pin floor ratchet* at 22:14:58Z, *queue exemption contract test* at 22:02:25Z). Its newest
   concluded run is cancelled, so the dashboard can read "cancelled" rather than "failure".
4. **`quan-engine-live` is the only live failing workflow in the snapshot** and it is a real gate:
   MySQL audit verification expected 5 rows, found 4. It intermittently passes on attempt 2, so
   the tracker's run-level `success` can hide a failed attempt.
5. **`eq-forward-tracker` commit-step hang** (card `t_4b9cf0ae`) can cancel the fix's first
   scheduled run at 05:47Z; the replay gate itself is proven.
6. **Tracker hygiene**: 14 ghost rows (5 permanently red) should be deleted from the tracker, and
   the census must read "latest run" per branch (PR #1664) — otherwise 4 false reds will recur.
7. Not verified green: `clear-channel-command` (Discord permission is external), `wsl-runner-manager`
   manage path on `main` (blind), `alpha-engine-live` (no post-merge run yet).

## 6. Verdict

**The estate is not fully green, and this card does not claim it is.** At 22:29Z on `main`:
**3 live workflows red** (`ci-tests`, `workflow-lint`, `quan-engine-live`), **2 cancelled**
(`eq-forward-tracker` commit hang, `smart-picks-tracker` push-contention timeout), **32 in flight**,
**379 live workflows green**, **0 unexplained no-run**. 13 ghosts remain in the tracker and are not
estate defects. Two of the cycle's fixes are verified green on `main` with executed gate output
(`gha-quality-framework`, `gha-summary-report`, plus `gha-job-census`), five are green only through
branch verification because their PR is unmerged (#1644), and one (`ci-tests`) is unfixed on `main`.

---

## Addendum (22:45Z, post-publication re-check)

- `workflow-lint`'s queued run **48176360093 concluded `failure` at 22:26:20Z** — after the
  snapshot used above. Its newest concluded run is therefore a failure (not the 22:25:34Z
  cancellation), and the "red again after being fixed" finding stands with a second red run.
- `ci-tests` run 48178353667 (push, 22:37:26Z) was in progress at 22:45Z; there has been **no green
  `ci-tests` run on `main` since 21:43Z**. The red finding is unchanged.
- `eq-forward-tracker` still has **no run on `main` after the 22:03:06Z merge** (API check 22:45Z);
  its newest main run is the 05:48:36Z failure. First post-fix observation remains 12-09T05:47Z.
- `quan-engine-live` unchanged: 48174648881 `failure` 22:16:56Z.
