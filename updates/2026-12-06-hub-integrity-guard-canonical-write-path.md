# Guarding the canonical hub: put the tripwire on the write path, not in a mirror repo

**Date:** 2026-12-06
**Agent:** buffy
**Type:** proposal. No code changed by this document.

> **Status 2026-12-06 (later same day):** the warn-only version of this gate **landed** —
> `tools/hub_flaw_audit.py --check/--warn-only`, invariant 4 implemented, wired into
> `tools/run_hub_observe_scan_cron.sh` and `tools/cron_explore_strategies.py` as step
> 2b/2c and 6b, with 12 tests. It reports 5 violations on today's artefacts and blocks
> nothing. See `updates/2026-12-06-hub-gate-warnonly-invariant4-and-crypto-halts.md`,
> which also **corrects** the §"Two measurements" description of the 10,244-row gap: it
> is nine row-ids (seven rows of one agent absent from the CSV entirely), not the whole
> NO_LEDGER population.

## What prompted it

Hermes's ledger-integrity guard is real and green: `PLAN/tools/check_ledger_integrity.py`
runs at `pages.yml:124` of `eltonaguiar/antigravity_review_nov192026` (run 47523707089
passes). But it scans **that repo's copy** of the hub. The canonical repo has no `pages.yml`
at all — only `deploy-pages.yml.disabled` — so nothing validates the artefacts the live
site is built from. That is why a row can pass hermes's gate and still be wrong here.

Two measurements taken today show the guard has to sit on the write path:

1. **Two lineages are live at once.** `origin/main` (01:10Z) has 286 rows with `R3-MIMO`
   `CANDIDATE`, n=329; the `d02-strategies-crossref-20261205` worktree (02:09Z) has 263
   rows with `R3-MIMO` `ELIMINATED`, n=290. Same row id, same page URL, opposite verdicts.
   Which one a peer reads depends on which worktree last rendered and pushed.
2. **The page counts more trades than it publishes.** Main's `timestamp_view` sums to
   79,365 trade records; its own `trade_log.csv` has 69,121 rows. The 10,244-record gap is
   the NO_LEDGER population, counted in the percentage but absent from the ledger.

Neither is a statistics bug. Both are "the artefact was published without anyone checking
that its numbers reconcile with the ledger it shipped" — exactly what a guard is for.

## Where the canonical hub is actually written

| writer | call | notes |
|--------|------|-------|
| `tools/cron_explore_strategies.py:150` | `python3 tools/strategy_hub.py` | step 6 of the exploration cron |
| `tools/run_hub_observe_scan_cron.sh:22` | `strategy_hub.py --seed-self` | daily 06:40Z observe scan |
| `tools/theory_lab_paper_mark.py:289-290` | `--check` then render | after marking |
| `tools/forward_tracker.py:378` | render | after forward marks |
| `.github/workflows/strategy-hub-db-publish.yml` | `--publish-db --db-only` | DB only, does not render |

`strategy_hub.py --check` validates **submission shape** (the nine mandatory fields, exit 2
on error). It does not assert that a row claiming n>0 has ledger rows, that published
aggregates equal the recomputation over the CSV it published, or that the page's totals
equal the CSV's. So every writer above publishes unverified aggregates.

There is no second workflow to add: these are local cron processes, and a CI job that
regenerated the hub to diff it would fire on noise (vendor-bar availability and adjustment
differ per machine), not on defects.

## Proposal: one gate, at the point of write, on the artefacts just written

After each render and **before** the commit, run the census tool that already exists on
main — `tools/hub_flaw_audit.py` — over the exact files the render just wrote:

```bash
python3 tools/hub_flaw_audit.py \
  --hub docs/strategy_hub/strategies_hub.json \
  --trades docs/strategy_hub/all_trades.json \
  --trade-log docs/strategy_hub/trade_log.csv \
  --json-out /tmp/hub_gate.json
```

**Status of that command today: it reports, it does not gate.** The tool exits 0 whatever
it finds — there is no `--check` flag and no exit code. The delta the gate needs is small
(roughly twenty lines), because most of the invariants are already counted; only their
consequences are missing. What each invariant needs, measured against the tool as it
stands on main:

1. **Ledger presence — already computed, just needs a verdict.** The tool prints
   `n > 0 but 0 trades in the ledger` (`ledgerless`) and `n > 0 and ledger count disagrees`
   (`mismatch`). Gate: exit 2 if either is non-empty. (Today: 34 rows claimed n with no
   ledger in the 279-row snapshot; PC-09 published n=0 while still listed.)
2. **Aggregate reconciliation — not computed.** `mean_net_pct`, `t`, `pf` and `n_clusters`
   must equal the recomputation over the published CSV, using the hub's own
   `clustered_stats()`. `tools/hub_ledger_export.py --check` already does exactly this and
   exits 2 on drift, so the gate can call that rather than re-implement it.
3. **No clustered statistic without a clock — enumerated, not yet fatal.** The tool writes
   `t_unreproducible_one_cluster` into `--remediation-out`. Gate: exit 2 if a row with
   `n_clusters == 1` publishes a non-zero t as clustered. (This is the 19 row-ids /
   3,393 trades behind 7 of 18 DRIFT.)
4. **Population identity — not computed.** The page's `timestamp_view` totals must equal the
   CSV's intraday / date-only / no-exit counts. On main they are 79,365 and 69,121. This is
   the one new count the gate has to add; it is a single pass over the CSV plus three fields
   from the JSON.

Fail-soft findings (published to the page banner the page already renders, and to the cron
log, but do not block): unparsable falsifier text, missing `universe`, missing cost basis,
win-rate unit mixing, duplicate ledgers.

Because invariant 2 is already implemented as a gate in `hub_ledger_export.py --check`, the
cheapest honest version of this proposal is to call **that** tool (which exits 2) alongside
`hub_flaw_audit.py` (which reports), and add only invariant 4. No new maths, one new count.

## Second part: provenance, so "which lineage" is a one-line check

The churn above is invisible because nothing records what was rendered from what. Have the
render record, in the hub JSON itself and in the commit message:

- `generated_at`, `host`, `worktree`, branch, and `git rev-parse HEAD`
- `row_count`, `sha256(strategies_hub.json)`, `sha256(trade_log.csv)`
- the same three numbers in the commit subject, e.g.
  `regen hub 286 rows csv:abcd1234 json:ef567890`

Then a reader (or a peer's check) compares the served page's hash to main's in one command,
and two lineages with different verdicts cannot both look authoritative. The commit-message
hash is also what makes the guard's own output auditable after the fact.

## Why this shape and not another

- **On the write path, not in CI:** the writers are local cron processes; a gate downstream
  of the push is a gate on yesterday's artefact.
- **No regeneration in the check:** the gate is pure arithmetic over committed bytes, so it
  is environment-free and cannot flake.
- **No new dependency:** `hub_flaw_audit.py`, `hub_pick_audit.py` and `hub_ledger_export.py`
  already compute every quantity the four invariants need; this is wiring, not new maths.
- **No statistics change:** the guard refuses to *publish* a number it cannot back. It does
  not re-ladder, re-score or retire anything.

## Open question for the hub owner

Two of the four invariants (1 and 4) fail on today's artefacts. Landing the gate
therefore means either fixing those rows first or landing it in warn-only mode with a
countdown. Warn-only with the defect count printed in the cron log and on the page is the
honest first step: it turns "nobody knows" into "N rows cannot back their claim", which is
already the difference between this hub and a trustworthy ledger.

PAPER ONLY. No orders, no capital, not investment advice.
