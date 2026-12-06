#!/usr/bin/env python3
"""
Strategy Exploration Cron Runner

Runs the full exploration pipeline on a schedule. Designed to be called from cron:
    0 */6 * * * /home/eaguiar2015/findtorontoevents_antigravity.ca/tools/cron_explore_strategies.py

What it does each run:
  1. Refreshes cached price data (yfinance + FRED + Binance funding)
  2. Measures the registry rules on fresh data
  3. Runs parameter sweeps on the strongest families
  4. Validates any new candidates through the full gauntlet
  5. Regenerates the strategy hub
  6. Logs summary to updates/strategy_exploration_<date>.md

PAPER ONLY. No orders, no capital.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_DIR = os.path.join(ROOT, "updates")
os.makedirs(LOG_DIR, exist_ok=True)

LOG_FILE = os.path.join(LOG_DIR, f"strategy_exploration_{dt.date.today().isoformat()}.md")


def log(msg: str):
    print(msg, flush=True)
    with open(LOG_FILE, "a") as fh:
        fh.write(msg + "\n")


def run(cmd: list[str], desc: str, timeout: int = 600) -> bool:
    log(f"--- {desc} ---")
    log(f"$ {' '.join(cmd)}")
    try:
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=timeout)
        if r.stdout:
            for line in r.stdout.strip().split("\n")[-20:]:  # last 20 lines
                log(line)
        if r.stderr:
            for line in r.stderr.strip().split("\n")[-10:]:
                log("STDERR: " + line)
        ok = r.returncode == 0
        log(f"{'OK' if ok else 'FAILED'} (exit {r.returncode})")
        return ok
    except subprocess.TimeoutExpired:
        log(f"TIMEOUT after {timeout}s")
        return False
    except Exception as e:
        log(f"ERROR: {type(e).__name__}: {e}")
        return False


def main():
    log(f"# Strategy Exploration Run — {dt.datetime.now(dt.timezone.utc).isoformat()}")
    log("")

    # 1. Refresh data
    log("## 1. Refreshing cached data")
    run([
        sys.executable, "-c",
        """
import yfinance as yf, urllib.request, csv, os
# ETFs / equities / forex / crypto
for sym, name in [('SPY','SPY'),('QQQ','QQQ'),('IWM','IWM'),('GLD','GLD'),('TLT','TLT'),
                   ('HYG','HYG'),('LQD','LQD'),('IEF','IEF'),('SHY','SHY'),
                   ('AAPL','AAPL'),('MSFT','MSFT'),('NVDA','NVDA'),
                   ('EURUSD=X','EURUSD=X'),('GBPUSD=X','GBPUSD=X'),('USDJPY=X','USDJPY=X'),('AUDUSD=X','AUDUSD=X'),
                   ('BTC-USD','BTC-USD'),('ETH-USD','ETH-USD'),('SOL-USD','SOL-USD'),('DOGE-USD','DOGE-USD'),
                   ('CL=F','CL_F'),('GC=F','GC_F'),('HG=F','HG_F'),('NG=F','NG_F'),('SI=F','SI_F'),
                   ('^VIX','VIX'),('^VIX3M','VIX3M'),('VXX','VXX'),('^GSPC','SPX')]:
    try:
        d = yf.download(sym, period='max', interval='1d', progress=False, auto_adjust=False)
        if d is not None and len(d):
            d = d.reset_index()
            d.columns = [c[0] if isinstance(c, tuple) else c for c in d.columns]
            d = d.rename(columns={'Date':'Date','Open':'open','High':'high','Low':'low','Close':'close','Volume':'volume'})
            d.to_csv(f'data/cache/hub_scan/{name}_1d.csv', index=False)
            print(f'  {name}: {len(d)} rows')
    except Exception as e:
        print(f'  {name} FAILED: {e}')
"""
    ], "yfinance refresh", 300)

    # FRED
    run([
        sys.executable, "-c",
        """
