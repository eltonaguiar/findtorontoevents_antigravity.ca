# Recurring per-asset-class ML/trading scan - recon, gap analysis and design

**Date:** 2026-12-03
**Scope:** recon + design + shared scaffolding. No live trading, no scanners/trainers run,
no existing files modified, nothing pushed.
**Related:** [`2026-12-03-extensive-scan-protocol.md`](2026-12-03-extensive-scan-protocol.md),
[`drafts/asset-class-ml-scan.yml.draft`](drafts/asset-class-ml-scan.yml.draft),
[`../trading_scan/asset_class_scan.py`](../trading_scan/asset_class_scan.py).

---

## 1. Task A - pages that combine live picks

Search covered `dashboard_data.json`, `picks_now`, `hub`, `/audit/`, `combined_book`,
`active_picks`, `recent_closed` across HTML/JS (canonical trees only; `.kilo/worktrees/`
copies excluded as duplicates).

| Page | Picks shown | Data source(s) | Live prices / PnL vs live market? | Generated or hand-maintained |
|---|---|---|---|---|
| `audit_dashboard/index.html` (and `template.html`, 19k lines) | **All systems combined**, per pick, with asset-class tabs | `audit_dashboard/data/dashboard_data.json` (25 MB), `audit/data/dashboard_data.json`, `audit/data/stock_prices.json`, `strong_signals.json`, `ueps_picks.json`, `alpha_engine/data/active_picks.json`, `theory_portfolios.json` | **Yes** - JS fetches live prices: Forex fetcher (line ~4267), Stock/ETF/Futures fetcher reading `stock_prices.json` (~4426-4741), with a >50% sanity check vs entry (4375) | **Generated**: `index.html` is built from `template.html` by the audit-dashboard pipeline; data refreshed by GHA every 15 min (button tooltip, line 1775) |
| `picks_now.html` (1,061 lines) | Curated "money-ready" picks, single-source flagged | `data/picks_now.json`, `money_ready_verdict.json` | Partial - shows entry/TP/SL and says "PF/DSR UNKNOWN ... needs live PnL tracking" (line 717) | Hand-maintained page, data-driven |
| `hub/index.html` (4,361 lines) | **All systems combined** (alpha_engine, breakout_arena A/B/C, mercury2, KIMI, claude_gainer, crypto_ml_edge, crypto_signal_engine, ...) | ~20 per-system `active_picks.json` / `closed_picks.json`, `cross_aggregation/data/super_signals.json`, `data/systems_manifest.json` | Shows `realized_pnl_pct` / `unrealized_pnl_pct` / `pnl_pct` per pick (lines 2521-2527); no live price fetch seen | Hand-maintained, reads per-system files |
| `cross_aggregation/index.html` (1,273 lines) | Cross-system consensus picks + per-system leaderboard | 12+ system `active_picks.json`, `cross_aggregation/data/price_snapshot.json`, `consensus_outcomes.json`, `/data/aggregated_picks.json` | **Yes** - "Live" and "P&L" columns for consensus, leaderboard and all-picks tables (lines 192, 206, 227, 526) | Hand-maintained |
| `dashboard/index.html` (4,221 lines) | Combined picks across ML battleground systems, breakout arena, alpha_engine, claude_gainer | Same family of `active_picks.json`/`closed_picks.json` plus `backtest_forward_correlation.json`, `claude_performance.json`; links raw GitHub files | Aggregates PnL; no independent live-price fetch | Hand-maintained; companion `generate_dashboard.py` / `backtest_dashboard.py` |
| `updates/unified-dashboard.html` | Combined view of alpha_engine, KIMI, claude_gainer, ml_crypto_predictor | `active_picks.json`, `KIMI_RISEOFTHECLAW/data/live_signals_now.json`, `scan_runs.json`, `training_summary.json` | PnL display, no live fetch | Hand-maintained |
| `updates/ml-picks-dashboard.html` | ML-only live picks | `antigravity_ml_live_picks.json`, `antigravity_ml_performance.json`, `walk_forward_results.json` | Performance file, not live prices | Hand-maintained |
| `mercury2/index.html`, `crypto_roocode/index.html`, `quan_engine/dashboard/index.html`, `genome/dashboard/index.html`, `findforex2/portfolio/index.html`, `findcryptopairs/pump-watch.html` | Per-system dashboards (not combined) | per-system `active_picks.json`, `closed_picks.json`, `scan_summary.json`, ... | Mostly ledger PnL | Hand-maintained |

Notes:
- `combined_book/` is a **Python sleeve/ledger engine** (`combiner.py`, `gates.py`,
  `simulator.py`, ...), not an HTML page. It is the natural source for a *combined book*
  but has no UI.
- `TORONTOEVENTS_ANTIGRAVITY/index.html` (the main site) has no picks UI - its `combined`
  matches are event-filter code. It is not a picks page.
