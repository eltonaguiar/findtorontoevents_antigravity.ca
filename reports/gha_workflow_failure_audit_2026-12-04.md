# GHA Workflow Failure Audit — 2026-12-04

**Author:** cursor-gha-review (gx10-c9b9)
**Scope:** all 414 workflow files in `eltonaguiar/findtorontoevents_antigravity.ca`
(401 active, 13 `disabled_manually`). Deep audit of the 41 workflows carrying job
failures + the 17 low-failure-rate workflows.
**Method:** `gh run list` per workflow for the 7-day window `2026-11-27T00:48Z →
2026-12-04T00:48Z`; failed step names from `gh run view --json jobs`; raw log text
from `gh api .../actions/jobs/<id>/logs`; artifact freshness from
`gh api .../commits?path=<f>&per_page=1`.

This round is **diagnosis with cited evidence**. No code changes shipped — per
`docs/AGENT_DIFF_FABRICATION_PATTERN_2026-05-31.md`, diff-production without quoting
pre-change lines verbatim measures ~9% trustworthy.

---

## Verdict: is anything "constantly skipped"?

**No.** Zero workflows are constantly skipped.

- No 0-job successes in the recent 200 runs.
- `AsterDEX Paper Trading` (47234419378) shows `skipped` — that is the only
  whole-run skip you see in the Actions UI, and it is intentional.
- Everything else that reads as "skipped" is a conditional *step* inside a job that
  did run.

## Verdict: is anything constantly failing?

Not constantly, but **five distinct failure classes** are producing ~70% of all red
runs, and they are all fixable. The highest raw failure-rate workflows
(`etf-trend-forward-month-end` 75%, `db-freshness-guardian` 63%,
`forward-observations-ingest` 54%) are **historical**: over the last 7 days those two
are 46/46 and 19/19 green. The reported percentages are lifetime averages, so they
overstate current pain.

---

## Root cause #1 — commit-step timeout (dominant, ~70% of failures)

The generator succeeds; the **commit/push step** fails or times out. Production
artifacts land, but the git ledger does not, so the next run rebases on stale state.

Cited evidence:

| Run | Workflow | Failing step | Log text |
|---|---|---|---|
| 47175552892 | `kalshi-snapshot` | `Commit snapshot (only when changed)` | *"has timed out after 11 minutes"* |
| 47220605224 | `etf-trend-forward-month-end` | `Commit the ledger record` | *"has timed out after 8 minutes"* |
| 47231721595 | `copy-trader-intelligence` | `Commit all data changes` | *"Commit/push budget 300s exhausted after 2 attempt(s)"* |
| 46581152456 | `gate-config-emit` | `Commit gate_config.json` | *"push failed after 5 attempts"* |
| 47161939601 | `qa-market-validation` | `Run QA ledger` | *"Could not push the QA artifact after 3 attempts; repo copy stays stale"* |
| 47183011940 | `regime-terminal` | `Commit regime state data` | push rejected |
| 47052978642 | `alpha-engine-live` | `Commit results` | push rejected |

Log excerpt from 47231721595 showing the loop:

```
=== Push attempt 1/5 ===
error: failed to push some refs to 'https://github.com/eltonaguiar/findtorontoevents_antigravity.ca'
hint: have locally. This is usually caused by another repository pushing to
hint: the same ref. If you want to integrate the remote changes, use
hint: 'git pull' before pushing again.
Push failed on attempt 1, backing off 3s...
=== Push attempt 2/5 ===
No new diff, but local HEAD is ahead of origin/main - retrying push of existing commit
Pre-push rebase failed or timed out, trying merge strategy...
error: failed to push some refs ...
##[error]Commit/push budget 300s exhausted after 2 attempt(s)
```

### Why — quantified

- **Repo size: 5,975,599 KB ≈ 5.98 GB** (`gh api repos/... --jq .size`).
- **Commits pushed in the last 12 hours:** 82, 98, 92, 100, 95, 100, 96, 100, 97, 100,
  100, 100 → **~2,400 commits/day**.
