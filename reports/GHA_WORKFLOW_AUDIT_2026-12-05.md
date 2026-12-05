# GitHub Actions workflow audit — 2026-12-05

Scope: every workflow in `eltonaguiar/findtorontoevents_antigravity.ca`. Static parse of all
409 `.github/workflows/*.yml` (plus 12 `.yml.disabled` and 6 `.retired`/`.draft` siblings),
cross-checked against 1,000 real runs and one REST census of all 420 registered workflows.

Reproduce:

```bash
python3 tools/gha_workflow_audit.py --offline-matrix --matrix-out /tmp/wf_matrix.json
GH_TOKEN=$(gh auth token) python3 tools/gha_workflow_census.py \
  --repo eltonaguiar/findtorontoevents_antigravity.ca --workers 8 --out /tmp/census.json --print-summary
gh run list --limit 1000 --json workflowName,event,conclusion,createdAt
```

## 1. Shape of the repo

| Measure | Value |
|---|---|
| Registered with GitHub | 420 (407 active, 13 `disabled_manually`) |
| `.yml` files on disk | 409 — **0 parse errors** |
| With a `schedule:` trigger | 335 |
| With `workflow_dispatch` | 402 |
| With `push` | 51 |
| Job/workflow-level `continue-on-error` | 73 |
| `cancel-in-progress` set | 146 |
| Scheduled interval not derivable from the cron | 82 |

## 2. Throughput — the finding that outranks the rest

A `--limit 1000` run listing covers only **four hours** (09:12Z → 13:19Z). That is
**~250 runs/hour**. In those 4 hours:

- 834 success, **106 failure**, 36 cancelled, 12 skipped, 12 running.
- Only **205 of 420** workflows ran at all.

106 failures per 4 hours extrapolates to roughly **600 failed runs/day**. Most are individual
workflows failing on their own defects (see §5), not on infrastructure — but at 250 runs/hour
each failure competes for the same runner pool that the successful ones need. Two independent
workflows measure the symptom: `gha_queue_audit` and `gha_queue_and_failure_report` both exist
because queueing is a recurring complaint.

## 3. Cron collisions

25 scheduled workflows fire on minute **:00** — the slot GitHub itself documents as the busiest
and the one this repo's `tools/gha_stagger_minute_zero.py` exists to avoid. The gate passes
today only because it scopes itself to "hourly or faster"; every one of the 25 is daily or
weekly, and the gate exempts those as "pins".

| Minute | Scheduled workflows |
|---|---|
| :00 | **25** |
| :41 | 17 |
| :35 | 12 |
| :14 | 12 |
| :15 | 10 |
| :33 | 9 |
| :20 | 9 |
| :32 | 9 |

Identical cron strings shared by several workflows (so they always start together):

- `20 * * * *`, `24 * * * *` — 4 workflows each
- `40,10 * * * *`, `0 0 * * *`, `23 */6 * * *`, `0 6 * * 0`, `50 * * * *`, `40 */2 * * *`, `33 * * * *`, `13 * * * *`, `0 14 * * 0` — 3 each
- 20 more strings shared by 2 workflows

**Not changed here.** Moving daily pins off :00 is a policy decision the gate deliberately
declines to make; `python3 tools/gha_stagger_minute_zero.py` (no flags) would move 25 entries
across 20 files if that decision is taken. Doing it unilaterally would also rewrite 19 workflows
nobody asked about — which is exactly the mistake this audit is trying to avoid.

## 4. Workflows that cannot run unless a human clicks

**44** workflows are `workflow_dispatch`-only: no schedule, no `push`, no `pull_request`. They
are not dead code — several are deliberate runbooks (`ops-ftp-*`, `resolver-step*-*`,
`deploy-*` hotfixes) — but nothing verifies that the ones which are supposed to be automatic
still are. Full list is in `/tmp/wf_matrix.json` from the command above; the operational ones
worth a periodic smoke run are `db-credentials-test`, `docker`/`runner-smoke-test*`,
`ops-ftp-matrix`, `tribunal-runtime-gate`, `ueps_smoke_tests`.

