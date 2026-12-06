# Per-asset-class statistics re-validation (+ BingX retirement)

**Date:** 2026-12-06
**Tools added:** `tools/validate_class_stats.py`, `tools/backfill_asset_class.py`
**Also:** `copy_trader_intel/data/retired_sources.json`, `copy_trader_intel/bingx_scraper.py`, `tools/data_quality_sweep.py`

This closes the one item in the #1389 audit matrix that was never audited: whether the
**backtest and forward-testing statistics** we publish per asset class actually hold up.

## Correction first — an earlier figure in this session was wrong

An earlier finding claimed **80.45% of closed picks (1798/2235) had no `asset_class`** and
called it CRITICAL. That was measured against the *dirty local working tree*
(`d02-strategies-crossref-20261205`), whose `alpha_engine/data/closed_picks.json` is a stale
2,235-row copy. `origin/main` has **503 rows with 434 already classified (86.3%)**.

The corrected figure is **6 unresolved rows (1.19%)**. The 80.45% number is retracted; every
number below is from a clean `origin/main` worktree.

## Findings — `tools/validate_class_stats.py` on origin/main data

```
published cells : 963
forward rows    : 477
closed rows     : 503
critical        : 0    warnings: 4    verdict: WARN
```

| Check | Result | Meaning |
|---|---|---|
| published cells below n=30 | **856 / 963 (88.89%)** | The file's own note requires n≥30 + DSR before any money-ready claim |
| published `PF ≥ 99` | **365 cells** | Sentinel for "no losing trades in sample", not a measured ratio |
| forward classes below n=30 | **2 of 3** | Only CRYPTO has a usable forward sample |
| closed picks with exactly 0.0 PnL | **10** | Unmeasurable closes, not breakevens |

**Forward ledger** (net of slippage + fees) — the only honest per-class evidence we have:

| class | n | WR% | avg% | PF | trustworthy? |
|---|---|---|---|---|---|
| CRYPTO | 456 | 42.5 | +0.154 | 1.13 | sample OK; edge is thin |
| ETF | 19 | 15.8 | −1.156 | 0.12 | n<30 **and** losing badly |
| COMMODITY | 2 | 100.0 | +2.880 | n/a | censored — meaningless |

**Published (backtest) aggregates** — large n, but per-cell reliability is the problem:

| class | cells | n | WR% | Σ totals% |
|---|---|---|---|---|
| CRYPTO | 836 | 29,910 | 40.7 | +1300.2 |
| FOREX | 30 | 2,789 | 39.7 | +905.1 |
| COMMODITY | 17 | 891 | 37.1 | −624.7 |
| EQUITY | 30 | 255 | 37.3 | −226.3 |
| UNKNOWN | 10 | 330 | 42.4 | −268.7 |
| MEMECOIN | 17 | 70 | 30.0 | −212.8 |
| FUTURES | 9 | 29 | 41.4 | +25.5 |
| ETF | 7 | 23 | 17.4 | +6.2 |
| BOND | 4 | 16 | 25.0 | +3.4 |
| PENNY_STOCK | 2 | 6 | 0.0 | −60.0 |
| INDEX | 1 | 3 | 100.0 | +0.2 |

### What this means

- **The publishable claim is much narrower than the dashboard implies.** 88.89% of published
  cells are under the sample floor the file itself sets. A per-asset-class WR/PF read off a
  cell with n=6 is noise.
- **Only CRYPTO clears the bar in both books**, and even there the forward edge is +0.154%
  average net per trade at PF 1.13 — thin enough that costs or slippage widening would erase it.
- **COMMODITY looks strong in the backtest (n=891) but has n=2 forward.** The backtest does not
  transfer into any forward evidence yet.
- **ETF is negative in both books** and below sample in forward.
- **Label aliasing splits samples.** `closed_picks.json` contains both `STOCKS` (35 rows) and
  `EQUITY` (35 rows) for what is one asset class. Any per-class count understates one of them
  by half. Not fixed here — it needs a normalization decision, not a silent rewrite.

## `tools/backfill_asset_class.py`

Fills a missing `asset_class` on already-closed rows without touching picks that have one.

```
rows 503 | already_classified 434 | filled 63 | unresolved 6
by_class: CRYPTO 23, COMMODITY 22, EQUITY 18
tags the rows it touched with _asset_class_source
```

Coverage went 434/503 → **497/503 (98.81%)**; 6 remain unresolvable by symbol.

The same class resolution is now stamped at **write** time in
`alpha_engine/outcome_resolver.py`: `_resolve_asset_class()` was already being called to pick
win/loss thresholds, but its answer was thrown away, so new closed rows kept `asset_class=None`
and every per-class aggregate silently dropped them. The stamp is added before the
`BLACKLISTED_STRATEGIES` block so blacklisted rows also carry a class.

## BingX — retired, not fixed

`bingx_picks.json` has been a 2-byte `[]` since 2026-05-23. Root cause, from probing:

- `POST /copy-trading/api/v1/trader/rank` → **405 Not Allowed** (nginx)
- the same path via `GET` → **404** (HTML error page)
- `BINGX_API_KEY` is **not configured** in CI

So there is no public endpoint to scrape and no credential to fall back on. Retired rather
than faked:

- `copy_trader_intel/data/retired_sources.json` records the source, its root cause and the
  probe evidence.
- `copy_trader_intel/bingx_scraper.py` prints a loud `BINGX RETIRED` banner with that reason
  and states explicitly that it is emitting an empty list on purpose. The 2-byte file is still
  written — consumers expect it.
- `tools/data_quality_sweep.py` now downgrades retired sources from CRITICAL outage to `info`,
  so the real outage does not get lost in a permanent false alarm.

## Verification

```
$ python3 tools/validate_class_stats.py      # exit 1 (warnings), 0 critical
$ python3 tools/backfill_asset_class.py      # 63 filled, 6 unresolved
$ python3 tools/data_quality_sweep.py        # bingx no longer flagged; 1 CRITICAL (HL DB age 259d)
```

## Not claimed

- No per-class cell above the n≥30 + DSR bar was promoted or demoted; this is a **measurement**
  change, not a strategy change.
- COMMODITY/ETF forward results are reported as unusable, not as edge.
- `tools/db_freshness_check.py` was still not run in this pass.