- **~30 scheduled workflows** all end by calling `.github/scripts/safe_commit_push.sh`
  against the **same branch (`main`)**.
- Each push runs `git pull --rebase --autostash --no-recurse-submodules origin main`
  on a 6 GB working tree (`safe_commit_push.sh:85`). Wall-clock for that rebase now
  exceeds the 300 s push budget / the action's 8–11 min `timeout-minutes`.

**The non-fast-forward rejection is the symptom. Rebase duration on a 6 GB tree is
the cause.**

### Fix, ranked

1. **Serialise the committers.** Put all ~30 data-committer workflows on one shared
   concurrency group:
   ```yaml
   concurrency:
     group: main-data-commit
     cancel-in-progress: false
   ```
   They already cannot succeed in parallel. Serialising removes the race entirely and
   cuts commits from ~2,400/day toward the number of distinct producers.
2. **Batch the commits.** One hourly aggregator that `git add`s every generated JSON and
   commits **once**, instead of 30 workflows each committing one file → 30 rebase
   cycles/hour.
3. **Stop merging append-only ledgers as text.** Add to `.gitattributes`:
   ```
   *.jsonl -text -diff -merge=ours
   ```
   Rebasing 6 GB with text merge for append-only files is pure waste.
4. **Only after 1–3 land**, revisit `GIT_NET_TIMEOUT` / push budget. Raising the timeout
   now just makes jobs slower without fixing the race.
5. **Repo-girth follow-up (separate PR).** `reports/` and `audit_dashboard/data/` are the
   bulk. They are append-only artefacts on a 6 GB history. Move to a `data` branch or
   GitHub Releases; do not let them accumulate on `main`.

---

## Root cause #2 — concurrency-cancel cascade (reads as "flaky")

`ci-tests.yml` 7-day: **success=51, failure=18, cancelled=29, running=2.**

Every push to a branch cancels the previous in-flight `CI Tests` — 29 of 100 runs were
cancelled mid-flight. The genuine assertion failures in run `47236754755`
(job `144717906968`, py3.12) are only **two**:

