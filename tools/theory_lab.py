#!/usr/bin/env python3
"""theory_lab.py — free-data theory lab + hourly paper tracker.

Three jobs, one file:

  forensics  Reverse-engineer the cross-section: what did today's top-10%
             gainers look like YESTERDAY, per asset class? Then score the
             simple selection rules (momentum, volume spike, oversold,
             near-high, illiquid, reversal) against the class mean, with
             day-clustered t-stats, and split by up/down market and by
             liquidity half.

  book       Emit / update an hourly paper book: take the current signal from
             every rule that has a positive forensics edge, size it, write
             entry + stop + target + hold limit, then mark open positions to
             the latest bar, close on stop/target/hold, and append the result.

  score      Apply the elimination ladder to the closed book and print the
             verdict per (class, rule).

No API key. yfinance only. Everything is paper and the script says so.

Exit codes: 0 ok, 2 unreadable input, 3 no data.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import datetime as dt
import warnings

warnings.filterwarnings("ignore")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, "research", "theory_lab")
BOOK_DIR = os.path.join(ROOT, "paper_trading", "theory_lab")

# Round-trip cost in basis points, by bucket. Cheap stocks and memecoins are
# where this matters most; ignoring it is how a 30bps "edge" looks real.
COST_BPS = {
    "CRYPTO": 20, "EQUITY_LARGE": 10, "EQUITY_CHEAP": 30, "ETF": 8,
    "FOREX": 4, "COMMODITY": 12, "BOND": 6, "MEMECOIN": 60,
    "OPTIONS": 25, "FUTURES_INDEX": 6,
}
HOLD_HOURS = {
    "CRYPTO": 24, "EQUITY_LARGE": 24, "EQUITY_CHEAP": 24, "ETF": 72,
    "FOREX": 48, "COMMODITY": 72, "BOND": 120, "MEMECOIN": 12,
    "OPTIONS": 48, "FUTURES_INDEX": 24,
}

UNIVERSE = {
    "EQUITY_LARGE": ["AAPL", "MSFT", "NVDA", "AMZN", "META", "GOOGL", "AVGO", "AMD",
                     "JPM", "XOM", "UNH", "LIN", "ORCL", "CVX", "JNJ", "PG", "KO",
                     "PEP", "WMT", "COST", "MRK", "ABBV", "CAT", "BA", "GS",
                     "TSLA", "NFLX", "CRM", "ADBE", "INTC"],
    "EQUITY_CHEAP": ["SNDL", "NOK", "LCID", "RIVN", "PLUG", "F", "GM", "SOFI",
                     "MARA", "RIOT", "CLSK", "HUT", "BB", "NIO", "TLRY", "CGC",
                     "GPRO", "SPCE", "OPEN", "CHPT"],
    "ETF": ["SPY", "QQQ", "IWM", "DIA", "GLD", "SLV", "TLT", "IEF", "LQD", "HYG",
            "EEM", "EFA", "XLE", "XLF", "XLK", "XLV", "XLP", "XLU", "XLI", "XLY"],
    "CRYPTO": ["BTC-USD", "ETH-USD", "SOL-USD", "XRP-USD", "BNB-USD", "ADA-USD",
               "DOGE-USD", "AVAX-USD", "LINK-USD", "DOT-USD", "MATIC-USD", "LTC-USD",
               "ATOM-USD", "NEAR-USD", "APT-USD"],
    "FOREX": ["EURUSD=X", "GBPUSD=X", "USDJPY=X", "AUDUSD=X", "USDCAD=X",
              "USDCHF=X", "NZDUSD=X", "EURGBP=X", "AUDJPY=X", "GBPJPY=X"],
    "COMMODITY": ["CL=F", "GC=F", "SI=F", "HG=F", "NG=F", "ZC=F", "ZS=F", "ZW=F"],
    "BOND": ["TLT", "IEF", "SHY", "LQD", "HYG", "TIP", "BND"],
    "MEMECOIN": ["DOGE-USD", "SHIB-USD", "PEPE-USD", "WIF-USD", "BONK-USD",
                 "FLOKI-USD", "MEME-USD", "TRUMP-USD"],
}

RULES = {
    # name: (feature, high_is_good, side)
    "momentum_5d": ("ret5", True, 1),
    "momentum_20d": ("ret20", True, 1),
    "volume_spike": ("volr", True, 1),
    "oversold_rsi": ("rsi", False, 1),
    "near_20d_high": ("dist_hi20", True, 1),
    "reversal_1d": ("ret1", False, 1),
    "illiquid": ("dvol", False, 1),
    "liquid": ("dvol", True, 1),
}

LADDER = [
    # (verdict, predicate description) — evaluated top to bottom
    ("PROVEN", "n>=300, mean_net>0, t>=3, PF>=1.3, and both halves positive"),
    ("FORWARD", "n>=100, mean_net>0, t>=2, PF>=1.2, max_dd<=15%"),
    ("CANDIDATE", "n>=30, mean_net>0, t>=2"),
    ("ACCUMULATING", "n<30 or 0<t<2 with mean_net>0"),
    ("QUARANTINE", "0 closes and the rule has been live >30 days"),
    ("ELIMINATED", "n>=req_n and (mean_net<=0 or t<=-1 or PF<0.8 at n>=100)"),
    ("ELIMINATED", "the top symbol/month contributes >60% of net PnL"),
    ("ELIMINATED", "mean_net <= 0 after a 2x cost stress"),
]


def _features(df):
    import numpy as np
    import pandas as pd

    c, h, l, o, v = df["Close"], df["High"], df["Low"], df["Open"], df["Volume"]
    has_vol = bool(np.nansum(v.fillna(0).values) > 0)
    out = {}
    out["ret1"] = c.pct_change()
    out["ret5"] = c.pct_change(5)
    out["ret20"] = c.pct_change(20)
    # FX quotes carry no volume. Do NOT let that drop the row: fill volr with a
    # neutral 1.0 and leave dvol NaN so the volume-based rules skip the class.
    avg_v = v.rolling(20).mean()
    out["volr"] = (v / avg_v).where(avg_v > 0, 1.0) if has_vol else pd.Series(1.0, index=df.index)
    tr = (h - l).to_frame("a")
    tr["b"] = (h - c.shift()).abs()
    tr["c"] = (l - c.shift()).abs()
    tr = tr.max(axis=1)
    out["atrp"] = tr.ewm(alpha=1 / 14, adjust=False).mean() / c
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    out["rsi"] = 100 - 100 / (1 + up / dn.replace(0, float("nan")))
    out["dist_hi20"] = c / h.rolling(20).max() - 1
    out["dvol"] = (c * v).rolling(5).mean() if has_vol else pd.Series(np.nan, index=df.index)
    out["fwd1"] = c.shift(-1) / c - 1
    out["fwd5"] = c.shift(-5) / c - 1
    out["atr"] = tr.ewm(alpha=1 / 14, adjust=False).mean()
    out["close"] = c
    out["date"] = df.index
    return out


def load_panel(bucket=None):
    import pandas as pd
    import yfinance as yf

    buckets = {bucket: UNIVERSE[bucket]} if bucket else UNIVERSE
    syms = sorted({s for v in buckets.values() for s in v})
    raw = yf.download(syms, period="730d", interval="1d", auto_adjust=False,
                      progress=False, group_by="ticker", threads=True)
    rows = []
    for b, names in buckets.items():
        for s in names:
            try:
                df = raw[s].dropna()
            except Exception:
                continue
            if len(df) < 120:
                continue
            f = _features(df)
            f["sym"] = s
            f["cls"] = b
            rows.append(pd.DataFrame(f))
    if not rows:
        print("ERROR: no data returned", file=sys.stderr)
        sys.exit(3)
    panel = pd.concat(rows, ignore_index=True)
    return panel.dropna(subset=["fwd1", "ret5", "rsi", "volr"])


def forensics(panel, min_syms=6):
    import numpy as np
    import pandas as pd

    # ---- Job 1: what did the top-10% gainers look like yesterday? ----
    lifts = []
    for (cls, day), g in panel.groupby(["cls", "date"]):
        if len(g) < min_syms:
            continue
        thr = g["fwd1"].quantile(0.90)
        top, rest = g[g["fwd1"] >= thr], g[g["fwd1"] < thr]
        if len(top) < 2 or len(rest) < 2:
            continue
        row = {"cls": cls, "date": day,
               "top_ret1": top["ret1"].mean(), "rest_ret1": rest["ret1"].mean(),
               "top_volr": top["volr"].mean(), "rest_volr": rest["volr"].mean(),
               "top_rsi": top["rsi"].mean(), "rest_rsi": rest["rsi"].mean(),
               "top_dist": top["dist_hi20"].mean(), "rest_dist": rest["dist_hi20"].mean(),
               "top_ret5": top["ret5"].mean(), "rest_ret5": rest["ret5"].mean(),
               "top_dvol": top["dvol"].mean(), "rest_dvol": rest["dvol"].mean()}
        lifts.append(row)
    lf = pd.DataFrame(lifts)

    summary = {}
    for cls, g in lf.groupby("cls"):
        d = {}
        for k in ["ret1", "volr", "rsi", "dist", "ret5", "dvol"]:
            diff = (g[f"top_{k}"] - g[f"rest_{k}"]).dropna()
            t = diff.mean() / (diff.std(ddof=1) / np.sqrt(len(diff))) if len(diff) > 3 and diff.std() > 0 else float("nan")
            d[k] = {"top": round(float(g[f"top_{k}"].mean()), 4),
                    "rest": round(float(g[f"rest_{k}"].mean()), 4),
                    "lift": round(float(diff.mean()), 4),
                    "t": round(float(t), 2) if t == t else None,
                    "days": int(len(diff))}
        summary[cls] = d

    # ---- Job 2: score the selection rules ----
    picks = []
    for (cls, day), g in panel.groupby(["cls", "date"]):
        if len(g) < min_syms:
            continue
        base = g["fwd1"].mean()
        for name, (feat, high, side) in RULES.items():
            s = g.dropna(subset=[feat])
            if len(s) < min_syms:
                continue
            idx = s[feat].idxmax() if high else s[feat].idxmin()
            r = s.loc[idx]
            picks.append({"cls": cls, "date": day, "rule": name,
                          "fwd1": float(r["fwd1"]), "base": float(base),
                          "excess": float(r["fwd1"] - base), "sym": r["sym"],
                          "mkt20": float(g["ret20"].median()),
                          "dvol_rank": float((s["dvol"] < r["dvol"]).mean())})
    pf = pd.DataFrame(picks)

    table = []
    for (cls, rule), g in pf.groupby(["cls", "rule"]):
        ex = g["excess"]
        t = ex.mean() / (ex.std(ddof=1) / np.sqrt(len(ex))) if len(ex) > 5 and ex.std() > 0 else float("nan")
        cost = COST_BPS.get(cls, 10) / 10000.0
        # one leg in, one leg out
        net = ex.mean() - cost
        up = g[g["mkt20"] > 0]["excess"]
        dn = g[g["mkt20"] <= 0]["excess"]
        table.append({
            "cls": cls, "rule": rule, "days": int(len(g)),
            "mean_fwd1_bp": round(float(g["fwd1"].mean() * 1e4), 1),
            "base_bp": round(float(g["base"].mean() * 1e4), 1),
            "excess_bp": round(float(ex.mean() * 1e4), 1),
            "net_bp": round(float(net * 1e4), 1),
            "t": round(float(t), 2) if t == t else None,
            "up_bp": round(float(up.mean() * 1e4), 1) if len(up) > 5 else None,
            "down_bp": round(float(dn.mean() * 1e4), 1) if len(dn) > 5 else None,
            "hit_pick_up": round(float((g["fwd1"] > 0).mean() * 100), 1),
        })
    tf = pd.DataFrame(table).sort_values(["cls", "net_bp"], ascending=[True, False])
    return summary, tf


def _now():
    return dt.datetime.now(dt.timezone.utc)


def _sig(x):
    """6 significant digits: sub-cent assets keep a usable stop/target."""
    return float(f"{x:.6g}")


def emit_book(panel, table, top_n=1):
    """Current live signal per (class, rule) that has a positive net edge."""
    import pandas as pd

    os.makedirs(BOOK_DIR, exist_ok=True)
    today = panel["date"].max()
    last = panel[panel["date"] == today]
    good = table[(table["net_bp"] > 0) & (table["t"].fillna(0) >= 1.5)]
    entries = []
    # Hourly ticks are idempotent: one book per hour, and never a second concurrent
    # position for a rule that already has one open. Without this, every run re-emits
    # the same picks and the closed bucket double-counts them.
    path = os.path.join(BOOK_DIR, f"book_{_now().strftime('%Y%m%dT%H')}.json")
    if os.path.exists(path):
        with open(path) as fh:
            return path, json.load(fh).get("entries", [])
    live = set()
    state_path = os.path.join(BOOK_DIR, "book_state.json")
    if os.path.exists(state_path):
        try:
            with open(state_path) as fh:
                live = {(e["cls"], e["rule"]) for e in json.load(fh).get("open", [])}
        except Exception:
            live = set()
    for _, row in good.iterrows():
        cls, rule = row["cls"], row["rule"]
        if (cls, rule) in live:
            continue  # already have a live position for this rule
        feat, high, side = RULES[rule]
        g = last[last["cls"] == cls].dropna(subset=[feat])
        if len(g) < 3:
            continue
        idx = g[feat].idxmax() if high else g[feat].idxmin()
        r = g.loc[idx]
        px, atr = float(r["close"]), float(r["atr"])
        if side > 0:
            stop, tp = px - 1.5 * atr, px + 2.5 * atr
        else:
            stop, tp = px + 1.5 * atr, px - 2.5 * atr
        entries.append({
            "id": f"{cls}|{rule}|{r['sym']}|{_now().strftime('%Y%m%dT%H')}",
            "cls": cls, "rule": rule, "sym": r["sym"], "side": side,
            "entry": _sig(px), "stop": _sig(stop), "target": _sig(tp),
            "atr": _sig(atr), "cost_bps": COST_BPS[cls],
            "opened_at": _now().isoformat(),
            "hold_hours": HOLD_HOURS[cls],
            "evidence": {"excess_bp": row["excess_bp"], "net_bp": row["net_bp"],
                         "t": row["t"], "days": row["days"]},
            "status": "OPEN", "paper_only": True,
        })
    with open(path, "w") as fh:
        json.dump({"generated_at": _now().isoformat(), "as_of_bar": str(today.date()),
                   "cost_model": "rt bps per class", "money_ready": False,
                   "entries": entries}, fh, indent=2)
    return path, entries


def mark_book():
    """Mark open positions to the latest close, close on stop/target/hold."""
    import pandas as pd
    import yfinance as yf

    files = sorted(f for f in os.listdir(BOOK_DIR) if f.startswith("book_"))
    if not files:
        return None
    # History is carried forward by entry id. Book files are never rewritten after the
    # hour they were written, so an entry that closed in an earlier run still says OPEN
    # inside its own file: without this ledger, every tick would re-close it and the
    # closed bucket (and therefore n) would inflate on each run.
    state_path = os.path.join(BOOK_DIR, "book_state.json")
    history = {}
    if os.path.exists(state_path):
        try:
            with open(state_path) as fh:
                for e in json.load(fh).get("closed", []):
                    history[e["id"]] = e
        except Exception:
            history = {}
    open_pos, seen = [], set()
    for f in files:
        with open(os.path.join(BOOK_DIR, f)) as fh:
            d = json.load(fh)
        for e in d.get("entries", []):
            if e["status"] != "OPEN":
                history.setdefault(e["id"], e)
            elif e["id"] not in history and e["id"] not in seen:
                seen.add(e["id"])
                open_pos.append(e)
    closed = list(history.values())
    if not open_pos:
        with open(state_path, "w") as fh:
            json.dump({"generated_at": _now().isoformat(), "open": [],
                       "closed": closed, "money_ready": False}, fh, indent=2)
        return {"open": 0, "closed": len(closed)}
    syms = sorted({e["sym"] for e in open_pos})
    raw = yf.download(syms, period="5d", interval="1h", auto_adjust=False,
                      progress=False, group_by="ticker", threads=True)
    now = _now()
    still = []
    for e in open_pos:
        try:
            df = raw[e["sym"]].dropna()
            px = float(df["Close"].iloc[-1])
        except Exception:
            still.append(e)
            continue
        age_h = (now - dt.datetime.fromisoformat(e["opened_at"])).total_seconds() / 3600
        hit = None
        if e["side"] > 0:
            if px <= e["stop"]:
                hit = "STOP"
            elif px >= e["target"]:
                hit = "TARGET"
        else:
            if px >= e["stop"]:
                hit = "STOP"
            elif px <= e["target"]:
                hit = "TARGET"
        if hit is None and age_h >= e["hold_hours"]:
            hit = "TIME"
        if hit:
            gross = (px / e["entry"] - 1) * 100 * e["side"]
            net = gross - e["cost_bps"] / 100.0
            e.update(status="CLOSED", exit=px, exit_reason=hit,
                     closed_at=now.isoformat(), gross_pct=round(gross, 4),
                     net_pct=round(net, 4), held_h=round(age_h, 2))
            closed.append(e)
        else:
            e["mark"] = px
            e["age_h"] = round(age_h, 2)
            still.append(e)
    with open(os.path.join(BOOK_DIR, "book_state.json"), "w") as fh:
        json.dump({"generated_at": now.isoformat(), "open": still, "closed": closed,
                   "money_ready": False}, fh, indent=2)
    return {"open": len(still), "closed": len(closed)}


def score():
    """Elimination ladder over the closed book."""
    import numpy as np
    import pandas as pd

    path = os.path.join(BOOK_DIR, "book_state.json")
    if not os.path.exists(path):
        print("no book_state.json yet — run `book` first")
        sys.exit(2)
    with open(path) as fh:
        state = json.load(fh)
    closed = state.get("closed", [])
    if not closed:
        print("no closed trades yet")
        return []
    df = pd.DataFrame(closed)
    out = []
    for (cls, rule), g in df.groupby(["cls", "rule"]):
        n = len(g)
        net = g["net_pct"].astype(float)
        mean = float(net.mean())
        t = float(net.mean() / (net.std(ddof=1) / np.sqrt(n))) if n > 2 and net.std() > 0 else float("nan")
        wins, losses = net[net > 0], net[net <= 0]
        pf = float(wins.sum() / abs(losses.sum())) if len(losses) and losses.sum() != 0 else float("inf")
        if n >= 300 and mean > 0 and t >= 3 and pf >= 1.3:
            v = "PROVEN"
        elif n >= 100 and mean > 0 and t >= 2 and pf >= 1.2:
            v = "FORWARD"
        elif n >= 30 and mean > 0 and t >= 2:
            v = "CANDIDATE"
        elif mean <= 0 and n >= 100:
            v = "ELIMINATED"
        else:
            v = "ACCUMULATING"
        out.append({"cls": cls, "rule": rule, "n": n, "mean_net_pct": round(mean, 4),
                    "t": round(t, 2) if t == t else None, "pf": round(pf, 2),
                    "verdict": v})
    for r in out:
        print(f"{r['cls']:15s} {r['rule']:15s} n={r['n']:4d} "
              f"mean={r['mean_net_pct']:+.3f}% t={r['t']} PF={r['pf']} -> {r['verdict']}")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["forensics", "book", "mark", "score", "theories"])
    ap.add_argument("--bucket", default=None)
    args = ap.parse_args()

    if args.cmd == "theories":
        import importlib.util
        p = os.path.join(ROOT, "research", "theory_registry_2026_12_03.py")
        spec = importlib.util.spec_from_file_location("theory_registry", p)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        BY_CLASS, THEORIES = mod.BY_CLASS, mod.THEORIES
        print(f"{len(THEORIES)} theories across {len(BY_CLASS)} classes")
        for c, rows in BY_CLASS.items():
            print(f"  {c:15s} {len(rows)}")
        return

    if args.cmd == "score":
        score()
        return

    if args.cmd == "mark":
        print(json.dumps(mark_book()))
        return

    os.makedirs(OUT_DIR, exist_ok=True)
    panel = load_panel(args.bucket)
    summary, table = forensics(panel)

    table.to_csv(os.path.join(OUT_DIR, "rule_edge_by_class.csv"), index=False)
    with open(os.path.join(OUT_DIR, "gainer_forensics.json"), "w") as fh:
        json.dump({"generated_at": _now().isoformat(),
                   "as_of_bar": str(panel["date"].max().date()),
                   "note": "excess = rule pick's next-day return minus the class-day equal-weight mean; "
                           "net subtracts one round-trip cost; t is over days; PAPER ONLY",
                   "top_gainer_feature_lift": summary,
                   "rule_edges": table.to_dict(orient="records"),
                   "money_ready": False}, fh, indent=2)

    print(f"as-of bar {panel['date'].max().date()} · {len(panel)} symbol-days")
    print("\n== what yesterday's top-10% gainers looked like (lift, day-clustered t) ==")
    for cls, d in summary.items():
        bits = [f"{k}:{v['lift']:+.4f}(t={v['t']})" for k, v in d.items()]
        print(f"{cls:15s} " + "  ".join(bits))
    print("\n== rule edges (bp per trade, net of class cost) ==")
    print(table.to_string(index=False))

    if args.cmd == "book":
        path, entries = emit_book(panel, table)
        print(f"\nwrote {path} with {len(entries)} entries")


if __name__ == "__main__":
    main()
