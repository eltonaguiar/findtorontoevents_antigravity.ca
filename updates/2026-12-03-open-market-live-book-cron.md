# Open-market paper book vs live markets — cron + HTML (2026-12-03)

## What exists (live pick HTML surfaces)

| Page | Live URL | What it combines |
|------|----------|------------------|
| Professional screener + live PnL | https://findtorontoevents.ca/audit/picks-now.html | `data/picks_now.json` + `picks_now_live_pnl.json` (yfinance marks) |
| ML crypto live picks | https://findtorontoevents.ca/updates/ml-live-picks.html | GitHub raw `active_picks.json` / `closed_picks.json` |
| Open-market multi-theory book (new) | local: `updates/open-market-live-book.html` + `artifacts/open_market_scan/latest/index.html` | Fleet EQUITY/CRYPTO/FX paper legs vs live yfinance |
| Root `picks_now.html` | 404 on production | Prefer `/audit/picks-now.html` |

## Recurring analysis

- Script: `tools/run_open_market_scan_cron.sh`
- Renderer: `tools/render_open_market_live_html.py`
- Scanner: `tools/open_market_theory_scan.py` (per-class, `--require-tech-agree` on equity)
- Cron: hourly at `:12` ET window logic inside script (equity RTH only; FX weekdays; crypto always)
- Artifacts: `artifacts/open_market_scan/ext_<UTC>/` + `latest/` symlink targets
- PAPER ONLY — does **not** relaunch the killed hourly lab

## Verify

```bash
python3 tools/render_open_market_live_html.py --scan-dir artifacts/open_market_scan/ext_20261203T150849Z --publish-updates
# or full refresh:
flock -n /tmp/open_market_scan.lock tools/run_open_market_scan_cron.sh
```
