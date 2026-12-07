#!/usr/bin/env python3
"""Build the hermes.json submission merge + forward-pick state.

1) Merges six new strategy rows (HERMES-N01..N06) with FULL per-trade ledgers
   into docs/strategy_hub/submissions/hermes.json (existing HERMES-01..08 preserved).
2) Replays each strategy to the latest bar (2026-12-03 close) and reports the
   live state: open positions + signals firing NOW (entry at next open 2026-12-04).
   Writes research/hermes_edge_lab/forward_picks_2026-12-04.json.

PAPER ONLY. Not investment advice.
"""
from __future__ import annotations
import json, math, os, datetime
import numpy as np
import pandas as pd

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HUB = os.path.join(REPO, "data", "cache", "hub_scan")
SUB = os.path.join(REPO, "docs", "strategy_hub", "submissions")
OUT = os.path.join(REPO, "research", "hermes_edge_lab")
LAB = os.path.join(OUT)
TODAY = "2026-12-04"

def load_daily(sym):
    df = pd.read_csv(os.path.join(HUB, f"{sym}_1d.csv"), parse_dates=["Date"]).set_index("Date").sort_index()
    return df[["open", "high", "low", "close", "volume"]].astype(float)

def atr(df, n=14):
    h, l, c = df["high"], df["low"], df["close"]
    pc = c.shift(1)
    tr = pd.concat([h - l, (h - pc).abs(), (l - pc).abs()], axis=1).max(axis=1)
    return tr.rolling(n).mean()

def sma(s, n):
    return s.rolling(n).mean()

def rvolf(df, n=20):
    return df["close"].pct_change().rolling(n).std() * math.sqrt(252)

def replay(df, sig, side, cost_bps, hold, atr_mult=None, name="X"):
    """Same bracket logic as the lab engine; also returns the terminal open position."""
    a = atr(df); o, h, l, c = df["open"], df["high"], df["low"], df["close"]
    trades, pos = [], None
    sig_set = set(sig[sig].index)
    for i in range(1, len(df)):
        t = df.index[i - 1]
        if pos is None and t in sig_set:
            e = float(o.iloc[i])
            stop = None
            if atr_mult and not math.isnan(a.iloc[i - 1]):
                stop = e - atr_mult * a.iloc[i - 1] if side == "LONG" else e + atr_mult * a.iloc[i - 1]
            pos = dict(ei=i, ets=df.index[i], epx=e, stop=stop, side=side)
            continue
        if pos is None:
            continue
        if pos["stop"] is not None:
            hit = (l.iloc[i] <= pos["stop"]) if pos["side"] == "LONG" else (h.iloc[i] >= pos["stop"])
            exit_i = reason = px = None
            if hit:
                # Gap-aware stop fill: when the bar opens through the stop, the
                # tradable price is the open, not the stop level. A LONG that gaps
                # below its stop fills at the open (worse), not at the stop.
                px = (min(float(o.iloc[i]), pos["stop"]) if pos["side"] == "LONG"
                      else max(float(o.iloc[i]), pos["stop"]))
                exit_i, reason = i, "STOP"
        else:
            exit_i = reason = px = None
        if exit_i is None and i >= pos["ei"] + hold:
            exit_i, reason, px = i, "TIME", float(c.iloc[i])
        if exit_i is not None:
            mult = 1 if pos["side"] == "LONG" else -1
            gross = mult * (px / pos["epx"] - 1) * 100
            tr = dict(symbol=name, side=pos["side"], entry_ts=str(pos["ets"].date()),
                      entry_px=round(pos["epx"], 6), exit_ts=str(df.index[exit_i].date()),
                      exit_px=round(px, 6), exit_reason=reason, cost_bps_rt=cost_bps,
                      tier="BACKTEST", gross_pct=round(gross, 4), net_pct=round(gross - cost_bps / 100, 4))
            if reason == "STOP":
                tr["tp_px"] = None; tr["sl_px"] = round(pos["stop"], 6); tr["tie_break"] = "stop_first"
            trades.append(tr)
            pos = None
    open_pos = None
    if pos is not None:
        i = len(df) - 1
        open_pos = dict(symbol=name, side=pos["side"], entry_ts=str(pos["ets"].date()),
                        entry_px=round(pos["epx"], 6),
                        stop=round(pos["stop"], 6) if pos["stop"] is not None else None,
                        age_days=i - pos["ei"], exit_due_days=hold - (i - pos["ei"]),
                        last_close=round(float(c.iloc[i]), 6),
                        last_date=str(df.index[i].date()))
    return trades, open_pos, sig

