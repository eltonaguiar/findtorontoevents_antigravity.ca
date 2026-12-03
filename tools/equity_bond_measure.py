#!/usr/bin/env python3
"""Measure EQUITY and BOND on the panel we already have.

The per-class strip had no EQUITY or BOND evidence at all: five classes pooled
trades and three (EQUITY, BOND, PENNY) rendered empty. This script measures two
pre-registered rules on cached daily bars that were already in the repo:

  EQUITY  SPY  close > SMA200 -> long, exit when close < SMA200
  BOND    TLT  close > SMA200 -> long, exit when close < SMA200

Honesty rules, same as the futures ledger and PROTOCOL.md:
  * decision on bar i's close, execution at bar i+1's open (no lookahead)
  * round-trip cost charged in basis points (6 bps = 0.06%), net = gross - cost
  * an OPEN position is NOT written as a trade; it stays the row's current pick
  * tier is BACKTEST: these are cached bars, not forward paper results, so the
    rows cannot earn FORWARD or PROVEN on the hub

Output: research/theory_lab/equity_bond_ledger.json
"""
import csv
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data" / "research_cache"
LIVE = ROOT / "data" / "cache" / "live_daily"   # refreshed dailies, preferred when present
OUT = ROOT / "research" / "theory_lab" / "equity_bond_ledger.json"

SMA_WINDOW = 200

RULES = [
    {
        "name": "eq_spy_200d_trend",
        "id": "LAB-EQUITY-SPY200",
        "asset_class": "EQUITY",
        "symbol": "SPY",
        "cost_bps_rt": 10,   # COST["EQUITY"] in tools/strategy_hub.py
        "rule": "SPY: long when the daily close is above its 200-day SMA; exit when it closes below",
        "falsifier": "mean net <= 0 at n>=100 on cached daily bars",
    },
    {
        "name": "bond_tlt_200d_trend",
        "id": "LAB-BOND-TLT200",
        "asset_class": "BOND",
        "symbol": "TLT",
        "cost_bps_rt": 6,    # COST["BOND"] in tools/strategy_hub.py
        "rule": "TLT: long when the daily close is above its 200-day SMA; exit when it closes below",
        "falsifier": "mean net <= 0 at n>=100 on cached daily bars",
    },
]


def load_bars(path):
    bars = []
    with open(path, newline="") as fh:
        for r in csv.DictReader(fh):
            try:
                bars.append({
                    "date": r["Date"],
                    "open": float(r["open"]),
                    "close": float(r["close"]),
                })
            except (KeyError, ValueError):
                continue
    bars.sort(key=lambda b: b["date"])
    return bars


def sma(closes, i, w):
    if i + 1 < w:
        return None
    return sum(closes[i - w + 1:i + 1]) / w


def measure(rule, bars):
    closes = [b["close"] for b in bars]
    trades = []
    entry = None
    for i in range(len(bars) - 1):
        s = sma(closes, i, SMA_WINDOW)
        if s is None:
            continue
        if entry is None and closes[i] > s:
            nxt = bars[i + 1]
            entry = {
                "signal_ts": bars[i]["date"] + "T00:00:00Z",
                "entry_ts": nxt["date"] + "T00:00:00Z",
                "entry_px": round(nxt["open"], 6),
            }
        elif entry is not None and closes[i] < s:
            nxt = bars[i + 1]
            exit_px = nxt["open"]
            gross = (exit_px / entry["entry_px"] - 1.0) * 100.0
            trades.append({
                "symbol": rule["symbol"],
                "side": "LONG",
                "signal_ts": entry["signal_ts"],
                "entry_ts": entry["entry_ts"],
                "entry_px": entry["entry_px"],
                "exit_ts": nxt["date"] + "T00:00:00Z",
                "exit_px": round(exit_px, 6),
                "exit_reason": "SMA200_EXIT",
                "cost_bps_rt": rule["cost_bps_rt"],
                "gross_pct": round(gross, 4),
                "net_pct": round(gross - rule["cost_bps_rt"] / 100.0, 4),
                "tier": "BACKTEST",
            })
            entry = None
    still_open = entry  # never written as a trade
    return trades, still_open


def stats(trades):
    vals = [t["net_pct"] for t in trades]
    n = len(vals)
    if not n:
        return {"n": 0, "mean_net_pct": None, "t": None, "pf": None,
                "win_rate": None}
    mean = statistics.mean(vals)
    sd = statistics.stdev(vals) if n > 1 else None
    t = (mean / (sd / n ** 0.5)) if sd else None
    wins = sum(v for v in vals if v > 0)
    loss = abs(sum(v for v in vals if v <= 0))
    return {
        "n": n,
        "mean_net_pct": round(mean, 4),
        "t": round(t, 2) if t is not None else None,
        "pf": round(wins / loss, 2) if loss else None,
        "win_rate": round(100.0 * sum(1 for v in vals if v > 0) / n, 1),
    }


def main():
    rules = {}
    for rule in RULES:
        live = LIVE / (rule["symbol"] + ".csv")
        path = live if live.exists() else CACHE / (rule["symbol"] + ".csv")
        if not path.exists():
            print("SKIP %s: missing %s" % (rule["name"], path))
            continue
        bars = load_bars(path)
        trades, open_pick = measure(rule, bars)
        s = stats(trades)
        rules[rule["name"]] = {
            "id": rule["id"],
            "asset_class": rule["asset_class"],
            "universe": [rule["symbol"]],
            "rule": rule["rule"],
            "falsifier": rule["falsifier"],
            "cost_bps_rt": rule["cost_bps_rt"],
            "tier": "BACKTEST",
            "data_source": ("data/cache/live_daily (yfinance refresh)" if live.exists()
                            else "data/research_cache (local daily bars)"),
            "code_path": "tools/equity_bond_measure.py",
            "window": "%s to %s" % (bars[0]["date"], bars[-1]["date"]),
            "bars": len(bars),
            "current_pick": ({"symbol": rule["symbol"], "side": "LONG",
                              "entry_ts": open_pick["entry_ts"],
                              "entry_px": open_pick["entry_px"],
                              "note": "open position, not a trade"}
                             if open_pick else None),
            "trades": trades,
            "summary": s,
        }
        print("%-22s %-9s bars=%5d closed=%4d mean=%s t=%s"
              % (rule["name"], rule["asset_class"], len(bars), s["n"],
                 s["mean_net_pct"], s["t"]))

    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc = {
        "generated_at": __import__("datetime").datetime.now(
            __import__("datetime").timezone.utc).isoformat(),
        "protocol": "strategy-record/v1",
        "note": ("EQUITY and BOND measured on cached daily bars so the "
                 "per-class strip is not empty outside five classes. "
                 "BACKTEST tier, append-only, open positions excluded."),
        "rules": rules,
    }
    tmp = str(OUT) + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(doc, fh, indent=1)
        fh.flush()
        __import__("os").fsync(fh.fileno())
    __import__("os").replace(tmp, OUT)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