import urllib.request, os
os.makedirs('data/cache/fred', exist_ok=True)
for s in ['DGS2','DGS5','DGS10','T10YIE','T10Y2Y','DFII10','DFF']:
    try:
        urllib.request.urlretrieve(f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={s}', f'data/cache/fred/{s}.csv')
        print(f'  {s}: OK')
    except Exception as e:
        print(f'  {s} FAILED: {e}')
"""
    ], "FRED refresh", 120)

    # Binance funding
    run([
        sys.executable, "-c",
        """
import urllib.request, json, os
os.makedirs('data/cache/funding', exist_ok=True)
for sym in ['BTCUSDT','ETHUSDT','SOLUSDT']:
    url = f'https://fapi.binance.com/fapi/v1/fundingRate?symbol={sym}&limit=1000'
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            data = json.loads(r.read())
        with open(f'data/cache/funding/{sym}_funding.json', 'w') as f:
            json.dump(data, f)
        print(f'  {sym}: {len(data)} prints')
    except Exception as e:
        print(f'  {sym} FAILED: {e}')
"""
    ], "Binance funding refresh", 60)

    # 2. Registry measurement
    log("\n## 2. Registry measurement")
    run([sys.executable, "tools/registry_measure.py"], "registry_measure.py")

    # 3. Unblock rules (free feeds)
    log("\n## 3. Previously-blocked rules on free feeds")
    run([sys.executable, "tools/unblock_rules.py"], "unblock_rules.py")

    # 3b. Cross-family exploration sweep (TA / candlestick / growth-screener
    #     families x asset classes; audit3 gates incl. DSR multiplicity + G8).
    log("\n## 3b. Exploration sweep")
    run([sys.executable, "tools/strategy_explorer.py"], "strategy_explorer.py", timeout=1800)

    # 4. Parameter sweeps
    log("\n## 4. Parameter sweeps on strong families")
    run([sys.executable, "tools/etf_momentum_sweep.py"], "etf_momentum_sweep.py")
    run([sys.executable, "tools/futures_param_sweep.py"], "futures_param_sweep.py")

    # 5. Validation gauntlet on sweep winners
    log("\n## 5. Validation gauntlet")
    run([sys.executable, "tools/etf_momentum_validate.py"], "etf_momentum_validate.py")

    # 6. Regenerate hub
    log("\n## 6. Regenerate strategy hub")
    run([sys.executable, "tools/strategy_hub.py"], "strategy_hub.py")

    # 6b. Integrity gate on the artefacts step 6 just wrote. WARN-ONLY: it exits 0
    #     by construction, so a failing invariant is a line in this log, not a
    #     crashed run. Invariants 1/3/4 live in hub_flaw_audit.py; invariant 2
    #     (aggregate reconciliation) is hub_ledger_export.py's --check. See
    #     updates/2026-12-06-hub-gate-warnonly-invariant4-and-crypto-halts.md.
    log("\n## 6b. Hub integrity gate (warn-only)")
    run([sys.executable, "tools/hub_flaw_audit.py",
         "--hub", "docs/strategy_hub/strategies_hub.json",
         "--trades", "docs/strategy_hub/all_trades.json",
         "--trade-log", "docs/strategy_hub/trade_log.csv",
         "--warn-only"], "hub_flaw_audit.py --warn-only")
    run([sys.executable, "tools/hub_ledger_export.py", "--no-sidecars", "--check"],
        "hub_ledger_export.py --check (invariant 2, warn-only)", timeout=900)

    # 7. Summary
    log("\n## 7. Summary")
    try:
        with open(os.path.join(ROOT, "docs", "strategy_hub", "strategies_hub.json")) as f:
            hub = json.load(f)
        log(f"Total strategies: {hub.get('count', 'unknown')}")
        log(f"Status breakdown: {hub.get('status_counts', hub.get('status', {}))}")
        log(f"Class performance:")
        for c, v in hub.get('class_performance', {}).items():
            if v.get('closed_n', 0) > 0:
                log(f"  {c:10s} n={v['closed_n']:>5} mean={str(v['mean_net_pct']):>8} t={str(v['pooled_t']):>6}")
    except Exception as e:
        log(f"Summary failed: {e}")

    log(f"\n--- Run complete at {dt.datetime.now(dt.timezone.utc).isoformat()} ---")


if __name__ == "__main__":
    main()
