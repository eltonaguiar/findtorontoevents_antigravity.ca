# Hourly paper-portfolio refresh - setup (2026-12-03)

Status: **script ready, cron NOT installed.** The crontab entry below is a system
change and needs the USER's approval. Nothing was installed by the agent.

## What was created

- `trading_scan/hourly_portfolio_refresh.py` - self-contained, paper-only
  mark-to-market refresh. It reads the latest picks file from
  `updates/papertrade/`, fetches a current price per symbol (yfinance, short
  timeout, skip on failure), marks each pick to market with the direction sign
  (LONG +, SHORT -), and writes:
  - a NEW `updates/papertrade/portfolio_<UTC-hour>.json` (exclusive create -
    a previous hour is never overwritten; if the hour file exists the run is a
    no-op),
  - one appended line in `updates/papertrade/performance_log.jsonl` with
    `{hour_utc, n_priced, n_unpriced, mean_pnl, median_pnl, by_asset_class}`
    (PnL in `pnl_pct` = signed % of entry notional, comparable across classes).
- It NEVER places, cancels or modifies orders and talks to no broker.

## Flags

| flag | behaviour |
|---|---|
| `--selftest` | runs the embedded fixture asserting direction signs, PnL math, summary stats (mean/median/by-class), flat marks, invalid entries and the no-overwrite guard |
| `--dry-run` | fetches and prints, writes nothing |
| `--offline` | no network at all; implies `--dry-run` |
| `--timeout N` | per-symbol price timeout in seconds (default 8) |

If no symbol can be priced (no network), the script degrades to a dry run and
writes nothing - it never writes an empty portfolio or a zero log line.

## Verification run

```
$ python3 trading_scan/hourly_portfolio_refresh.py --selftest
SELFTEST PASSED: direction signs, PnL math, summary stats, no-overwrite guard, log line keys

$ python3 trading_scan/hourly_portfolio_refresh.py --offline
no symbol could be priced (offline or network down): dry run only, 34 unpriced. nothing written.
```

## The crontab line (for the USER to approve - NOT installed)

```cron
0 * * * * cd /home/eaguiar2015/findtorontoevents_antigravity.ca && python3 trading_scan/hourly_portfolio_refresh.py >> logs/hourly_portfolio.log 2>&1
```

To enable it (USER action): `crontab -e` and add the line above, or
`(crontab -l; echo '0 * * * * cd /home/eaguiar2015/findtorontoevents_antigravity.ca && python3 trading_scan/hourly_portfolio_refresh.py >> logs/hourly_portfolio.log 2>&1') | crontab -`.
`logs/` must exist (it does in this repo). To disable: remove the line with `crontab -e`.

## Notes / limits

- Paper only. These picks are best-available, NOT proven-edge - see
  `updates/2026-12-03-extensive-scan-synthesis.md`. The refresh measures, it does
  not validate.
- Symbols that yfinance cannot price (`=F` futures without a bar source, some
  crypto pairs) are skipped and counted as `n_unpriced`, never guessed.
- The hourly file is keyed by UTC hour: a second run inside the same hour is a
  no-op, so a retry can never overwrite the first snapshot.
