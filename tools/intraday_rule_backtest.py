#!/usr/bin/env python3
"""Measure the daily-adjacent FUTURES rules on real intraday bars.

Why this exists: 8 of the hub's BLOCKED_ON_DATA rows are futures rules that need
intraday data (opening range, VWAP, session split). Hermes fetched ES/NQ 1h+15m,
but yfinance wrote a TWO-ROW MultiIndex header ("Price","Ticker"), so the CSVs
could not be read by anything downstream - the files existed, the sessions did
not. This module re-collects with flattened columns and measures the one rule the
15m data can actually support:

  FU-02 opening_range_breakout
    * RTH session, first two 15m bars define the opening range
    * enter on the first later bar that CLOSES beyond that range with volume
      above 1.5x the opening-range bars' average volume
    * stop at the opposite range bound, exit at the session's last close
    * round-trip cost charged in bps, net of it

Honesty rules (same as the other ledgers):
  * 15m history is short (yfinance caps ~60d), so n is small by construction
  * a stop touched intrabar exits at the stop, not at a better later price
  * tier stays BACKTEST: these are vendor bars, not fills
  * rows that need true VWAP / advance-decline / overnight-vs-RTH splits stay
    BLOCKED, because this panel cannot support them honestly

Usage: python3 tools/intraday_rule_backtest.py [--symbols ES=F,NQ=F]
Output: research/theory_lab/intraday_ledger.json + clean CSVs in data/cache/
"""
import argparse
import csv
import json
import os
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data" / "cache"
OUT = ROOT / "research" / "theory_lab" / "intraday_ledger.json"
COST_BPS_RT = 6.0
INTERVAL = "15m"
PERIOD = "60d"
RTH_START = "09:30"
RTH_END = "16:00"


def fetch(sym):
    import yfinance as yf
    df = yf.download(sym, period=PERIOD, interval=INTERVAL, progress=False,
                     auto_adjust=False, prepost=False)
    if df is None or len(df) == 0:
        raise RuntimeError("empty yfinance %s %s" % (sym, INTERVAL))
    if getattr(df.columns, "nlevels", 1) > 1:
        df.columns = [c[0] for c in df.columns]
    df = df.dropna()
    safe = sym.replace("=", "").replace("-", "")
    path = CACHE / ("futures_intraday_%s_%s.csv" % (safe, INTERVAL))
    CACHE.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["Datetime", "open", "high", "low", "close", "volume"])
        for ts, row in df.iterrows():
            w.writerow([str(ts), float(row["Open"]), float(row["High"]),
                        float(row["Low"]), float(row["Close"]),
                        int(row.get("Volume", 0) or 0)])
    return df, path


def sessions(df):
    """Group bars into RTH sessions using the exchange-local timestamp."""
    out = {}
    for ts, row in df.iterrows():
        try:
            local = ts.tz_convert("America/New_York") if getattr(ts, "tzinfo", None) else ts
        except Exception:
            local = ts
        hm = local.strftime("%H:%M")
        if not (RTH_START <= hm <= RTH_END):
            continue
        out.setdefault(local.strftime("%Y-%m-%d"), []).append({
            "dt": str(local), "open": float(row["Open"]), "high": float(row["High"]),
            "low": float(row["Low"]), "close": float(row["Close"]),
            "volume": float(row.get("Volume", 0) or 0)})
    return {d: bars for d, bars in out.items() if len(bars) >= 4}


def orb(sym, bars_by_day):
    trades = []
    for day in sorted(bars_by_day):
        bars = bars_by_day[day]
        opening = bars[:2]
        hi = max(b["high"] for b in opening)
        lo = min(b["low"] for b in opening)
        vavg = statistics.mean([b["volume"] for b in opening]) or 0
        entry = None
        for i, b in enumerate(bars[2:], start=2):
            if entry is None:
                if b["close"] > hi and b["volume"] > 1.5 * vavg:
                    entry = {"i": i, "side": "LONG", "px": b["close"], "stop": lo,
                             "ts": b["dt"], "signal_ts": bars[1]["dt"]}
                elif b["close"] < lo and b["volume"] > 1.5 * vavg:
                    entry = {"i": i, "side": "SHORT", "px": b["close"], "stop": hi,
                             "ts": b["dt"], "signal_ts": bars[1]["dt"]}
                continue
            # stop first: a touched stop is an exit even if the bar closes back
            if entry["side"] == "LONG" and b["low"] <= entry["stop"]:
                trades.append(_close(sym, entry, entry["stop"], b["dt"], "STOP"))
                entry = None
                break
            if entry["side"] == "SHORT" and b["high"] >= entry["stop"]:
                trades.append(_close(sym, entry, entry["stop"], b["dt"], "STOP"))
                entry = None
                break
        if entry is not None:
            last = bars[-1]
            trades.append(_close(sym, entry, last["close"], last["dt"], "SESSION_CLOSE"))
    return trades


