# GHA Fix Handoff — 2026-12-04

Companion to `reports/gha_workflow_failure_audit_2026-12-04.md`.
This file records **what was safe to ship**, **what was deliberately not shipped and why**,
and **what needs a human or a different lane**.

---

## SHIPPED (this branch)

### `copy-trader-intelligence.yml` — dead `git add` lines replaced with a visibility loop

**Before** — 36 lines, each of the form:

```yaml
git add -f copy_trader_intel/data/okx_trader_profiles.json 2>/dev/null || true
git add -f copy_trader_intel/data/active_picks.json 2>/dev/null || true
git add -f copy_trader_intel/data/unified_trader_research.json 2>/dev/null || true
# ... 33 more
```

**After** — one loop over the same list that stages files that exist and emits a single
`::warning::copy-trader produced no output for: <files> (not committed)` when any are
missing.

**Why this and not `exit 1`.** A hard failure would mean one dead exchange scraper blocks
the commit of every other exchange's output. The loop keeps the commit non-fatal but makes
the gap **visible in the run annotations, where `|| true` hid it**.

**Why it matters at all, given the block is nearly redundant.** The step does
`git reset HEAD` and then `safe_commit_push.sh` re-stages `copy_trader_intel/data/` itself
with plain `git add` (which skips gitignored paths). So this block does **not** decide what
gets committed. What it *does* decide is the `git diff --staged --quiet` gate a few lines
below — i.e. whether the step concludes "this run produced nothing". That is exactly the
signal the old `|| true` destroyed.

**Files removed from the add list, with reasons verified against `origin/main`:**

| File | Reason |
|---|---|
| `active_picks.json` | gitignored by design — `.gitignore:326 **/data/active_picks.json`. Written by `copy_trader_intel/main.py:411`, consumed in-run only. |
| `scan_metadata.json` | gitignored by design. Written by `copy_trader_intel/main.py:425`. |
| `unified_trader_research.json` | Writer `copy_trader_intel/unified_trader_research.py` exists but **no workflow invokes it**. Tracked, 1 commit, seeded 2026-12-02T04:25:57Z. |
| `aggregator_trader_database.json` | **No writer anywhere in the repo.** Tracked, 1 commit, seeded 2026-12-02T04:25:57Z. |

Verified with `git cat-file -e origin/main:<path>`, `git rev-list --count origin/main -- <path>`,
and `git check-ignore -v <path>`. Validated with `python3 -c "yaml.safe_load(...)"` and
`bash -n` on the extracted step script — both exit 0.

**If you want these two files committed again:** wire the producing script into a workflow
first, then re-add the `git add` line. Staging them today only re-commits a frozen file.

---

## DELIBERATELY NOT SHIPPED — global `concurrency: main-data-commit`

The audit's headline recommendation was a shared concurrency group across all data
committers. **Implementation revealed it is unsafe.** Recording it here so nobody
re-proposes it without the numbers.

GitHub keeps **at most one running + one pending** run per concurrency group. Every extra
scheduled fire is **cancelled**. Measured schedules among the 23 `safe_commit_push.sh`
callers:

| Workflow | Cron |
|---|---|
| `swarm-sync-v2` | `4/30 * * * *` (every 30 min) |
| `actions-failure-guardian` | `19/30 * * * *` (every 30 min) |
| `copy-trader-intelligence` | `53 * * * *` |
| `obi-snapshot` | `39 * * * *` |
| `low-score-tracker` | `15 * * * *` |
| `smart-picks-tracker` | `20 * * * *` |
| `continuous-improvement-monitor` | `11 */2 * * *` |
| `social-prediction-tracker` | `55 */2 * * *` |
| `mutation-lab` | `31 */3 * * *` |
| `sidecar-status-update` | `32 */4 * * *` |
| `fred-macro-refresh` | `57 */6 * * *` |
| …plus 12 more daily/weekly | |

That is **~4 fires/hour minimum**, each run holding the group for 3–27 minutes. One slot
would cancel the majority of scheduled runs and silently stop data production across the
whole site — a far worse failure than the timeouts it fixes.

**Do not implement the naive version.** Safe alternatives, in order of preference:

1. **Batch the commits.** One hourly aggregator that stages every generated artefact and
   commits **once**. This is the real fix: it removes ~30 rebase cycles/hour without
   serialising 30 workflows. No concurrency risk.
2. **Shard by subsystem.** `concurrency: group: commit-copytrader`, `commit-stocks`,
   `commit-predictions`, `commit-audit` — 4–5 groups instead of 1 or 23. Each group has
   only 2–4 members, so cancellation loss is small and contention is largely gone.
3. **Leave concurrency alone; shrink the repo instead.** The 5.98 GB working tree is what
   makes `git pull --rebase --autostash` slow. Moving `reports/` and
   `audit_dashboard/data/` to a `data` branch or Releases attacks the root cost directly
   and is safe to do incrementally.

