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
  6. Refuses the regen (exit non-zero) when any row's latest exit moved backwards,
     and publishes the per-symbol panel max-date table (panel_freshness.json)
  7. Logs summary + any data incident to updates/strategy_exploration_<date>.md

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

# Pipeline steps whose script is allowed to be absent from the checkout, keyed by
# the file name under tools/; the value is the reason logged when the step is
# skipped. A name lands here only after the absence is proven, never to paper over
# a file somebody forgot to commit.
#
# tools/etf_momentum_validate.py has never been committed: on 2026-12-08
# `git cat-file -e origin/main:tools/etf_momentum_validate.py` failed and the
# GitHub commits listing for that path is empty, so there is nothing to restore
# and no earlier revision to point the call at. Until the validator is written the
# step must log SKIPPED with this reason, not a bare FAILED produced by python's
# "can't open file" exit 2, which read like a failed validation on every run.
# History: updates/2026-12-08-gha-tracker-refresh-and-log-ignore.md (§3B).
OPTIONAL_SKIPS = {
    "etf_momentum_validate.py":
        "no such module has ever been committed to origin/main",
}


def log(msg: str):
    print(msg, flush=True)
    with open(LOG_FILE, "a") as fh:
        fh.write(msg + "\n")


#: Diagnostics printed by a pipeline step MID-RUN must survive the tail window.
#: Measured 2026-12-09: the price-derivation diagnostics added for the CH-A2
#: investigation were printed about 1,200 lines before strategy_hub.py's summary
#: and dropped by this module's tail=20, so two review cycles read the run as
#: "the derivation never ran" when the log could not say either way. Keep the
#: tail AND forward these prefixes, so a step that tries and fails is visible.
DIAG_PREFIXES = ("price-derive:", "SKIP:", "WARN:", "price-derive ")
DIAG_MAX_LINES = 200


def run(cmd: list[str], desc: str, timeout: int = 600, tail: int = 20) -> bool:
    """Run one pipeline step and log it. `tail=0` logs every line.

    The default tail of 20 hid the nine ETF/bond symbols at the head of the
    yfinance refresh on 2026-12-08: SPY, QQQ, IWM, GLD, TLT, HYG, LQD, IEF and
    SHY were exactly the feeds whose panels went backwards, and none of their
    row-count lines survived into the run summary. Freshness-critical steps pass
    tail=0.
    """
    log(f"--- {desc} ---")
    log(f"$ {' '.join(cmd)}")
    try:
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=timeout)
        if r.stdout:
            lines = r.stdout.strip().split("\n")
            keep = lines if tail <= 0 else lines[-tail:]
            if tail > 0:
                # Forward diagnostic lines the tail window would drop. Order is
                # preserved (diagnostics first, then the tail) and the count is
                # bounded so one noisy step cannot swamp the run log.
                fired = [ln for ln in lines if ln.strip().startswith(DIAG_PREFIXES)]
                extra = [ln for ln in fired if ln not in keep]
                if len(extra) > DIAG_MAX_LINES:
                    extra = extra[:DIAG_MAX_LINES] + [
                        "... (%d further diagnostic line(s) trimmed)"
                        % (len(fired) - DIAG_MAX_LINES)]
                keep = extra + keep
            for line in keep:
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


def run_optional(script: str, desc: str, timeout: int = 600, tail: int = 20) -> bool:
    """Run a pipeline step whose script may legitimately be absent.

    Guarded so an absent script is a named SKIPPED line rather than python's
    exit-2 "can't open file" logged as FAILED. Only names in OPTIONAL_SKIPS may
    be skipped; anything else still goes straight to run() so a genuinely
    forgotten file keeps failing loudly. Returns run()'s result, False when
    skipped.
    """
    if not os.path.exists(os.path.join(ROOT, "tools", script)):
        if script not in OPTIONAL_SKIPS:
            log(f"MISSING: tools/{script} is absent and is not an optional step")
            return False
        log(f"SKIPPED {script}: {OPTIONAL_SKIPS[script]}")
        return False
    return run([sys.executable, f"tools/{script}"], desc, timeout=timeout, tail=tail)


