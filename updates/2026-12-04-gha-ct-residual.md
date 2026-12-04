# Copy Trader GHA residual (post-#1394 / #1400)

**Date:** 2026-12-04  
**Lane:** theorylab  
**Branch:** `theorylab/gha-ct-residual`

## Problem

After freshness watchdog (#1394) and `safe_commit_push` jitter/budget defaults (#1400),
`copy-trader-intelligence.yml` was still #1 at-risk for main push storms:

1. **Zero-row hide** — scrapers keep `continue-on-error: true`. Freshness only asks
   “touched this run or commit age &lt;7d”, so rewriting `bingx_picks.json` / `dex_picks.json`
   as `[]` still looks healthy.
2. **Directory `git add`** — the commit step’s allowlist was reset, then
   `safe_commit_push.sh` re-staged `copy_trader_intel/data/` (131 tracked files),
   widening conflict surface vs an explicit changed-path list.
3. **Freshness-only commits** — the watchdog always rewrites `source_freshness.json`,
   so a green run with **no producer delta** still forced an hourly rebase/push on the
   ~6GB tree.

Out of scope (not re-litigated): freshness age/mtime logic itself. Global
`concurrency: main-data-commit` remains unsafe (see prior handoff). Further
`MAX_TOTAL_SECONDS` raises do not fix rebase cost.

## Change

1. New step **Zero-row visibility (critical CT picks)** — `::warning` per empty
   critical picks list; hard-fail only if every critical picks file is `[]`
   (total scrape collapse). One dead exchange still does not block the others.
2. Commit step stages **only paths that differ from HEAD** (CT data diffs + owned
   alpha_engine portfolios), not the whole `copy_trader_intel/data/` tree.
3. **Skip commit/push** when the only dirty artifact is `source_freshness.json`.

## Large redesign (not in this PR)

Hourly batching / subsystem commit shards / girth off-main are documented in
`reports/gha_ct_rebase_partition_design_2026-12-04.md`. That is the real fix for
6GB rebase storms; this PR only removes avoidable CT-only noise and unmasks
zero-row sources.

## Verify

- `python3 -c "import yaml; yaml.safe_load(open('.github/workflows/copy-trader-intelligence.yml'))"`
- Extracted commit-step script: `bash -n`
- Next scheduled CT run: annotations for empty bingx/dex (or peers); no commit when
  scrapers/portfolios are byte-identical to HEAD except freshness.