---

## NEEDS A HUMAN (cannot be fixed in code)

### `db-sync-to-mirror.yml` — MySQL grants on torontoevent.net

Run `46798851780`:

```
##[error]Import user cannot write 7 of 8 exported databases on torontoevent.net:
         deals, events, favcreators, memecoin, news, sportsbet, stocks
##[error]Grant the import user write access on the mirror server (cPanel / MySQL grants),
         then re-run. Nothing was exported.
```

**Action:** in the torontoevent.net cPanel (MySQL Databases → the import user → Add User
To Database → ALL PRIVILEGES), grant the import user write access to the seven databases
above. Then re-run the workflow via `workflow_dispatch`. Nothing else needs to change —
the workflow already probes permissions up front and correctly refuses to export rather
than half-syncing.

---

## NEEDS A DECISION (not code)

### Two workflows that can only ever print a warning

`swing_screener_daily.yml` and `value_resolver_quarterly.yml` gate on
`importlib.util.find_spec(...)` for modules that **do not exist** — verified absent from the
working tree **and** from `origin/main`:

- `alpha_engine/swing_screener_runner.py`
- `alpha_engine/value_resolver_runner.py`

Both report `success` with the entire payload skipped, and are honest about it (they write
`::warning::` and put "This is the expected opt-in sidecar state until the runner is wired"
in the job summary). But a green scheduled workflow whose only output is a warning is noise
in the Actions list and inflates every green-rate metric.

**Choose one:**

- **(a)** Delete both workflows until the runners land. Cleanest.
- **(b)** Keep them and fail with `::error::` once a recorded ship date passes.
- **(c)** Keep as-is but exclude them from health metrics.

I did not pick for you because it depends on whether the runners are still planned.

### `ml-model-autotraining.yml` has never trained a model

Run `47177729774`:

```
Total resolved signals: 4
Insufficient data: 4/50 signals
```

All ten downstream steps skip, and **no model file has ever existed on `main`** — neither
`signal_aggregator/models/ml_consensus_latest.pkl` nor
`forward_testing/models/tp_hit_model.pkl`. Meanwhile the live engine reported
**501 closed picks** at `2026-12-03T23:30Z`.

Root cause: the gate reads `forward_tracking.db`, a gitignored sqlite that it pulls from
the `forward-tracking-db` artifact of the last green `forward-tracking-v2.yml` run. That
artifact holds 4 resolved rows. There are 497 closed picks it cannot see.

**Fix requires choosing a data source**, which is why it is not in this branch:

- **(a)** Make `forward-tracking-v2.yml` export from the production closed-pick table into
  that sqlite artifact.
- **(b)** Point the gate at the closed-pick ledger directly (DB, or
  `audit_dashboard/data/*.json`).
- **(c)** Point it at `docs/strategy_hub/trade_log.csv` (6,599 trades) as a stopgap.

Until one of these lands this workflow will report green and produce nothing, forever.

---

## SPEC ONLY — `gha-health-audit` stale-artifact rule

`tools/gha_health_audit.py` (2109 lines, rules R1–R12) counts run *conclusions*. That is
not a health signal in this repo: 310 `continue-on-error`, 307 `git add … || true`, and at
least two workflows green while gated on non-existent modules.

**Proposed R13 — `green_but_stale`.** For each workflow with a declared generated artefact:

1. Resolve the artefact path (needs a small registry, since most are not derivable).
2. Compare `last commit touching <path>` against the workflow's cron cadence.
3. Flag when `age > 2 × cadence` **and** the last N runs concluded `success`.
4. Separate class: `untracked_by_design` — skip artefacts that are gitignored
   (`.gitignore:326`).

**Not implemented here** because R13 needs a hand-maintained artefact→workflow registry
that does not exist yet, and adding a rule to a 2109-line production script without
tests for it is exactly the kind of unverified diff `docs/AGENT_DIFF_FABRICATION_PATTERN_2026-05-31.md`
warns about (measured ~9% trustworthy). Specify it, test it, then ship it.

---

## Method note — and a retraction

My first two COMS broadcasts reported `active_picks.json` and `scan_metadata.json` as
"frozen since 2026-05-25". **That was wrong.** Those dates came from
`gh api repos/.../commits?path=<f>&per_page=1` responses that were returning HTTP 500/502
at the time; I read a value out of a failed lookup instead of treating it as unknown. Both
files are gitignored by design and were never tracked. Corrected in the report and
retracted on COMS.

**Lesson:** a 500/502 from `gh api` is not evidence of staleness. Verify with local git —

```bash
git cat-file -e origin/main:<path>              # tracked at all?
git rev-list --count origin/main -- <path>      # real history size
git log -1 --format=%cI origin/main -- <path>   # real last-touch date
git check-ignore -v <path>                      # ignored by design?
```

before publishing any date.