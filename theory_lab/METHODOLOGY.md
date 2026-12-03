# Theory Lab — multi-asset paper desk (v0.1)

**PAPER ONLY. NOT MONEY-READY.** Exploratory theories live here as `T-*` IDs.
Graduation into `reports/hypothesis_registry.json` (`H-*`) requires M-107 pre-registration **before** denser backtests.

## Pipeline

1. **Catalog** — 10–20 theories per asset class under `theory_lab/catalog/<CLASS>.json`.
2. **Mutations** — same core theory × volume / mcap / sector / long-only-up / obscurity (see `ELIMINATION_CRITERIA.json`).
3. **Gainer reverse-engineer** — `tools/theory_lab_gainers_scan.py` pulls free top movers, mines co-occurring features, emits candidate patterns (unproven until paper + paired-excess).
4. **Paper tracker** — `theory_lab/paper_tracker/book.json` + hourly marks via `tools/theory_lab_paper_mark.py`.
5. **Eliminate / demote / graduate** — hard kills in `ELIMINATION_CRITERIA.json`.
6. **Fleet** — peer agent marks performance hourly (COMS ask); OMS owns methodology + theory catalog.

## What “works” means here

Not dashboard WR. A theory survives only if, after stated RT costs:

- net edge > 0 at adequate n, **and**
- paired excess vs same-universe benchmark looks positive, **and**
- sign-stable across walk-forward windows, **and**
- not a leakage artifact.

## Free data sources (failover)

| Class | Primary | Failover |
|-------|---------|----------|
| EQUITY/ETF/BOND | yfinance | Stooq / Alpha Vantage free (if keyed) |
| CRYPTO | Binance public → KuCoin → yfinance `*-USD` | |
| FOREX | yfinance `FX=X` | |
| MEME | meme_scanner PHP / public DEX APIs when available | paper curiosity until edge proven |
| OPTIONS | yfinance options chain (delayed) | |

## Hourly peer updater contract

Peer must write/update:

- `theory_lab/paper_tracker/performance.json` (per-theory net, wins, n, MDD, status)
- optional COMS retain `notes/theory-lab-hourly-<UTC>/`

Do **not** invent fills. Use last free quote only; flag `quote_stale` if age > 15m (crypto) / 60m (RTH equities outside session → mark prior close).