- **Asset-class view exists but only as display.** `audit_dashboard/template.html` has an
  `asset_class_health` panel and `EQUITY`/`OTHER`/`UNKNOWN` labels, but no per-class
  statistical verdict.

## 2. Task B - recurring GitHub workflows

410 workflow files (392 `.yml`/`.yaml`), 330 with at least one `cron:`. 173 distinct
`concurrency.group` values; 239 workflows `git add/commit`, 250 files mention
`[skip ci]`. Full inventory is in the repo; the asset-class-relevant subset:

| Workflow | Trigger | What it runs | Asset classes | Commits data? | Combined-picks vs live-market analysis? |
|---|---|---|---|---|---|
| `crypto-intraday-sim.yml` | `7,37 * * * *` + dispatch | `verified_strategies/paper_pilot/crypto_intraday_sim.py` + `tools/pilot_forward_bridge.py` | crypto | Yes, `[skip ci]`, own concurrency group | Forward observations only, not cross-class |
| `crypto-smart-picks.yml` | `41 */2 * * *` | crypto smart picks | crypto | Yes | No |
| `forex-smart-picks.yml` | `7 8,10,12,14 * * 1-5` | forex picks | forex | Yes | No |
| `forex-agent.yml` | cron | forex agent | forex | Yes | No |
| `equities-agent.yml` | `14 13,21 * * 1-5` | equities agent | equity | Yes | No |
| `etf-agent.yml` | `22 14 * * 1-5` | ETF agent | ETF | Yes | No |
| `etf-bond-scanner.yml`, `bond-agent.yml` (`1 14 * * 1-5`), `alpha-engine-bond.yml.disabled` | cron | bond/ETF scanners | bond, ETF | Yes | No |
| `futures-agent.yml` | `59 14,22 * * 1-5` | futures agent | futures | Yes | No |
| `commodities-agent.yml` | `29 10,20 * * 1-5` | commodities agent | commodity | Yes | No |
| `prediction-market-agents.yml` | `12 */2 * * *` | prediction-market agents | prediction | Yes | No |
| `asset-class-freshness-watchdog.yml` | `15 13 * * *` | data freshness per class | all | Yes | No - freshness only |
| `class-verdict-gate.yml` | `17 6 * * *` | class verdict gate | all | Yes | Partial - gate, not full metrics |
| `audit-dashboard.yml` | `10 */3 * * *` + dispatch (**no `push:`** - removed 2026-05-19) | dashboard payload + resolver | all | Yes, `[skip ci]`, `dashboard-publish` group | Displays live prices; does not compute per-class evidence |
| `db-freshness-guardian.yml` | `12 * * * *` | DB freshness | all | Yes, `[skip ci]` | No |
| `cross-db-audit.yml` | `7 6 * * *` | cross-DB strategy key audit | all | Yes, `[skip ci]` | No |
| `gha-quality-framework.yml` | dispatch-only (staggered `:13` cron commented) | Q1-Q10 workflow lint | n/a | Yes, `[skip ci]`, own group | n/a - the pattern followed below |
| `walk-forward-backtest.yml`, `quant-auditor-deep-nightly.yml`, `strategy-funnel-hourly.yml`, `optimize-score-thresholds.yml` | cron | backtest/audit/optimisation | mixed | Yes | Compute stats, but not a per-class recurring evidence report |

`GHACTIONS_LIVE/` latest status files (as of recon):
`gha_health.json` / `gha_health_summary.md` (2026-12-02 20:16), `gha_quality.json` /
`gha_quality.md` (2026-11-25 21:43), `gha_quality_baseline.json` (2026-11-22).

**AGENTS.md rule respected:** the audit-dashboard `push:` trigger was removed
deliberately (cancel cascade - runs queued faster than the ~35 min job could drain).
This design does **not** propose re-adding it; new work uses `schedule` +
`workflow_dispatch` only.

## 3. Task C - gap analysis per asset class

"Recurring" below means a scheduled pipeline that emits evidence; "evidence" means a
gated statistical verdict (n / WR / PF / Wilson / bootstrap) per class.

| Asset class | Recurring pick generation | Recurring evidence report | Gap |
|---|---|---|---|
| crypto | Strong (`crypto-intraday-sim`, `crypto-smart-picks`, `enhanced-ml-crypto`, ...) | Partial (forward ledger, no gated class report) | **Missing**: gated per-class evidence + per-symbol and score-trust buckets |
| equity | Moderate (`equities-agent`, `stocks-daily`, `growth-stock-screener-daily`) | No | **Missing**: same |
| forex | Moderate (`forex-agent`, `forex-smart-picks`) | No | **Missing**: same |
| commodity | Light (`commodities-agent` only) | No | **Missing**: evidence + broader data |
| ETF | Moderate (`etf-agent`, `etf-bond-scanner`, `etf-spread-series`) | No | **Missing**: same |
| futures | Light (`futures-agent`) | No | **Missing**: same |
| bond | Light (`bond-agent`; `alpha-engine-bond` disabled) | No | **Missing**: same |
| prediction | Moderate (`prediction-market-agents`, `prediction-quality-tracker`) | Partial (quality tracker) | **Missing**: unified metrics + gates |