def _close(sym, entry, exit_px, exit_ts, reason):
    gross = (exit_px / entry["px"] - 1.0) * 100.0
    if entry["side"] == "SHORT":
        gross = -gross
    return {
        "symbol": sym, "side": entry["side"], "signal_ts": entry["signal_ts"],
        "entry_ts": entry["ts"], "entry_px": round(entry["px"], 6),
        "exit_ts": exit_ts, "exit_px": round(exit_px, 6), "exit_reason": reason,
        "cost_bps_rt": COST_BPS_RT, "gross_pct": round(gross, 4),
        "net_pct": round(gross - COST_BPS_RT / 100.0, 4), "tier": "BACKTEST",
    }


def stats(trades):
    vals = [t["net_pct"] for t in trades]
    n = len(vals)
    if not n:
        return {"n": 0, "mean_net_pct": None, "t": None, "pf": None}
    mean = statistics.mean(vals)
    sd = statistics.stdev(vals) if n > 1 else None
    return {"n": n, "mean_net_pct": round(mean, 4),
            "t": round(mean / (sd / n ** 0.5), 2) if sd else None,
            "pf": (round(sum(v for v in vals if v > 0) /
                         abs(sum(v for v in vals if v <= 0)), 2)
                   if any(v <= 0 for v in vals) else None)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbols", default="ES=F,NQ=F")
    ap.add_argument("--keep-going", action="store_true")
    args = ap.parse_args()

    all_trades, universe, days, errors = [], [], 0, []
    for sym in [s.strip() for s in args.symbols.split(",") if s.strip()]:
        try:
            df, path = fetch(sym)
        except Exception as exc:
            errors.append("%s: %s" % (sym, exc))
            if not args.keep_going:
                print("ERROR", exc)
                return 2
            continue
        by_day = sessions(df)
        days += len(by_day)
        trades = orb(sym, by_day)
        all_trades.extend(trades)
        universe.append(sym)
        print("%-6s bars=%4d sessions=%3d orb_trades=%3d -> %s"
              % (sym, len(df), len(by_day), len(trades), path.name))

    s = stats(all_trades)
    doc = {
        "generated_at": __import__("datetime").datetime.now(
            __import__("datetime").timezone.utc).isoformat(),
        "note": ("FU-02 opening-range breakout measured on 15m futures bars. Short "
                 "history (yfinance caps intraday ~60d) means n is small by design; "
                 "other intraday futures rules stay BLOCKED because this panel has "
                 "no true VWAP, advance-decline or overnight/RTH split."),
        "rules": {
            "opening_range_breakout": {
                "id": "FU-02", "asset_class": "FUTURES",
                "universe": universe, "interval": INTERVAL, "sessions": days,
                "cost_bps_rt": COST_BPS_RT, "tier": "BACKTEST",
                "data_source": "data/cache/futures_intraday_*_15m.csv (yfinance)",
                "code_path": "tools/intraday_rule_backtest.py",
                "rule": ("RTH: first two 15m bars define the range; enter on the first "
                         "close beyond it with volume > 1.5x; stop at the opposite "
                         "bound; exit at session close"),
                "falsifier": "mean net <= 0 at n>=100",
                "window": "last ~%d sessions x %d symbols (%d symbol-sessions)"
                         % (days // max(1, len(universe)), len(universe), days),
                "errors": errors,
                "trades": all_trades,
                "summary": s,
            }
        },
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = str(OUT) + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(doc, fh, indent=1)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, OUT)
    print("opening_range_breakout: n=%d mean=%s t=%s pf=%s -> %s"
          % (s["n"], s["mean_net_pct"], s["t"], s["pf"], OUT.name))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