1. `tests/test_reports_json_parseable.py::test_parseable_artifact_inventory_is_pinned`
   ```
   AssertionError: 385 committed `reports/*.json` artifacts (source: git ls-files), pinned 383.
   assert 385 == 383
   ```
   Self-referential pin test: it reddens CI every time a legitimate artefact is added.
   Commit `18:16Z "ci: re-pin artifact inventory to 385"` already fixes it on `main`;
   the failure above came from a branch predating that commit.

2. `tests/test_gha_pull_ledger.py::test_recent_surfaces_a_peer_sweep_under_a_different_key`
   ```
   assert rows[0]["state"] == "fresh"
   AssertionError: assert 'stale' == 'fresh'
   ```
   **Real flake** — it asserts on live wall-clock freshness, so it fails whenever no
   recent peer sweep exists in the window.

### Fix

- Inject a deterministic clock into (2) (freeze time / seed a synthetic ledger
  timestamp) instead of asserting against live freshness.
- For (1), generate `PARSED_ARTIFACT_COUNT` in the same step that enumerates the
  artefacts, so a new report can never redden CI.

---

## Root cause #3 — silent-failure masking (the "green but did nothing" class)

Static counts across the 403 files in `.github/workflows/`:

| Pattern | Occurrences |
|---|---|
| `continue-on-error: true` | **310** |
| `\|\| true` | **769** |
| `\|\| echo` (swallow) | **543** |
| `git add ... \|\| true` | **307** |

Top maskers: `sports-betting-refresh.yml` (41 `continue-on-error`),
`audit-dashboard.yml` (35), `social-prediction-tracker.yml` (29),
`worldclass-intelligence.yml` (18), `alpha-engine-live.yml` (11 + 13 `|| true`).

`git add X || true` means: if the generator did not produce `X`, the step still exits 0
and the run goes **green having committed nothing**.

### This is not theoretical — measured dead `git add` lines

> **CORRECTION (2026-12-04T01:10Z).** An earlier version of this section claimed
> `active_picks.json` and `scan_metadata.json` were *"frozen since 2026-05-25"*. **That was
> wrong and is retracted.** Those dates came from `gh api .../commits?path=<f>` responses
> that were returning HTTP 500/502 at the time — a failed lookup is not evidence of
> staleness. Both files are in fact **gitignored by design** (`.gitignore:326`
> `**/data/active_picks.json`) and were never tracked. Verified with local git against
> `origin/main`, not the API.

`copy-trader-intelligence.yml` is **green 79 times in 7 days** (19 fail / 79 success) and
runs hourly. It carries **6 dead `git add -f … 2>/dev/null || true` lines** (of 30 in the
step). Verified with `git cat-file -e origin/main:<path>` and
`git rev-list --count origin/main -- <path>`:

| File | Tracked? | Commits | Last update | Why the `git add` is dead |
|---|---|---|---|---|
| `data/active_picks.json` | **no** | — | — | `.gitignore:326 **/data/active_picks.json` — gitignored by design |
| `data/scan_metadata.json` | **no** | — | — | gitignored by design |
| `data/aggregator_trader_database.json` | yes | **1** | 2026-12-02T04:25:57Z | **No writer exists anywhere in the repo** |
| `data/unified_trader_research.json` | yes | **1** | 2026-12-02T04:25:57Z | writer `unified_trader_research.py` exists but **no workflow invokes it** |
| `data/bitget_picks.json` | yes | **1** | 2026-12-02T04:25:57Z | frozen at its seed commit |
| `data/variation_active_picks.json` | yes | **1** | 2026-12-02T04:25:57Z | frozen at its seed commit |

For contrast, the same step's live lines are genuinely healthy:

| File | Commits | Last update |
|---|---|---|
| `data/okx_trader_profiles.json` | 37 | 2026-12-03T23:26:20Z |
| `data/bybit_picks.json` | 37 | 2026-12-03T23:26:20Z |
| `data/consensus_active_picks.json` | 37 | 2026-12-03T23:26:20Z |

So the correct reading is **not** "half the pipeline died in May". It is narrower:
four `git add` lines stage files that nothing regenerates, and two more fight
`.gitignore`. `|| true` is what kept that invisible — the step would have reported the
same success either way. The **mechanism** (RC#3) is proven; the earlier *magnitude* was
overstated.

### Other freshness checks (verified, all healthy)

| Artifact | Commits | Last update |
|---|---|---|
| `audit_dashboard/data/strategy_funnel_data.json` | 46 | 2026-12-03T23:35:39Z |
| `audit_dashboard/data/pick_summary_stats_48h.json` | 20 | 2026-12-03T22:07:42Z |
| `alpha_engine/data/copy_trader_patterns.json` | 37 | 2026-12-03T23:26:20Z |
| `reports/peer_claim_verification_latest.json` | 1 | 2026-12-02T04:25:57Z (weekly cron — expected) |

`audit_dashboard/data/dashboard_data.json` is **not on main** — it is generated and
deployed, not committed. Not a defect.

### Fix

Replace the swallow with an explicit assertion on the files the workflow claims to
produce:

```bash
# before
git add -f copy_trader_intel/data/active_picks.json 2>/dev/null || true

