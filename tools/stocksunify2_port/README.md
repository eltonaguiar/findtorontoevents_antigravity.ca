# STOCKSUNIFY2 Ledger Port (tools/stocksunify2_port/)

This directory is an **in-repo port** of the STOCKSUNIFY2 scientific-ledger
generation pipeline so that the findtorontoevents_antigravity.ca monorepo owns
the generation itself instead of depending on the sibling repo
`eltonaguiar/STOCKSUNIFY2` pushing data into this repo cross-repo.

## Provenance

- **Origin repo:** `eltonaguiar/STOCKSUNIFY2` (shallow snapshot taken at port time).
- **Upstream workflow reproduced:** `.github/workflows/daily-audit.yml`
  (id 227749227, cron `0 21 * * 1-5`, Mon–Fri 21:00 UTC).
- **Upstream entrypoint:** `npm run generate` → `tsx scripts/generate-ledger.ts`
  (the `scripts/` root pipeline; `scripts/v2/` variants are not ported).
- **Ported files:**
  - `scripts/generate-ledger.ts` — daily ledger generator.
  - `scripts/lib/v2-engine.ts` — scientific pick engine (regime detection + 5 strategies).
  - `scripts/lib/strategies.ts` — scoring strategies (RAR/VAM/LSP/CANSLIM/AdversarialTrend).
  - `scripts/lib/stock-data-fetcher-enhanced.ts` — multi-provider fetcher (Yahoo → Polygon → Twelve Data → Finnhub).
  - `scripts/lib/stock-api-keys.ts` — provider key configuration.

## What changed vs upstream

1. **Output paths are now repo-root-relative.** Upstream wrote to
   `process.cwd()/data/...`; this port resolves paths from the module location
   (`__dirname` → repo root), so it writes to the monorepo's root
   `data/v2/` and `data/daily-stocks.json` regardless of where the runner's
   working directory is. Downstream consumers of those paths keep working.
2. **Secrets are read from the environment, never committed.** Upstream's
   `stock-api-keys.ts` contained live provider keys. This copy strips them and
   maps each key to a same-named environment variable (e.g. `FINNHUB_API_KEY`,
   `ALPHA_VANTAGE_API_KEY`, `POLYGON_API_KEY`, `TWELVE_DATA_API_KEY`).
   Yahoo Finance remains the free, keyless primary source.
3. **A new workflow** `.github/workflows/stocksunify2-ledger-port.yml`
   schedules generation in-repo (cron `0 21 * * 1-5` + `workflow_dispatch`),
   commits `data/v2/` + `data/daily-stocks.json`, and pushes via the repo's
   standard `safe_push.sh` path.
4. Only the daily ledger generation was ported. The weekly performance-verification
   workflow (id 227749228) was left in STOCKSUNIFY2.

## What it produces

- `data/v2/history/YYYY/MM/DD.json` — immutable per-day ledger.
- `data/v2/ledger-index.json` — last 31 entries.
- `data/v2/current.json` — live "current picks" pointer.
- `data/daily-stocks.json` — the `{ lastUpdated, totalPicks, stocks }` document
  that STOCKSUNIFY2 used to sync into this repo and that downstream consumers
  (audit dashboard, `tools/sync_stocksunify2.py`, etc.) read.

## Required secrets (owner must ensure these exist in repo settings)

The workflow references the following secrets; if absent the corresponding
provider source is skipped and the fetcher falls back to Yahoo Finance (free).
None of these should be hardcoded anywhere:

- `FINNHUB_API_KEY`
- `ALPHA_VANTAGE_API_KEY`
- `POLYGON_API_KEY`
- `TWELVE_DATA_API_KEY`
- `TIINGO_API_KEY`

GitHub's `GITHUB_TOKEN` (or `GH_PAT` if set) is used for the push.

## Follow-ups

1. **Retire the STOCKSUNIFY2 schedule** once this pipeline has run and been
   verified for a few trading days: disable/delete `daily-audit.yml` (and the
   cross-repo sync step that pushes into this repo) in
   `eltonaguiar/STOCKSUNIFY2`.
2. `tools/sync_stocksunify2.py` currently pulls `data/daily-stocks.json` from
   the STOCKSUNIFY2 repo's raw URL. After STOCKSUNIFY2 stops generating,
   point it at this repo's own `data/daily-stocks.json`.
3. Optionally port the weekly performance-verification pipeline in a follow-up.