def main():
    freshness_ok = True
    log(f"# Strategy Exploration Run — {dt.datetime.now(dt.timezone.utc).isoformat()}")
    log("")

    # 1. Refresh data
    log("## 1. Refreshing cached data")
    run([
        sys.executable, "-c",
        """
import yfinance as yf, urllib.request, csv, os, json
# ETFs / equities / forex / crypto
_pairs = [('SPY','SPY'),('QQQ','QQQ'),('IWM','IWM'),('GLD','GLD'),('TLT','TLT'),
          ('HYG','HYG'),('LQD','LQD'),('IEF','IEF'),('SHY','SHY'),
          ('AAPL','AAPL'),('MSFT','MSFT'),('NVDA','NVDA'),
          ('EURUSD=X','EURUSD=X'),('GBPUSD=X','GBPUSD=X'),('USDJPY=X','USDJPY=X'),('AUDUSD=X','AUDUSD=X'),
          ('BTC-USD','BTC-USD'),('ETH-USD','ETH-USD'),('SOL-USD','SOL-USD'),('DOGE-USD','DOGE-USD'),
          ('CL=F','CL_F'),('GC=F','GC_F'),('HG=F','HG_F'),('NG=F','NG_F'),('SI=F','SI_F'),
          ('^VIX','VIX'),('^VIX3M','VIX3M'),('VXX','VXX'),('^GSPC','SPX')]
# Every buy-and-hold series DECLARED in tools/class_benchmarks.json must be fetched here,
# because tools/strategy_hub.py's class_benchmark_gate is fail-closed: an unloadable class
# panel makes the regen exit 1 BEFORE writing the hub. 2026-12-08T12:15Z..2026-12-09T01:23Z
# ES=F (FUTURES) and IWC (PENNY) were declared in the map but absent from this hand-written
# list, so every scheduled regen failed, no hub was written, and the gates above read the
# unchanged file as canonical - the published board froze for 13h while runs reported success.
# Derive the remainder from the map so a new class can never be added without its panel.
_have = set(_s for _s, _n in _pairs)
try:
    with open('tools/class_benchmarks.json', encoding='utf-8') as _fh:
        _cbmap = json.load(_fh)
    for _cls, _v in (_cbmap.get('classes') or {}).items():
        _sym = _v.get('series')
        if not _sym or _sym in _have:
            continue
        _panel = str(_v.get('panel') or ('%s_1d.csv' % _sym)).replace('_1d.csv', '')
        _pairs.append((_sym, _panel))
        _have.add(_sym)
        print('  class panel added from map: %s -> %s_1d.csv' % (_cls, _panel))
except Exception as _e:
    print('  class_benchmarks.json unreadable: %s' % _e)
for sym, name in _pairs:
    try:
        d = yf.download(sym, period='max', interval='1d', progress=False, auto_adjust=False)
        if d is not None and len(d):
            d = d.reset_index()
            d.columns = [c[0] if isinstance(c, tuple) else c for c in d.columns]
            d = d.rename(columns={'Date':'Date','Open':'open','High':'high','Low':'low','Close':'close','Volume':'volume'})
            # A trailing null close is a MISSING BAR, not a shorter history: the reader
            # (registry_measure.frame -> astype(float).dropna()) drops it, trades that
            # already closed get re-dated backwards and the freshness gate freezes the
            # WHOLE board (issue #2846, 2026-12-27: EURUSD=X's 12-25 bar had no close).
            # Repair it from the same day's last intraday close; the gate stays the judge.
            try:
                import sys as _sys
                _sys.path.insert(0, 'tools')
                from panel_tail_repair import repair_panel_tail
                d = repair_panel_tail(d, sym, yf, name=name)
            except Exception as _e:
                print(f'  {name}: tail repair skipped: {_e}')
            # A refresh may not SHORTEN a panel. yfinance sometimes serves a stale tail on
            # period='max' (2026-12-27: EURUSD=X ended 12-23 on the runner while the hub had an
            # exit on 12-25), and the hub gate then reads the missing bars as a lost closed trade
            # and freezes the WHOLE board (issue #2846: board stuck at 12-25 12:39Z, every run red
            # since 12-26 00:33Z). Ask for the recent window too and keep the newer rows, then
            # repair from the committed cache if one exists. The gate stays the final judge.
            # Normalise Date to Timestamp on BOTH sides before concat/dedupe/sort: the
            # yfinance frame carries Timestamps while read_csv gives strings, and mixing
            # them makes drop_duplicates a no-op and sort_values raise TypeError.
            import pandas as _pd
            d['Date'] = _pd.to_datetime(d['Date'])
            try:
                _t = yf.download(sym, period='1mo', interval='1d', progress=False, auto_adjust=False)
                if _t is not None and len(_t):
                    _t = _t.reset_index()
                    _t.columns = [c[0] if isinstance(c, tuple) else c for c in _t.columns]
                    _t = _t.rename(columns={'Date':'Date','Open':'open','High':'high','Low':'low','Close':'close','Volume':'volume'})
                    _t['Date'] = _pd.to_datetime(_t['Date'])
                    if len(_t) and _t['Date'].max() > d['Date'].max():
                        print(f'  {name}: max fetch ends {str(d["Date"].max())[:10]}, '
                              f'tail fetch has {str(_t["Date"].max())[:10]} - keeping the newer rows')
                        d = _pd.concat([d, _t], ignore_index=True).drop_duplicates(subset='Date', keep='last')
            except Exception as _e:
                print(f'  {name}: tail fetch skipped: {_e}')
            _p = f'data/cache/hub_scan/{name}_1d.csv'
            try:
                _old = _pd.read_csv(_p)
                _old['Date'] = _pd.to_datetime(_old['Date'])
                _cut = d['Date'].max()
                _tail = _old[_old['Date'] > _cut]
                if len(_tail):
                    print(f'  {name}: kept {len(_tail)} cached rows newer than {str(_cut)[:10]}')
                    d = _pd.concat([d, _tail], ignore_index=True).drop_duplicates(subset='Date', keep='first')
            except FileNotFoundError:
                pass
            except Exception as _e:
                print(f'  {name}: cache repair skipped: {_e}')
            d = d.sort_values('Date')
            d.to_csv(_p, index=False)
            print(f'  {name}: {len(d)} rows')
    except Exception as e:
        print(f'  {name} FAILED: {e}')
# Record the PRICE BASIS once, here, because every benchmark figure downstream is
# measured on it. auto_adjust=False = price-only closes (dividends excluded). A
# dividend-adjusted (auto_adjust=True) panel compounds dividends into the price and
# annualises a dividend payer ~1-3 pp/yr higher; on 2026-12-09 the IWC panel was the
# one adjusted panel among seven, which moved PC-09's baseline from 10.7 to 9.41 and
# made every regen fail the anchor gate (the published hub froze 13h). Publishing the
# basis with the panels lets tools/strategy_hub.py stamp it into the hub and stops the
# next silent basis change.
try:
    import json as _json, datetime as _dt
    with open('data/cache/hub_scan/PANEL_BASIS.json', 'w', encoding='utf-8') as _bfh:
        _json.dump({'basis': 'price_only_close', 'auto_adjust': False,
                    'adjusted': False,
                    'note': ('Dividends excluded. Every class panel and every strategy return '
                             'is measured on this basis; a total-return panel is a different basis '
                             'and changes a dividend payer annualised baseline by roughly its yield.'),
                    'fetched_at': _dt.datetime.now(_dt.timezone.utc).isoformat()}, _bfh, indent=2)
    print('  panel basis: price_only_close (auto_adjust=False) -> data/cache/hub_scan/PANEL_BASIS.json')
except Exception as _e:
    print(f'  PANEL_BASIS write FAILED: {_e}')
"""
    ], "yfinance refresh", 300, tail=0)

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
import os, sys
os.makedirs('data/cache/funding', exist_ok=True)
sys.path.insert(0, 'tools')
import unblock_rules as u
for sym in ['BTCUSDT','ETHUSDT','SOLUSDT']:
    # Refresh and MERGE into the cache. A single fapi page holds only 500
    # prints (~5.5 months); overwriting the cache with it dropped CR-08's
    # earlier trades (panel freshness regression 2026-12-18).
    try:
        _, total, new = u.refresh_funding(sym)
        print(f'  {sym}: {total} prints ({new} refreshed)')
    except Exception as e:
        print(f'  {sym} FAILED: {e} (existing cache kept)')
