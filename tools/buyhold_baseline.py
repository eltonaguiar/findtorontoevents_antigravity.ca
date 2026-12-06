#!/usr/bin/env python3
"""Buy-and-hold baselines, measured the same way as every other hub row.

Without these rows the page can only compare trading rules against SPY. The
honest question for a long-term holding ("should I just buy NVDA and do nothing?")
had no row to stand on, so it was never asked.

Each symbol is measured as one trade per calendar year: enter at the first close
of the year, exit at the last. That is not a trading rule pretending to be one -
it is exactly what buy-and-hold does, with n = number of years and the same
cost convention as the rest of the hub (one round trip per entry, so a hold
carries a single purchase cost, not a rebalance charge).

PAPER ONLY. Vendor daily closes; no dividends (stated, not hidden).
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import os
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "research" / "theory_lab" / "buyhold_ledger.json"
CACHE = ROOT / "data" / "cache" / "buyhold"
YEARS = 10
COST_BPS = 2.0  # one purchase, held; sale is assumed at the same bps, so 2 bps rt

ROWS = [
    # id, name, symbol, class, why it is here
    ("BH-SPY", "buyhold_spy", "SPY", "ETF", "the index itself - the bar every row is judged against"),
    ("BH-QQQ", "buyhold_qqq", "QQQ", "ETF", "the tech-heavy index, for comparison"),
    ("BH-NVDA", "buyhold_nvda", "NVDA", "EQUITY", "the buy-and-hold mega-cap asked about explicitly"),
    ("BH-MSFT", "buyhold_msft", "MSFT", "EQUITY", "the second buy-and-hold mega-cap asked about"),
    ("BH-GLD", "buyhold_gld", "GLD", "ETF", "gold, a non-equity long hold"),
    ("BH-BTC", "buyhold_btc", "BTC-USD", "CRYPTO", "a long crypto hold, same accounting"),
    ("BH-TLT", "buyhold_tlt", "TLT", "BOND", "long-duration Treasuries - the bond class yardstick"),
    ("BH-IEF", "buyhold_ief", "IEF", "BOND", "intermediate Treasuries, second bond yardstick"),
    ("BH-ES", "buyhold_es", "ES=F", "FUTURES", "S&P 500 e-mini futures - the futures class yardstick"),
]


def _local_cache(sym):
    fname = "%s_1d.csv" % sym.replace("=", "_").replace("-", "_")
    for cand in (CACHE, ROOT / "data" / "cache" / "hub_scan",
                 ROOT / "data" / "cache" / "etf_fwd",
                 ROOT / "data" / "cache" / "live_daily",
                 ROOT / "data" / "research_cache"):
        p = cand / fname
        if p.exists():
            return p
    return None


def closes(sym):
    CACHE.mkdir(parents=True, exist_ok=True)
    # Local price cache first (hub_scan / etf_fwd / buyhold snapshots); only fall
    # back to a network fetch when this machine has no copy at all.
    p = _local_cache(sym)
    fresh = False
    if p is None:
        p = CACHE / ("%s_1d.csv" % sym.replace("=", "_").replace("-", "_"))
    if p.exists() and not os.environ.get("REFRESH"):
        age = (dt.datetime.now() - dt.datetime.fromtimestamp(p.stat().st_mtime)).days
        fresh = age <= 2
    if not fresh:
        import yfinance as yf
        df = yf.download(sym, period="%dy" % (YEARS + 1), interval="1d", progress=False,
                         auto_adjust=True)
        if df is None or len(df) == 0:
            raise RuntimeError("empty yfinance %s" % sym)
        if getattr(df.columns, "nlevels", 1) > 1:
            df.columns = [c[0] for c in df.columns]
        df = df.dropna()
        with open(p, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["Date", "close"])
            for ts, r in df.iterrows():
                w.writerow([str(ts)[:10], float(r["Close"])])
    out = []
    with open(p) as fh:
        for r in csv.DictReader(fh):
            try:
                out.append((r["Date"][:10], float(r["close"])))
            except (KeyError, ValueError):
                continue
    return out


def annual_trades(bars, cost_bps):
    by_year = {}
    for d, c in bars:
        by_year.setdefault(d[:4], []).append((d, c))
    trs = []
    for y in sorted(by_year):
        days = by_year[y]
        if len(days) < 20:
            continue  # partial year: not a holding period
        entry_d, entry_px = days[0]
        exit_d, exit_px = days[-1]
        gross = (exit_px / entry_px - 1.0) * 100.0
        trs.append({"symbol": None, "side": "LONG", "signal_ts": entry_d,
                    "entry_ts": entry_d, "entry_px": round(entry_px, 6),
                    "exit_ts": exit_d, "exit_px": round(exit_px, 6),
                    "exit_reason": "YEAR_END_HOLD", "cost_bps_rt": cost_bps,
                    "gross_pct": round(gross, 4),
                    "net_pct": round(gross - cost_bps / 100.0, 4), "tier": "BACKTEST"})
    return trs


def main():
    rules = {}
    for rid, name, sym, cls, why in ROWS:
        try:
            bars = closes(sym)
        except Exception as exc:
            print("%-8s %-6s ERR %s" % (rid, sym, str(exc)[:70]))
            continue
        trs = annual_trades(bars, COST_BPS)
        for t in trs:
            t["symbol"] = sym
        if len(trs) < 3:
            print("%-8s %-6s only %d years, skipped" % (rid, sym, len(trs)))
            continue
        vals = [t["net_pct"] for t in trs]
        mean = statistics.mean(vals)
        sd = statistics.stdev(vals)
        eq = 1.0
        for v in vals:
            eq *= (1 + v / 100.0)
        yrs = len(vals)
        ann_geo = (eq ** (1 / yrs) - 1) * 100
        rules[name] = {
            "id": rid, "asset_class": cls, "family": "buy_and_hold", "universe": [sym],
            "interval": "1d", "cost_bps_rt": COST_BPS, "tier": "BACKTEST",
            "data_source": "data/cache/buyhold/*_1d.csv (yfinance, auto_adjust, no dividends)",
            "code_path": "tools/buyhold_baseline.py",
            "window": "%s to %s" % (trs[0]["entry_ts"], trs[-1]["exit_ts"]),
            "rule": "Buy and hold: enter at the first close of each calendar year, exit at the last",
            "falsifier": "not applicable - this is the benchmark, not a claim",
            "horizon": "LONG_TERM",
            "note": why,
            "trades": trs,
            "summary": {"n": len(vals), "mean_net_pct": round(mean, 4),
                        "t": round(mean / (sd / len(vals) ** 0.5), 2) if sd else None,
                        "pf": round(sum(v for v in vals if v > 0) /
                                    abs(sum(v for v in vals if v <= 0)), 2)
                        if any(v <= 0 for v in vals) else None,
                        "ann_geometric_pct": round(ann_geo, 2)},
            "row": {"agent": "buffy", "id": rid, "name": name, "asset_class": cls,
                    "side": "LONG", "status": "OBSERVE",
                    "rule": "Buy and hold: enter at the first close of each calendar year, exit at the last",
                    "data_source": "yfinance", "cost_bps_rt": COST_BPS,
                    "hold": "1 year+ (baseline)", "required_n": 10,
                    "falsifier": "not applicable - this is the benchmark, not a claim",
                    "source_doc": "tools/buyhold_baseline.py",
                    "evidence": {"n": 0, "window": "not yet measured"}},
        }
        print("%-8s %-6s n=%2d mean=%+.2f%% ann=%+.1f%% (SPY is the reference row)"
              % (rid, sym, len(vals), mean, ann_geo))

    doc = {"generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
           "note": ("Buy-and-hold baselines, one trade per calendar year, same cost "
                    "convention as the rest of the hub. Prices are vendor closes with "
                    "no dividends, so these understate a dividend-paying hold slightly."),
           "rules": rules}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = str(OUT) + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(doc, fh, indent=1)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, OUT)
    print("wrote", OUT.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