# after
[ -f copy_trader_intel/data/active_picks.json ] || { echo "::error::generator did not produce active_picks.json"; exit 1; }
git add -f copy_trader_intel/data/active_picks.json
```

If a file is genuinely retired, **delete the `git add` line** rather than leaving a
no-op that signals success. Keep `continue-on-error` only on genuinely optional external
scrapers, and keep the existing `::warning::` annotations on those.

---

## Root cause #4 — `if:` step guards that silently disable the whole payload

`if:` counts across the workflows: 116 `always()`, 24 `failure()`, 11 `success()`, plus a
long tail of `steps.<id>.outputs.<x> == 'true'` gates. Most are legitimate. Four are not.

### 4a. Two workflows exist only to print a "module missing" warning

| Workflow | Gate | Module status |
|---|---|---|
| `swing_screener_daily.yml` | `if: steps.runner_check.outputs.module_exists == 'true'` | `alpha_engine/swing_screener_runner.py` — **does not exist** |
| `value_resolver_quarterly.yml` | same | `alpha_engine/value_resolver_runner.py` — **does not exist** |

Verified: neither file exists in the working tree **and** neither is on `origin/main`
(`gh api .../git/trees/main?recursive=1`). Last run of `swing_screener_daily.yml` reports
`success` with the *entire payload skipped*:

```
run-swing-screener: SKIPPED STEPS = [Run swing screener | Pick count summary]
value_resolver_quarterly: SKIPPED STEPS = [Run value resolver | Closure breakdown summary]
```

This is at least **honest** — the workflow writes `::warning::` and puts
"This is the expected opt-in sidecar state until the runner is wired" in the job summary.
But a green scheduled workflow whose only output is a warning is pure noise in the
Actions list, and it counts as "healthy" in any green-rate metric.

**Fix:** either delete both workflows until the runners land, or (better) keep them but
fail with `::error::` when `module_exists == 'false'` **and** the module was expected to
ship by a recorded date. A workflow whose sole purpose is to announce it cannot run
should not be green.

### 4b. `ml-model-autotraining.yml` has never trained a model

The gate is reasonable on its face (`if: steps.check.outputs.needs_training == 'true'`).
The problem is its **input**. Run `47177729774`:

```
Total resolved signals: 4
Insufficient data: 4/50 signals
```

All ten downstream steps skip:
`Train ML Consensus Model | Train Signal Quality Models | Generate ML Performance Report |
Write model metadata (A4.1) | Install SHAP + matplotlib (A8.1) | Generate SHAP report |
Model regression gate (A3.1) | Commit trained models | Upload models as artifacts |
Notify Discord`

And the models it would produce are absent from the repo entirely — neither
`signal_aggregator/models/ml_consensus_latest.pkl` nor `forward_testing/models/tp_hit_model.pkl`
is in the working tree or on `origin/main`.

Why 4 signals? The trainer reads `forward_tracking.db`, a **gitignored** sqlite file
(`.gitignore: **/*.db`) that it pulls from the `forward-tracking-db` artifact of the last
green `forward-tracking-v2.yml` run. That artifact holds 4 resolved rows. Meanwhile the
live alpha engine is reporting **501 closed picks** (commit `23:30Z`:
*"ALPHA ENGINE [2026-12-03 23:30 UTC] - 8 active, 501 closed (WR:34%)"*).

So the ML trainer is reading a near-empty side-channel instead of the real closed-pick
ledger. It is not "waiting for data" — there are 501 closed picks it cannot see.

**Fix:** point the gate at the real ledger. Either
(a) have `forward-tracking-v2.yml` export from the production closed-pick table into the
sqlite artifact instead of whatever it does today, or
(b) read the closed picks from the DB / `audit_dashboard/data/*.json` directly.
Until then this workflow will stay green and produce nothing, forever — which is the
worst combination: it *looks* like a working ML pipeline on the Actions page.

---

## Root cause #5 — six "active" workflows whose files no longer exist

The most literal form of "constantly skipped". These are listed as **`active`** by the
Actions API and occupy space in the workflow list, but **their YAML is not on `main`**, so
they can never be triggered again.

| Workflow (API name) | Path | State | Last run | File present? |
|---|---|---|---|---|
| `Workflow lint (actionlint)` | `.github/workflows/workflow-lint.yml` | **active** | 2026-12-02T16:25:07Z | **no** — only on `origin/buffy/rescue-tmp-gha-20261202` |
| `Ops - ARM64 fleet validation` | `.github/workflows/ops-arm64-fleet-validation.yml` | **active** | 2026-11-26T08:23:32Z | **never in git** |
| `Ops - laptop SSH setup` | `.github/workflows/ops-laptop-ssh-setup.yml` | **active** | 2026-11-26T08:07:33Z | **never in git** |
| `Ops - laptop sshd in WSL + reverse tunnel` | `.github/workflows/ops-laptop-ssh-tunnel.yml` | **active** | 2026-11-26T08:14:06Z | **never in git** |
| `Ops - laptop WSL authorise desktop key` | `.github/workflows/ops-laptop-wsl-addkey.yml` | **active** | 2026-11-26T08:15:21Z | **never in git** |
| `Ops - laptop WSL probe` | `.github/workflows/ops-laptop-wsl-probe.yml` | **active** | 2026-11-26T08:10:11Z | **never in git** |

Method: for every workflow path returned by
`gh api repos/.../actions/workflows?per_page=100&page=1..5` (414 entries), checked
`[ -f "$path" ]` in a clean `origin/main` checkout, then confirmed with
`git log --all -- <path>` and `git branch -r --contains`.

Findings:

- **`workflow-lint.yml` is the important one.** It exists in full on
  `origin/buffy/rescue-tmp-gha-20261202` but was never merged back. Its last successful
  run was 2026-12-02T16:25:07Z — the same afternoon a GHA-touching PR series landed. So
  **the repo's own actionlint gate has been dark since 2026-12-02**, which is precisely
  when workflow edits most needed linting.
- **The five `ops-*` workflows were never committed to this repo at all.** All five ran
  inside a 16-minute window on 2026-11-26 (08:07–08:23Z), then vanished. They look like
  files created on a throwaway branch (or via the UI) that was deleted after use. Two of
  them failed on that final run, so the SSH/WSL bootstrap they describe may genuinely be
  unfinished. Confirm intent, then either restore or delete them from the Actions list.
- `DB Secret Scan` and `Mermaid Test Deploy` are also file-absent but correctly marked
  `disabled_manually`, so they are not a problem.

**Why this matters for the green-rate question:** these six can never run, yet they are
`active`. Any dashboard that counts workflows or measures coverage from the Actions API
is silently over-counting by six, and the actionlint gate it thinks exists has been off
for two days.

**Fix:** restore `workflow-lint.yml` (do this first — it is the guard that would have
caught several of the other findings), and resolve the five `ops-*` entries.

### Restoring the gate exposed 9 more defects — all now fixed

Restoring the file alone would have shipped a gate that **fails on its first run**,
which is how gates get disabled within a week (the restored file says exactly this in
its own header). Re-running `actionlint 1.7.7` against the tree found 9 real errors that
accumulated during the two dark days:

| Count | Error | Cause | Fix |
|---|---|---|---|
| 8 | `[runner-label] label "gx10" is unknown` | 8 `ops-*.yml` workflows use `runs-on: [self-hosted, gx10]`; `gx10` is the operator's own box label | new `.github/actionlint.yaml` declaring the label |
| 1 | `[expression] property "generate-report" is not defined` | `automated-reporting.yml`'s *Generate report* step had **no `id`**, yet line 423 reads `steps.generate-report.outputs.signals_count` — and the step really does write `signals_count` to `$GITHUB_OUTPUT` at line 275. **Every Discord notification was reporting a blank signal count.** | added `id: generate-report` |

Renaming `gx10` in 8 workflows instead of declaring it would have broken the runner match
on the `gx10-c9b9` box. The four `queue:` errors the gate's header describes were already
fixed on 12-02 and do not reappear.

Separately, the gate's **second step** is a hard `--verify` on
`tools/gha_stagger_minute_zero.py`, which had also been dropped from `main` along with
`tools/gha_queue_scheduled_runs.py` — so the gate would have died with `can't open file`.
Both restored, and 6 crons that had regressed to minute 0 while unwatched were staggered
off it:

```
backtest-and-deploy.yml             0 */4 * * 0,6        -> 54 */4 * * 0,6
crypto-winner-scan.yml              0 */6 * * *          -> 2 */6 * * *
gainer-predictor.yml                30,0 * * * *         -> 30,3 * * * *
meme-scanner.yml                    0 */2 * * *          -> 4 */2 * * *
                                    0 */3 * * *          -> 4 */3 * * *
