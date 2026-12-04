# Design: partition Copy Trader / data commits off the 6GB rebase path

**Date:** 2026-12-04  
**Lane:** theorylab  
**Status:** design only — not implemented in `theorylab/gha-ct-residual`  
**Context:** post-#1394 (CT freshness + 900s budget), post-#1400 (safe_commit jitter/defaults)

## Verdict

Small CT residuals (zero-row visibility, skip freshness-only pushes, narrow staging)
are shipped separately. **They do not solve the #1 at-risk class:** every successful
data writer still runs `git pull --rebase --autostash` against a ~6GB `main` under
~2,400 commits/day. Raising `MAX_TOTAL_SECONDS` again only lengthens dying jobs.
A **partitioned / batched commit path** is required.

## Why CT stays #1

| Factor | Detail |
|---|---|
| Job weight | Scrapers 28–43m, then commit under contention |
| Tree | `copy_trader_intel/data/` ≈ 131 tracked JSON; CT is one of many writers |
| Shared paths | `audit-dashboard.yml`, `polymarket-signals.yml`, `alpha-engine-live.yml`, `copy-trader-forward-test.yml` also touch CT/polymarket JSON |
| Concurrency today | `group: copy-trader-intel` / `cancel-in-progress: false` — correct for CT alone; does not serialize vs other workflows |
| Rejected idea | Global `concurrency: main-data-commit` — GitHub keeps 1 running + 1 pending; ~4 fires/hour × 3–27m hold → mass schedule cancellation (see `reports/gha_fix_handoff_2026-12-04.md`) |

## Options (ranked)

### A. Hourly data-commit aggregator (preferred)

1. Producer workflows (CT, smart-picks, OBI, …) write artifacts to the runner workspace
   and upload a **named artifact** (or push to an orphan `data/inbox/<workflow>/<run>`
   ref) — **no push to `main`**.
2. One workflow `data-commit-hourly.yml` (`cron: '5 * * * *'`, concurrency group
   `main-data-commit` with **only this job** in the group) downloads inbox artifacts,
   stages once, one `safe_commit_push` to `main`.
3. Effect: ~30 rebase cycles/hour → **1**. CT scrape can still run hourly; only the
   git write is batched.

**Risks / mitigations**

- Artifact retention & size limits → keep JSON only; expire 24h.
- Partial inbox (CT late) → aggregator commits what arrived; late producers land next hour.
- `[skip ci]` retained on the aggregator commit message.

### B. Subsystem commit shards (4–5 groups)

```yaml
concurrency:
  group: commit-copytrader   # CT + forward-test + polymarket writers
  cancel-in-progress: false
```

Sibling groups: `commit-stocks`, `commit-predictions`, `commit-audit`, `commit-misc`.
Each group has 2–4 members → cancellation loss stays small; cross-group races remain
but CT no longer fights smart-picks on the same lock.

**Does not** remove rebase cost on 6GB; only reduces simultaneous CT-adjacent writers.

### C. Girth off `main` (complementary)

Move append-only bulk (`reports/`, large `audit_dashboard/data/` snapshots) to:

- a `data` branch / separate data repo, or
- GitHub Releases / object storage with pointers on `main`

Shrinks every `pull --rebase` for **all** writers. Incremental; can proceed in
parallel with A or B.

### D. Explicit non-goals

- Do **not** reintroduce global serialize across all ~30 writers.
- Do **not** treat further budget inflation as the design.
- Do **not** re-litigate freshness mtime vs commit-age (shipped in #1394).

## Recommended sequence

1. Land small CT residual PR (`theorylab/gha-ct-residual`) — noise + zero-row unmask.
2. Prototype **A** behind `workflow_dispatch` for CT-only (CT uploads artifact; aggregator
   optional) — measure rebase count and push-failure rate for 48h.
3. Expand aggregator allowlist to other high-churn writers.
4. Start **C** on `reports/` independently (docs + path moves).

## Acceptance criteria (when implementing A)

- CT scheduled run success no longer requires a `main` push when the aggregator is green.
- Measured `safe_commit_push` invocations/hour on `main` drop by ≥50% for the migrated set.
- No increase in cancelled CT scrapes (`cancel-in-progress` stays false on the scrape job).
- Zero-row + freshness gates still run on the **scrape** job (fail before artifact upload).

## References

- `reports/gha_workflow_failure_audit_2026-12-04.md` — RC#1 rebase on 6GB
- `reports/gha_fix_handoff_2026-12-04.md` — why global concurrency was not shipped
- `updates/2026-12-04-gha-ct-freshness-watchdog.md` — #1394
- `updates/2026-12-04-gha-ct-residual.md` — small residual shipped alongside this design