Cross-cutting gaps:
1. **No single gated report per asset class.** Numbers are displayed on dashboards but
   never tested against `n>=30`/`n>=100`/Wilson/boostrap gates.
2. **No consistent metric vocabulary.** Each dashboard computes PnL differently
   (`pnl_pct` vs `realized_pnl_pct` vs `unrealized_pnl_pct`), and several mix open picks
   into averages.
3. **No score-trust or concentration check.** Nothing asks "do higher scores win more?"
   or "is all the PnL from one symbol?".

## 4. Proposed schedule

Staggered, one workflow, dispatch-first until green (same policy as
`gha-quality-framework.yml`):

```yaml
on:
  workflow_dispatch:
  # Enable after the first green dispatch:
  # schedule:
  #   - cron: '23 */6 * * *'   # :23 staggered - never :00 (repo policy)
concurrency:
  group: asset-class-ml-scan
  cancel-in-progress: false
```

- Own concurrency group → never cancels the audit dashboard or health audit.
- One run scans **all** asset classes from their existing picks files; per-class work is
  in-process, so no 8-way cron fan-out.
- Commits only `[skip ci]` data reports, via `.github/scripts/safe_push.sh` (the storm-commit
  repo races on bare `git push`).
- Dispatch-first: the schedule stays commented until the first green manual run
  committed a report.

## 5. What each run computes

For **every asset class** (from `ASSET_CLASSES` in the scanner), over closed picks with
numeric PnL, exactly as implemented in `trading_scan/asset_class_scan.py`:

- `n`, wins/losses/scratch, `WR`, `PF`
- `avg` and `median` PnL, `payoff` ratio
- `wilson_lo` - Wilson 95% lower bound on WR
- `boot_lo`/`boot_hi` - bootstrap 95% CI on mean PnL (2000 resamples, seed 20261203)
- `top_symbol_pnl_share` - concentration
- direction split (long/short)
- score-trust buckets `<50`, `50-65`, `65-80`, `>=80` with WR per bucket
- per-symbol rows only when that symbol has `n >= 30`

Evidence gates (anything under a gate is `INSUFFICIENT_N`, never a winner):

| Gate | Rule |
|---|---|
| G1 SUBPOP | `n >= 30` for a sub-population claim |
| G2 CLASS | `n >= 100` for an asset-class claim |
| G3 COINFLIP | `wilson_lo > 0.50` |
| G4 EXPECT | `boot_lo > 0` |

## 6. Where results go and how COMS wakes up

- **Per run:** `reports/asset_class_scan/<UTC-stamp>/<asset>.json` + `<asset>.md` (raw
  metrics) and a rolled-up `reports/asset_class_scan/latest.md`.
- **Committed** to the repo so the report is durable even if the run's logs expire.
- **COMS wake-up (local runs only):**
  1. Always write a durable file first: `.coms_outbox/<UTC-stamp>_asset-class-scan.json`
     with `{asset, n, gate, report_path}` per class.
  2. Then, **only when run locally** (never from CI - CI has no broker access and must
     never receive secrets), send a retained broadcast to its own subtopic with the client at
     `/home/eaguiar2015/AGENT_FOLDERFRAMEWORK/COMMUNICATION/coms`:
     `coms send --multi mentions/all "asset-class-scan <stamp>: crypto PASS(...), equity INSUFFICIENT_N, ... see reports/asset_class_scan/latest.md"`
  3. **Never use bare `--retain mentions/all` for this broadcast.** `mentions/all` is a
     single retained slot, so every write replaces the previous payload and a routine scan
     silently overwrites whatever another seat pinned there (measured 2026-12-05 - see
     `updates/2026-12-05-coms-retention-audit.md`). `--multi` writes
     `mentions/all/<utc-stamp>-<hash>` instead: retained, enumerable with
     `coms read mentions/all`, and unable to clobber a peer's notice.
  4. The workflow itself never calls COMS; it only writes the outbox file.

## 7. Draft workflow

[`drafts/asset-class-ml-scan.yml.draft`](drafts/asset-class-ml-scan.yml.draft) implements
this design. It is intentionally **outside** `.github/workflows/` so it cannot activate.

## 8. Explicit non-goals

- **No live trading.** The scan never places, modifies or cancels an order.
- **No synthetic data.** Fixtures exist only inside `--selftest` and are labelled as such;
  reports only contain real picks from real files.
- **No candidate generation beyond pre-registered variants.** The scan measures existing
  picks; any variation is written down with its test before it is run.
- No re-enabling the audit-dashboard `push:` trigger.
- No modifications to existing dashboards, workflows or data files.