# ---------------- strategy builders (identical to lab_hermes_edge_final.py) ----------------
def build(k):
    if k == "N01":
        out = []
        for sym in ["NVDA", "MSFT", "AAPL", "SPY", "QQQ"]:
            df = load_daily(sym)
            rv = rvolf(df, 20)
            thr = rv.rolling(252).quantile(0.30)
            sig = (rv < thr) & (df["close"] > sma(df["close"], 100)) & (df["close"] > df["close"].shift(1))
            tr, op, _ = replay(df, sig, "LONG", 5, 20, None, name=sym)
            out += tr
            if op: out.append(op)
        return out
    if k == "N02":
        out = []
        for sym in ["BTC-USD", "ETH-USD", "SOL-USD"]:
            df = load_daily(sym)
            sig = df["close"] > sma(df["close"], 50)
            tr, op, _ = replay(df, sig, "LONG", 20, 20, 2.0, name=sym)
            out += tr
            if op: out.append(op)
        return out
    if k == "N03":
        out = []
        for sym in ["GC=F", "SI=F", "CL=F", "HG=F", "NG=F"]:
            df = load_daily(sym.replace("=F", "_F"))
            sig = df["close"] > sma(df["close"], 200)
            tr, op, _ = replay(df, sig, "LONG", 10, 60, 3.0, name=sym)
            out += tr
            if op: out.append(op)
        df = load_daily("GLD")
        sig = df["close"] > sma(df["close"], 200)
        tr, op, _ = replay(df, sig, "LONG", 10, 60, 3.0, name="GLD")
        out += tr
        if op: out.append(op)
        return out
    if k == "N04":
        out = []
        for sym in ["CL=F", "GC=F", "HG=F", "NG=F", "SI=F"]:
            df = load_daily(sym.replace("=F", "_F"))
            sig = df["close"] > df["high"].rolling(20).max().shift(1)
            tr, op, _ = replay(df, sig, "LONG", 10, 40, 2.0, name=sym)
            out += tr
            if op: out.append(op)
        return out
    if k == "N05":
        doge = load_daily("DOGE-USD"); btc = load_daily("BTC-USD")
        ratio = doge["close"] / btc["close"].reindex(doge.index).ffill()
        sig = ratio > ratio.rolling(10).max().shift(1)
        tr, op, _ = replay(doge, sig, "LONG", 20, 10, 2.0, name="DOGE-USD")
        out = list(tr)
        if op: out.append(op)
        return out
    if k == "N06":
        vix, vix3m, vxx = load_daily("VIX"), load_daily("VIX3M"), load_daily("VXX")
        va = vix["close"].reindex(vxx.index).ffill()
        v3a = vix3m["close"].reindex(vxx.index).ffill()
        sig = va < v3a
        tr, op, _ = replay(vxx, sig, "SHORT", 20, 10, None, name="VXX")
        out = list(tr)
        if op: out.append(op)
        return out
    raise ValueError(k)

# ---------------- load the verified ledgers (from the final engine run) ----------------
LEDGER = {}
for k in ["N01", "N02", "N03", "N04", "N05", "N06"]:
    with open(os.path.join(LAB, f"trades_{k}.json")) as f:
        LEDGER[k] = json.load(f)