for sym in ['BTCUSDT']:
    try:
        _, total, new = u.refresh_klines(sym, '8h')
        print(f'  {sym} 8h klines: {total} bars ({new} refreshed)')
    except Exception as e:
        print(f'  {sym} 8h klines FAILED: {e} (existing cache kept)')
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
    run_optional("etf_momentum_validate.py", "etf_momentum_validate.py")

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
    # 2026-12-09: --refresh-manifest stamps manifest.json with the hashes of the
    # trade_log.csv and strategies_hub.json THIS run just wrote. Without it the
    # published hashes never moved with the artifacts (measured: file 462c9973 vs
    # manifest 8c353ea4 for trade_log.csv, d7c3fa90 vs 823bd2aa for the hub), and a
    # sha that no longer matches cannot be told apart from a tampered file.
    run([sys.executable, "tools/hub_ledger_export.py", "--no-sidecars", "--check",
         "--refresh-manifest"],
        "hub_ledger_export.py --check + manifest refresh (invariant 2, warn-only)",
        timeout=900)

    # 6c. PANEL FRESHNESS - the invariant that would have caught 2026-12-08T01:23Z.
    #     A regen may never move a row's latest exit backwards: the 01:23Z run
    #     re-dated six ETF rows to an older close (SPY/TLT/GLD panels ended 12-04
    #     while FX advanced to 12-08) and lost two closed trades. The gate names
    #     the row AND the symbol, writes docs/strategy_hub/panel_freshness.json
    #     (committed with the hub) and exits non-zero, which fails this run.
    log("\n## 6c. Panel freshness (max exit must never move backwards)")
    freshness_ok = run(
        [sys.executable, "tools/panel_freshness_gate.py",
         "--current", "docs/strategy_hub/strategies_hub.json",
         "--previous", "git:HEAD",
         "--panel-dir", "data/cache/hub_scan",
         "--table-out", "docs/strategy_hub/panel_freshness.json"],
        "panel_freshness_gate.py", timeout=900, tail=0)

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

    log_incident()

    log(f"\n--- Run complete at {dt.datetime.now(dt.timezone.utc).isoformat()} ---")
    if not freshness_ok:
        log("\n**RUN FAILED — panel freshness: a row's latest exit moved backwards. "
            "This regen must not be published as a fresh hub; see "
            "docs/strategy_hub/panel_freshness.json and the section above.**")
        return 1
    return 0


