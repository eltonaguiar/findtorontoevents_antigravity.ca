#!/usr/bin/env python3
"""Measure the OBSERVE rows that already have code and a daily panel.

The hub audit found 114 rows at n=0 and *all* of them already had a code_path on
disk. Nothing was missing except a runner: 97 rows said `data_source: yfinance`
and no engine ever touched them. This scanner closes that gap where - and only
where - the registered rule maps onto a family the daily panel can evaluate
without inventing a proxy.

What it refuses to do, on purpose:
  * OPTIONS rows stay blocked (no historical IV/OI; a snapshot cannot rank IV).
  * PENNY rows stay blocked (no survivorship-free small-cap panel here).
  * A row whose text matches no family is reported as UNMAPPED, not measured
    under a neighbouring name. Measuring something else and filing it under the
    original name is how a hub starts lying.
  * Every trade is stamped `tier: BACKTEST` and the ledger carries
    `proxy_universe: true` when the class basket stands in for the row's own
    symbols, because a backtest on a representative basket is not a forward fill.

Usage:
  python3 tools/hub_observe_scan.py            # scan + write ledger
  python3 tools/hub_observe_scan.py --dry-run  # report matches, write nothing
  REFRESH=1 python3 tools/hub_observe_scan.py  # ignore the price cache

Output: research/theory_lab/observe_ledger.json (merged by strategy_hub.py)
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HUB = ROOT / "docs" / "strategy_hub" / "strategies_hub.json"
OUT = ROOT / "research" / "theory_lab" / "observe_ledger.json"
CACHE = ROOT / "data" / "cache" / "hub_scan"
LOOKBACK_YEARS = 5

# Representative baskets. Chosen so every class has a liquid, survivorship-light
# panel; the ledger records that this is a proxy when it is not the row's own list.
BASKET = {
    "CRYPTO": ["BTC-USD", "ETH-USD", "SOL-USD"],
    "EQUITY": ["SPY", "QQQ", "AAPL", "MSFT", "NVDA"],
    "ETF": ["SPY", "QQQ", "IWM", "TLT", "GLD"],
    "FOREX": ["EURUSD=X", "GBPUSD=X", "USDJPY=X", "AUDUSD=X"],
    "COMMODITY": ["GC=F", "CL=F", "SI=F", "HG=F", "NG=F"],
    "BOND": ["TLT", "IEF", "HYG", "LQD", "SHY"],
    "FUTURES": ["ES=F", "NQ=F", "CL=F", "GC=F"],
    "MEMECOIN": ["DOGE-USD"],
}
# Classes the panel cannot support honestly, with the reason recorded in the ledger.
NOT_MEASURABLE = {
    "OPTIONS": "no historical option IV/OI series in this panel",
    "PENNY": "no survivorship-free small-cap panel in this panel",
}


def load_hub():
    with open(HUB) as fh:
        return json.load(fh)


def family_of(row):
    """Map a row's own text onto a measurable family, or return None.

    Matching is deliberately strict and keyword-based: a false match is worse than
    an UNMAPPED row, because it publishes the wrong rule's numbers under the
    original name.
    """
    name = str(row.get("name", "")).lower()
    txt = ("%s %s" % (name, row.get("rule", ""))).lower()
    # Match on the NAME, not the prose. Matching prose produced identical trade lists
    # for rows that are not the same rule (five FX rows landed on one zscore family,
    # two ETF rows on one trend filter). That is measuring the family and filing it
    # under the row's name - the exact failure this module exists to avoid.
    if "rsi" in name:
        return "rsi_reversion"
    if any(k in name for k in ("zscore", "z-score", "z_score", "fade", "mean_revert", "reversion")):
        return "zscore_fade"
    if any(k in name for k in ("breakout", "donchian", "52w", "new_high", "range_break")):
        return "breakout"
    if any(k in name for k in ("momentum", "tsmom")):
        return "momentum"
    if any(k in name for k in ("trend", "200d", "sma", "moving_average")):
        return "trend"
    return None


def bars(sym):
    """Daily bars from cache, refreshing only when stale or REFRESH=1."""
    CACHE.mkdir(parents=True, exist_ok=True)
    safe = sym.replace("=", "_").replace("^", "").replace("/", "_")
    # panel-filename-ok: WRITE target only (refreshes hold LOOKBACK_YEARS); reads use panel_file
    path = CACHE / ("%s_1d.csv" % safe)
    # Read the longest available file, but never write over it: a refresh here
    # downloads only LOOKBACK_YEARS=5, so writing to the cron's 20-year
    # EURUSD=X_1d.csv would truncate history everyone else reads. Refreshes go
    # to the sanitised name; the fresh copy is then what we read.
    try:
        from panel_paths import panel_file
    except ImportError:  # imported as tools.hub_observe_scan
        from tools.panel_paths import panel_file
    read_path = Path(panel_file(sym, CACHE) or path)
    fresh = False
    if read_path.exists() and not os.environ.get("REFRESH"):
        age = (dt.datetime.now() - dt.datetime.fromtimestamp(read_path.stat().st_mtime)).days
        fresh = age <= 2
    if not fresh:
        import yfinance as yf
        df = yf.download(sym, period="%dy" % LOOKBACK_YEARS, interval="1d",
                         progress=False, auto_adjust=True)
        if df is None or len(df) == 0:
            raise RuntimeError("empty yfinance %s" % sym)
        if getattr(df.columns, "nlevels", 1) > 1:
            df.columns = [c[0] for c in df.columns]
        df = df.dropna()
        with open(path, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["Date", "open", "high", "low", "close", "volume"])
            for ts, r in df.iterrows():
                w.writerow([str(ts)[:10], float(r["Open"]), float(r["High"]),
                            float(r["Low"]), float(r["Close"]),
                            int(r.get("Volume", 0) or 0)])
        read_path = path      # the copy just written is the one to read
    out = []
    with open(read_path) as fh:
        for r in csv.DictReader(fh):
            try:
                out.append({"d": r["Date"][:10], "o": float(r["open"]), "h": float(r["high"]),
                            "l": float(r["low"]), "c": float(r["close"]),
                            "v": float(r.get("volume") or 0)})
            except (KeyError, ValueError):
                continue
    return out


def sma(vals, i, n):
    if i + 1 < n:
        return None
    return sum(vals[i + 1 - n:i + 1]) / n


def stdev(vals, i, n):
    if i + 1 < n:
        return None
    w = vals[i + 1 - n:i + 1]
    return statistics.pstdev(w) if len(w) > 1 else None


def rsi(closes, i, n=14):
    if i < n:
        return None
    gains = losses = 0.0
    for k in range(i - n + 1, i + 1):
        ch = closes[k] - closes[k - 1]
        gains += max(ch, 0.0)
        losses += max(-ch, 0.0)
    if losses == 0:
        return 100.0
    rs = (gains / n) / (losses / n)
    return 100 - 100 / (1 + rs)


def signals(fam, bars_):
    """Yield (entry_index, exit_index, side) for one symbol, decided bar by bar.

    Signals use only information available at the signal bar's close, and entries
    fill at the NEXT bar's open, so no rule can trade on a price it could not see.
    """
    closes = [b["c"] for b in bars_]
    out = []
    i = 1
    n = len(bars_)
    while i < n - 1:
        sig = False
        side = "LONG"
        if fam == "trend":
            s = sma(closes, i, 200)
            sig = s is not None and closes[i] > s
            hold = 5
        elif fam == "breakout":
            hi = max(b["h"] for b in bars_[max(0, i - 20):i]) if i >= 20 else None
            sig = hi is not None and closes[i] > hi
            hold = 10
        elif fam == "momentum":
            sig = i >= 60 and closes[i] > closes[i - 60]
            hold = 20
        elif fam == "rsi_reversion":
            r = rsi(closes, i)
            sig = r is not None and r < 30
            hold = 10
        elif fam == "zscore_fade":
            m, sd = sma(closes, i, 20), stdev(closes, i, 20)
            sig = bool(m and sd) and (closes[i] - m) / sd < -2
            hold = 10
        else:
            return out
        if not sig:
            i += 1
            continue
        j = min(i + hold, n - 1)
        out.append((i, j, side))
        i = j + 1
    return out


def trades_for(row, fam, sym, bars_, cost_bps):
    trs = []
    for i, j, side in signals(fam, bars_):
        entry = bars_[i + 1]["o"]
        exit_px = bars_[j]["c"]
        if not entry or not exit_px:
            continue
        gross = (exit_px / entry - 1.0) * 100.0
        if side == "SHORT":
            gross = -gross
        trs.append({
            "symbol": sym, "side": side,
            "signal_ts": bars_[i]["d"], "entry_ts": bars_[i + 1]["d"],
            "entry_px": round(entry, 6), "exit_ts": bars_[j]["d"],
            "exit_px": round(exit_px, 6),
            "exit_reason": "HOLD_EXPIRY", "cost_bps_rt": cost_bps,
            "gross_pct": round(gross, 4),
            "net_pct": round(gross - cost_bps / 100.0, 4), "tier": "BACKTEST",
        })
    return trs


def summary(trs):
    vals = [t["net_pct"] for t in trs]
    n = len(vals)
    if n < 2:
        return {"n": n, "mean_net_pct": round(statistics.mean(vals), 4) if vals else None,
                "t": None, "pf": None}
    m, sd = statistics.mean(vals), statistics.stdev(vals)
    return {"n": n, "mean_net_pct": round(m, 4),
            "t": round(m / (sd / n ** 0.5), 2) if sd else None,
            "pf": round(sum(v for v in vals if v > 0) /
                        abs(sum(v for v in vals if v <= 0)), 2)
            if any(v <= 0 for v in vals) else None}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    doc = load_hub()
    # Select rows that are OBSERVE and either have no trades yet or were previously
    # measured by THIS scanner. Selecting only n==0 was self-erasing: the first run's
    # own evidence pushed its rows to n>0, so the second run dropped them and the
    # ledger shrank from 16 rows to 5. Rows with genuine (non-proxy) evidence are
    # never selected, so a real forward ledger cannot be overwritten here.
    def _scan_target(r):
        if r.get("status") != "OBSERVE":
            return False
        ev = r.get("evidence") or {}
        return (not ev.get("n")) or str(ev.get("measure_note") or "").startswith("family-proxy")
    rows = [r for r in doc["strategies"] if _scan_target(r)]
    print("OBSERVE rows at n=0:", len(rows))

    measured, unmapped, skipped = {}, [], {}
    cache = {}
    for r in rows:
        cls = r["asset_class"]
        if cls in NOT_MEASURABLE:
            skipped.setdefault(cls, []).append(r["id"])
            continue
        fam = family_of(r)
        if not fam:
            unmapped.append((r["id"], r["name"]))
            continue
        universe = r.get("universe") if isinstance(r.get("universe"), list) else None
        proxy = not universe
        universe = universe or BASKET.get(cls)
        if not universe:
            skipped.setdefault(cls, []).append(r["id"])
            continue
        cost = float(r.get("cost_bps_rt") or 5.0)
        trs = []
        for sym in universe:
            try:
                if sym not in cache:
                    cache[sym] = bars(sym)
                trs.extend(trades_for(r, fam, sym, cache[sym], cost))
            except Exception as exc:
                print("  %-12s %-22s %s ERR %s" % (r["id"], r["name"][:22], sym, str(exc)[:50]))
        if not trs:
            unmapped.append((r["id"], r["name"] + " (no signals)"))
            continue
        s = summary(trs)
        fp = tuple((x["symbol"], x["entry_ts"], x["exit_ts"], x["net_pct"]) for x in trs[:3])
        # Two rows that produce the same trades are not two pieces of evidence. The
        # duplicate is filed under the canonical row, never published as its own result.
        dup_of = None
        for prev, pv in measured.items():
            if pv.get("fingerprint") == fp:
                pv.setdefault("duplicate_rules", []).append(r["id"] + " " + r["name"])
                dup_of = prev
                break
        if dup_of:
            print("  %-12s %-22s == duplicate of %s - not counted" % (r["id"], r["name"][:22], dup_of))
            continue
        measured[r["name"]] = {
            "id": r["id"], "asset_class": cls, "family": fam,
            "universe": list(universe), "proxy_universe": proxy,
            "interval": "1d", "cost_bps_rt": cost, "tier": "BACKTEST",
            "data_source": "data/cache/hub_scan/*_1d.csv (yfinance, auto_adjust)",
            "code_path": "tools/hub_observe_scan.py",
            "window": "%s to %s (%dy lookback)" % (trs[0]["entry_ts"], trs[-1]["exit_ts"], LOOKBACK_YEARS),
            "rule": ("family %s evaluated on next-bar-open fills: %s"
                     % (fam, r.get("rule", "")[:160])),
            "falsifier": r.get("falsifier") or "mean net <= 0 at n>=100",
            "trades": trs, "summary": s, "fingerprint": fp,
        }
        print("  %-12s %-22s fam=%-12s n=%-4d mean=%+.3f%% t=%s%s"
              % (r["id"], r["name"][:22], fam, s["n"],
                 s["mean_net_pct"] or 0, s["t"], "  [PROXY]" if proxy else ""))

    ledger = {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "note": ("Daily-family measurement of previously unrun OBSERVE rows. "
                 "BACKTEST tier; next-bar-open fills; representative basket when the "
                 "row carried no universe. Unmapped rows are listed, not guessed."),
        "rules": measured,
        "unmapped": [{"id": i, "name": n} for i, n in unmapped],
        "not_measurable": {c: {"reason": NOT_MEASURABLE[c], "rows": ids}
                           for c, ids in skipped.items() if c in NOT_MEASURABLE},
    }
    print("\nmeasured %d rows, unmapped %d, blocked-by-class %d"
          % (len(measured), len(unmapped), sum(len(v) for v in skipped.values())))
    if args.dry_run:
        print("dry run: ledger not written")
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = str(OUT) + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(ledger, fh, indent=1)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, OUT)
    print("wrote", OUT.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