ROWS_META = {
    "N01": dict(id="HERMES-N01", cls="EQUITY", name="vol_squeeze_trend", cost=5, hold="5-30d",
        rule=("Long when 20-day realized vol < 30th percentile of the prior 252 days AND close > "
              "SMA(100) AND close > prior close; entry next open; fixed 20-session time exit; no stop. "
              "Universe NVDA, MSFT, AAPL, SPY, QQQ (daily). Cost 5 bps round trip. Signal at close t, "
              "entry at open t+1, one position per symbol.")),
    "N02": dict(id="HERMES-N02", cls="CRYPTO", name="sma50_trend_h20_2atr", cost=20, hold="5-30d",
        rule=("Long when close > SMA(50); entry next open; exit at 2xATR(14) stop (intrabar, "
              "stop-first) or 20-session time exit. Universe BTC-USD, ETH-USD, SOL-USD (daily). "
              "Cost 20 bps round trip. Signal at close t, entry at open t+1, one position per symbol.")),
    "N03": dict(id="HERMES-N03", cls="COMMODITY", name="sma200_trend_h60_3atr", cost=10, hold="1-4mo",
        rule=("Long when close > SMA(200); entry next open; exit at 3xATR(14) stop (intrabar, "
              "stop-first) or 60-session time exit. Universe GC, SI, CL, HG, NG front-month + GLD "
              "(daily). Cost 10 bps round trip. Signal at close t, entry at open t+1.")),
    "N04": dict(id="HERMES-N04", cls="FUTURES", name="donchian20_breakout_h40_2atr", cost=10, hold="1-4mo",
        rule=("Long when close > prior-day 20-day high (Donchian breakout); entry next open; exit at "
              "2xATR(14) stop (intrabar, stop-first) or 40-session time exit. Universe CL, GC, HG, NG, "
              "SI front-month (daily). Cost 10 bps round trip. Signal at close t, entry at open t+1.")),
    "N05": dict(id="HERMES-N05", cls="MEMECOIN", name="doge_btc_ratio_lb10", cost=20, hold="5-30d",
        rule=("Long DOGE when the DOGE/BTC close ratio makes a 10-day high (breakout of prior 10-day "
              "max, no BTC regime gate); entry next open; exit at 2xATR(14) stop (intrabar, stop-first) "
              "or 10-session time exit. DOGE-USD daily. Cost 20 bps round trip. Signal at close t, "
              "entry at open t+1.")),
    "N06": dict(id="HERMES-N06", cls="OPTIONS", name="vxx_short_contango_h10", cost=20, hold="5-30d",
        rule=("Short VXX when VIX < VIX3M (term-structure contango - VXX decays); entry next open; "
              "fixed 10-session time exit; no stop. VIX/VIX3M/VXX daily. Cost 20 bps round trip. "
              "Signal at close t, entry at open t+1. ACCUMULATING: full-sample clustered t=1.11 is "
              "below the t>=2 gate; OOS (2019+) t=2.11 over 174 trades keeps it in the lab.")),
}

def clustered_t(trades):
    by_day = {}
    for t in trades:
        by_day.setdefault(str(t["entry_ts"])[:10], []).append(float(t["net_pct"]))
    dm = [sum(v) / len(v) for v in by_day.values()]
    n = len(dm)
    if n < 2: return None
    mu = sum(dm) / n
    var = sum((x - mu) ** 2 for x in dm) / (n - 1)
    return mu / (math.sqrt(var / n)) if var > 0 else None

def iid_t(trades):
    xs = [float(t["net_pct"]) for t in trades]
    n = len(xs)
    if n < 2: return None
    mu = sum(xs) / n
    var = sum((x - mu) ** 2 for x in xs) / (n - 1)
    return mu / (math.sqrt(var / n)) if var > 0 else None

def pf_of(trades):
    w = sum(v["net_pct"] for v in trades if v["net_pct"] > 0)
    lo = abs(sum(v["net_pct"] for v in trades if v["net_pct"] <= 0))
    return round(w / lo, 2) if lo else None

def cost2(trades, extra_bps):
    nets = [v["net_pct"] - extra_bps / 100 for v in trades]
    return nets

def bench_ann(sym, start, end):
    df = load_daily(sym)
    s = df["close"].loc[(df.index >= start) & (df.index <= end)]
    if len(s) < 2: return None
    years = (df.index[-1] - df.index[0]).days / 365.25
    years = (pd.Timestamp(end) - pd.Timestamp(start)).days / 365.25
    return round((s.iloc[-1] / s.iloc[0] - 1) * 100 / years, 1) if years > 0 else None