torontoevent-backtest-and-deploy    0 */4 * * 0,6        -> 22 */4 * * 0,6
                                    */15 14-21 * * 1-5   -> 7-59/15 14-21 * * 1-5
```

Daily and weekly pins were deliberately left alone — the gate exempts them because they
have the rest of the hour to themselves.

### Verified in real CI, not just locally

PR #1387, workflow `Workflow lint (actionlint)`:

| Commit | Content | Result |
|---|---|---|
| `6b8fa920` | restore the file only | **failure** — 8 × `gx10` runner-label errors |
| `7459e261` | restore + the 9 fixes above | **success** |

The passing run's own log:

```
scheduled crons that can still fire at minute 0: 0
##[warning]One or more scheduled workflows still use cancel-in-progress: true.
           Advisory only, merge is not blocked.
```

So the gate is back **and green**, and it has already demonstrated it catches things. The
advisory third step stays non-blocking by design.

---

## Per-workflow verdicts (41 with failures)

7-day window `2026-11-27 → 2026-12-04`.

### HIGH (≥40% lifetime failure rate) — fix first

| Workflow | Lifetime % | 7-day (S/F/C) | Verdict |
|---|---|---|---|
| `etf-trend-forward-month-end.yml` | 75% (8 runs) | 3/2/1 | Commit-step timeout → RC#1 |
| `deploy-movies-status-oracle.yml` | 75% (4) | 1/1/0 | Manual dispatch only; not scheduled |
| `fetch-movies-v3.yml` | 67% (18) | 6/1/0 | **Real & separate** — `Refresh and verify both database hosts` (50webs + GoDaddy FTP/DB), not git |
| `db-freshness-guardian.yml` | 63% (124) | 46/0/0 | **Historical** — currently 46/46 green |
| `optimize-score-thresholds.yml` | 60% (5) | 6/1/0 | `Commit updates` → RC#1 |
| `forward-observations-ingest.yml` | 54% (28) | 19/0/0 | **Historical** — currently 19/19 green |
| `db-sync-to-mirror.yml` | 50% (12) | 4/8/1 | **Real & separate** — see below |
| `sign-coherence-gate.yml` | 50% (6) | 3/5/0 | **Real gate trip** — see below |
| `gate-config-emit.yml` | 50% (6) | 3/5/0 | `push failed after 5 attempts` → RC#1 |
| `backtest-trades-import.yml` | 41% (17) | 9/7/0 | Dispatch-retry storm on 12-02; green since |
| `workflow-lint.yml` | 40% (10) | 6/4/1 | Only fires on GHA-touching PRs; repo was actively editing GHA on 12-02 → self-testing |

`db-sync-to-mirror` — run `46798851780`:
```
##[error]Import user cannot write 7 of 8 exported databases on torontoevent.net:
         deals, events, favcreators, memecoin, news, sportsbet, stocks