## 5. Broken now (latest run failed, workflow active)

| Workflow | Latest | Event | Cause |
|---|---|---|---|
| Enhanced ML Crypto Train & Predict | 0.03 d | schedule | `No module named 'yfinance'` → "trained 0 models" → exit 1. **Fixed in this PR** |
| gha-quality-framework | 0.04 d | schedule | 1 NEW blocking violation: Q8 `hypothesis-registry-guard` job without `timeout-minutes`. **Fixed in this PR** |
| Forward Benchmark Ledger Refresh (Daily) | 0.19 d | schedule | not investigated |
| Refresh Movies Databases (50webs + GoDaddy) | 0.25 d | schedule | not investigated |
| Strategy Genome Evolution | 1.32 d | push on a feature branch | branch-only; needs a rebase |
| Clear Channel Command | 8.79 d | dispatch | needs a dispatch run to confirm |
| Ops - laptop sshd in WSL / Ops - laptop SSH setup | ~9.2 d | push on `ops/laptop-ssh` | branch-only |
| Won PNL Contradiction Backfill | 9.29 d | dispatch on `verify/self-hosted-routing` | branch-only |

## 6. Never run, or silent for months (state = ACTIVE)

- `Copilot cloud agent` — 193.7 d since last run
- `strategy_performance.json no-regression guard` — 191.7 d (a guard that has not run since 2026-05)
- `Dynamic Runner Template` — never
- `GHA scan job (reusable)` — never (reusable; correct if never called)
- `Resolver Step 7 — active_picks_sync APPLY` — never

3 workflows report `never_run`; 5 are stale beyond 14 days while still `active`. A guard that has
not executed in six months is indistinguishable from a guard that passes.

## 7. Naming and phantom runs

- **Duplicate `name:`** — `.github/workflows/edge-stability-daily.yml` (cron `18 1 * * *`) and
  `edge-stability-refresh.yml` (cron `0 0 * * *`) are both called "Edge stability refresh".
  Anything keyed by workflow name (census, ledgers, run matrices) merges them. Their own
  comments disagree with their crons ("00:30" vs `0 0`, "01:30 UTC" vs `18 1`). Left alone here
  because renaming re-keys every ledger row that references the name.
- **Phantom `Strategy Exploration (Scheduled)` runs** — 60 push-event failures between 06:57Z and
  12:52Z, all from the pre-fix invalid file (a comment-only `env:` block made the whole workflow
  unparseable, so GitHub recorded a run per push). Fixed on main in `53a3da2`; `cron` is now
  `12 */6 * * *`. Branches created before that fix still produce one phantom failure per push
  until they are rebased or deleted — not a new defect.

## 8. What was changed in this PR

1. `.github/workflows/hypothesis-registry-guard.yml` — added `timeout-minutes: 10` to the `ids`
   job. This was the single NEW blocking Q8 violation failing `gha-quality-framework`.
2. `.github/workflows/enhanced-ml-crypto.yml` — added `yfinance` to the dependency install.
   `requirements.txt` already pins `yfinance>=0.2.50`; the workflow simply never installed it,
   so the SPX/VIX external feature fetch failed and the run exited 1 with "trained 0 models".

Verified: `gha_quality_framework.py --check --no-runtime` → 90 blocking violations, **no NEW**
(the 90 are baseline-accepted); `actionlint -shellcheck=` clean; stagger gate rc=0; both files
parse.

## 9. Recommended next actions, in value order

1. Decide the minute-:00 policy: either extend the stagger gate to daily pins (and run the mover),
   or state in that tool why 25 daily workflows at the top of the hour is acceptable.
2. Re-enable the guard that has been dark for six months (`strategy_performance.json
   no-regression guard`), or delete it so the census stops counting it as protection.
3. Triage the two unexamined active failures (Forward Benchmark Ledger, Refresh Movies Databases).
4. Reduce absolute cron density: 250 runs/hour on a shared pool is why ~10 minute waits appear
   even for tiny jobs. Collapsing the hourly trackers into one job each is the only lever with
   real headroom.