def log_incident():
    """Print the gate's data-incident section into the run summary.

    Two trades vanishing and four rows re-dating the same trade is a DATA
    INCIDENT, not an "off-by-one": the wording here exists so the next reader
    does not shrink it back into a date-formatting bug.
    """
    path = os.path.join(ROOT, "docs", "strategy_hub", "panel_freshness.json")
    try:
        with open(path, encoding="utf-8") as fh:
            rep = json.load(fh)
    except Exception as e:
        log(f"\n### Data incident — panel freshness\nreport unreadable ({e})")
        return
    inc = rep.get("incident") or {}
    regs = rep.get("regressions") or []
    log("\n### Data incident — panel freshness (not an off-by-one)")
    log(f"verdict: {rep.get('verdict')}  |  previous: {rep.get('previous', {}).get('source')} "
        f"({rep.get('previous', {}).get('generated_at')})  |  current: "
        f"{rep.get('current', {}).get('generated_at')}")
    log(f"{inc.get('closed_trades_lost', 0)} closed trade(s) lost, "
        f"{inc.get('closed_trades_redated', 0)} re-dated backwards, "
        f"{inc.get('closed_trades_redated_later', 0)} re-dated forwards (panel advanced)")
    by_row = inc.get("lost_by_row") or {}
    if by_row:
        log("  lost by row: " + ", ".join(f"{rid} x{n}" for rid, n in by_row.items()))
    redated_by_row = inc.get("redated_by_row") or {}
    if redated_by_row:
        log("  re-dated by row: " + ", ".join(f"{rid} x{n}" for rid, n in redated_by_row.items()))
    for reg in regs:
        log(f"  {reg['row']} {reg.get('symbol') or '(row)'}: latest exit "
            f"{reg['previous']} -> {reg['current']} ({reg['kind']}, n "
            f"{reg.get('n_previous')} -> {reg.get('n_current')})")
    for x in (inc.get("lost") or [])[:10]:
        log(f"  LOST      {x['row']} {x.get('symbol') or '-'} "
            f"{x.get('entry_ts')}..{x.get('exit_ts')} {x.get('exit_reason')} x{x.get('count')}")
    for x in (inc.get("redated") or [])[:10]:
        log(f"  RE-DATED  {x['row']} {x.get('symbol') or '-'} entry "
            f"{x['previous']['entry_ts']} -> {x['current']['entry_ts']}, exit "
            f"{x['previous']['exit_ts']} -> {x['current']['exit_ts']}")
    panel = rep.get("panel") or {}
    for w in (panel.get("warnings") or [])[:10]:
        log(f"  panel warning: {w}")


if __name__ == "__main__":
    sys.exit(main())