##[error]Grant the import user write access on the mirror server (cPanel / MySQL grants),
         then re-run. Nothing was exported.
```
**Needs a cPanel/MySQL grant, not a code change.** This is the one failure class that
no amount of CI engineering fixes.

`sign-coherence-gate` — run `46578166289`:
```
##[error]Sign-flip count regressed: 1 > 0 baseline. The resolver corruption is growing.
```
Working as designed; green 3/3 since 2026-12-02.

### MEDIUM (15–35%)

| Workflow | Lifetime % | 7-day (S/F/C) | Verdict |
|---|---|---|---|
| `kalshi-snapshot.yml` | 35% (17) | 25/1/1 | `Commit snapshot` 11-min timeout → RC#1 |
| `qa-market-validation.yml` | 33% (89) | 76/22/2 | Push after 3 attempts → RC#1 |
| `index-creator-content.yml` | 25% (4) | 7/0/0 | **Historical** — green 7/7 |
| `copy-trader-intelligence.yml` | 24% (119) | 79/19/2 | Push budget exhausted → RC#1; also the RC#3 poster child |
| `alpha-engine-live.yml` | 24% (46) | 69/2/13 | `Commit results` → RC#1 + concurrency-cancel |
| `ci-tests.yml` | 21% (163) | 51/18/29 | → RC#2 |
| `gha-quality-framework.yml` | 20% (15) | 28/2/0 | Minor |
| `audit-dashboard.yml` | 19% (27) | 49/1/2 | The single failure is the **blocking anti-overfit gate** firing on a real regression (working as designed). But it is also the #2 silent-failure masker (35 `continue-on-error`) |

`audit-dashboard` failure `46881775636`, step
`Anti-overfit GATE (blocking — fails only on regression vs the previous audit)` — this
is a *good* failure. Do not silence it.

### LOW (<15%) — mostly expected

| Workflow | Lifetime % | 7-day (S/F/C) | Verdict |
|---|---|---|---|
| `gha-summary-report.yml` | 14% (14) | 28/0/0 | Green 28/28 |
| `pod-emission-audit.yml` | 13% (8) | 12/3/0 | 2 of 3 were PR-branch iterations |
| `ci.yml` | 12% (203) | 93/7/0 | Failures cluster on push events concurrent with main writes |
| `alpha-engine-fast.yml` | 12% (86) | 98/0/2 | Essentially healthy |
| `deploy-riseoftheclaw.yml` | 8% (141) | 95/4/1 | **106 `\|\| true` in the file** — deploy can succeed with files missing. Deserves its own audit |
| `pages-build-deployment` | 5% (75) | — | GitHub-managed, 3 jobs, not ours |

### Second batch (17 low-rate workflows) — all currently GREEN, no action

`coinglass-scanner`, `gha-health-audit`, `gha-failure-digest`, `portfolio-trackers`,
`crypto-intraday-sim`, `copy-trader-forward-test`, `forward-tracking-v2`,
`volatile-alt-scanner`, `obi-snapshot`, `torontotoevent-rapid-validation`,
`outcome-resolver`, `torontoevent-backtest-and-deploy`, `ops-log-audit`,
`actions-failure-guardian`, `claudes-test-portfolios`.

Two carry one historical commit-step failure each — `regime-terminal` (47183011940) and
`masking-policy-lint` (47207297210, *"fail only on NEW silent maskers"*) — both instances
of RC#1/RC#3, both green now.

Notable: `masking-policy-lint` already exists specifically to catch new silent maskers.
It should be extended to flag *count increases* per file, not just new masker files.

---

## Recommended landing order

1. Shared `concurrency: main-data-commit` group on the ~30 data committers (RC#1, step 1)
   — biggest win, smallest diff, `.github/` only.
2. `git add X || true` → `[ -f X ] || exit 1` for the copy-trader pipeline (RC#3) — and
   prune the six retired `git add` lines.
3. `.gitattributes` for `*.jsonl` (RC#1, step 3).
4. Clock-inject the `test_gha_pull_ledger` freshness assertion (RC#2).
5. Auto-generate `PARSED_ARTIFACT_COUNT` (RC#2).
6. Repo-girth PR: move `reports/` + `audit_dashboard/data/` off `main` (RC#1, step 5).

`db-sync-to-mirror` needs a human with cPanel access — tracked separately, not a CI fix.