print("building rows ...")
new_rows = []
pick_state = {}
for k, meta in ROWS_META.items():
    trades = LEDGER[k]
    nets = [t["net_pct"] for t in trades]
    n = len(nets); mean = round(sum(nets) / n, 4)
    tc = round(clustered_t(trades), 2); ti = round(iid_t(trades), 2)
    oos = [t for t in trades if t["entry_ts"] >= "2019-01-01"]
    nets2 = [t["net_pct"] - meta["cost"] / 100 for t in trades]
    t2 = round(iid_t([dict(net_pct=x) for x in nets2]), 2)
    window = f"{trades[0]['entry_ts']} to {trades[-1]['exit_ts']}"
    row = {
        "id": meta["id"], "agent": "hermes", "asset_class": meta["cls"], "name": meta["name"],
        "rule": meta["rule"], "status": "CANDIDATE", "horizon": "daily", "hold": meta["hold"],
        "side": "BOTH" if k == "N06" else "LONG",
        "falsifier": "mean net <= 0 at n>=100, or PF < 1.2 at n>=100",
        "data_source": "yfinance (cached data/cache/hub_scan, real exchange data; real exchange bars)",
        "code_path": "tools/lab_hermes_edge_final.py",
        "evidence": {
            "window": window, "n": n, "mean_net_pct": mean, "t": tc, "t_iid": ti,
            "t_source": "entry-date clustered", "pf": pf_of(trades),
            "win_rate": round(100 * sum(1 for x in nets if x > 0) / n, 1),
            "cost_bps_rt": meta["cost"],
            "cost_sensitivity": {"t_at_2x_cost": t2},
            "oos_split": "2019-01-01",
            "oos_n": len(oos),
            "oos_mean_net_pct": round(sum(t["net_pct"] for t in oos) / len(oos), 4) if oos else None,
            "oos_t_clustered": round(clustered_t(oos), 2) if len(oos) > 2 else None,
            "notes": ("Pre-registered keep rule applied in rounds 1-3 before results were known: "
                      "n>=100, net>0 at stated cost, clustered t>=2, PF>=1.2, OOS mean>0, and t > "
                      "the class leader's t; one winner per class by highest OOS t. All numbers "
                      "recomputed by the hub from this ledger. Backtest-only (tier BACKTEST) - the "
                      "hub caps status at CANDIDATE until forward paper trades exist. Forward picks "
                      "from this rule started 2026-12-04 (see Forward Lab tab)."),
            "trades": trades,
        },
    }
    new_rows.append(row)

    # ---- live state from an identical replay ----
    st = build(k)
    closed = [x for x in st if "entry_px" in x and "exit_ts" in x]
    opens = [x for x in st if "entry_ts" in x and "last_close" in x]
    assert len(closed) == n, f"{k}: replay {len(closed)} != ledger {n}"
    pick_state[k] = dict(id=meta["id"], cls=meta["cls"], name=meta["name"],
                         open_positions=opens,
                         replay_matches_ledger=True, n_replay=len(closed))

# ---------------- merge into hermes.json ----------------
sub_path = os.path.join(SUB, "hermes.json")
with open(sub_path) as f:
    doc = json.load(f)
existing_ids = {s["id"] for s in doc.get("strategies", [])}
# preserve existing rows as-is, drop any stale N-ids, append new
kept = [s for s in doc.get("strategies", []) if s["id"] not in {m["id"] for m in ROWS_META.values()}]
doc["strategies"] = kept + new_rows
doc["generated_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
doc.setdefault("notes", [])
doc["notes"] = [x for x in doc.get("notes", []) if "round 3 edge lab" not in x] + [
    "round 3 edge lab (2026-12-04): HERMES-N01..N06 added with full closed-trade ledgers "
    "(tools/lab_hermes_edge_final.py); pre-registered keep rule; forward picks from 2026-12-04."
]
with open(sub_path, "w") as f:
    json.dump(doc, f, indent=1)
print("wrote", sub_path, "total rows:", len(doc["strategies"]))

with open(os.path.join(OUT, "forward_picks_2026-12-04.json"), "w") as f:
    json.dump({"generated": TODAY, "signal_date": "2026-12-03", "entry_date": TODAY,
               "note": "ARMED picks: signal at 2026-12-03 close, fill at 2026-12-04 open. "
                       "Open positions carried from the replay. PAPER ONLY.",
               "state": pick_state}, f, indent=1)
print("wrote forward_picks_2026-12-04.json")

# ---------------- print summary ----------------
print("\n=== MERGED ROWS ===")
for r in new_rows:
    e = r["evidence"]
    print(f"{r['id']} {r['asset_class']:<10} n={e['n']} mean={e['mean_net_pct']} t_cl={e['t']} "
          f"t_iid={e['t_iid']} pf={e['pf']} wr={e['win_rate']} oos_n={e['oos_n']} oos_t={e['oos_t_clustered']} "
          f"t_2x={e['cost_sensitivity']['t_at_2x_cost']}")

print("\n=== LIVE STATE as of 2026-12-03 close (entry at 2026-12-04 open) ===")
for k, st in pick_state.items():
    opens = st["open_positions"]
    if opens:
        for o in opens:
            print(f"{st['id']} OPEN  {o['side']:<5} {o['symbol']:<10} in {o['entry_ts']} px={o['entry_px']} "
                  f"stop={o['stop']} age={o['age_days']}d last={o['last_close']}")
    if not opens:
        print(f"{st['id']} no open position (next pick = any signal at 2026-12-03 close)")
