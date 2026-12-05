"""Lab script for HERMES-N07: Turn-of-Month long SPY (event family).

Spec (panel D, 4th-family event/carry/term-structure panel, 10 pre-declared
specs, the only one to pass every gate rung):
  signal  = last trading day of each calendar month (close t)
  entry   = open of t+1, LONG SPY
  exit    = fixed 3-session time exit; 2% stop below entry; stop-first tie-break
  cost    = 5 bps round trip
  data    = data/cache/hub_scan/SPY_1d.csv (1993-01-29+; pre-1993 excluded)

No lookahead: signal on close t, entry open t+1. Stop checked from t+1.
Writes research/hermes_edge_lab/trades_N07.json (closed trades only).
"""
import json, math, os
import pandas as pd

REPO = "/home/eaguiar2015/findtorontoevents_antigravity.ca"
HUB = os.path.join(REPO, "data", "cache", "hub_scan")
OUT = os.path.join(REPO, "research", "hermes_edge_lab")

def main():
    df = pd.read_csv(os.path.join(HUB, "SPY_1d.csv"), parse_dates=["Date"]).set_index("Date").sort_index()
    df = df[["open", "high", "low", "close", "volume"]].astype(float)
    o, h, l, c = df["open"], df["high"], df["low"], df["close"]

    last = df.groupby(df.index.to_period("M")).apply(lambda x: x.index[-1])
    sig_set = set(last)

    COST, HOLD, STOP_PCT = 5, 3, 0.02
    trades, pos = [], None
    for i in range(1, len(df)):
        t = df.index[i - 1]
        if pos is None and t in sig_set:
            e = float(o.iloc[i])
            pos = dict(ei=i, ets=df.index[i], epx=e, stop=e * (1 - STOP_PCT))
            continue
        if pos is None:
            continue
        exit_i = reason = px = None
        if l.iloc[i] <= pos["stop"]:
            exit_i, reason, px = i, "STOP", pos["stop"]
        if exit_i is None and i >= pos["ei"] + HOLD:
            exit_i, reason, px = i, "TIME", float(c.iloc[i])
        if exit_i is not None:
            gross = (px / pos["epx"] - 1) * 100
            tr = dict(symbol="SPY", side="LONG", entry_ts=str(pos["ets"].date()),
                      entry_px=round(pos["epx"], 6), exit_ts=str(df.index[exit_i].date()),
                      exit_px=round(px, 6), exit_reason=reason, cost_bps_rt=COST,
                      tier="BACKTEST", gross_pct=round(gross, 4), net_pct=round(gross - COST / 100, 4))
            if reason == "STOP":
                tr["tp_px"] = None; tr["sl_px"] = round(pos["stop"], 6); tr["tie_break"] = "stop_first"
            trades.append(tr)
            pos = None

    # stats (hub-identical entry-date clustered t)
    by_day = {}
    for t in trades:
        by_day.setdefault(str(t["entry_ts"])[:10], []).append(float(t["net_pct"]))
    dm = [sum(v) / len(v) for v in by_day.values()]
    n = len(dm)
    mu = sum(dm) / n
    var = sum((x - mu) ** 2 for x in dm) / (n - 1)
    t_cl = mu / math.sqrt(var / n)

    nets = [t["net_pct"] for t in trades]
    m = len(nets)
    mu2 = sum(nets) / m
    var2 = sum((x - mu2) ** 2 for x in nets) / (m - 1)
    t_iid = mu2 / math.sqrt(var2 / m)

    oos = [t for t in trades if t["entry_ts"] >= "2019-01-01"]
    by = {}
    for t in oos:
        by.setdefault(t["entry_ts"], []).append(float(t["net_pct"]))
    dm2 = [sum(v) / len(v) for v in by.values()]
    n2 = len(dm2)
    mu3 = sum(dm2) / n2
    var3 = sum((x - mu3) ** 2 for x in dm2) / (n2 - 1)
    t_cl_oos = mu3 / math.sqrt(var3 / n2)

    nets2 = [x - COST / 100 for x in nets]
    mu4 = sum(nets2) / m
    var4 = sum((x - mu4) ** 2 for x in nets2) / (m - 1)
    t_2x = mu4 / math.sqrt(var4 / m)

    w = sum(v for v in nets if v > 0)
    lo = abs(sum(v for v in nets if v <= 0))
    stats = dict(n=m, mean=round(mu2, 4), t_iid=round(t_iid, 2), t_cl=round(t_cl, 2),
                 pf=round(w / lo, 2), wr=round(100 * sum(1 for v in nets if v > 0) / m, 1),
                 oos_n=len(oos), oos_mean=round(sum(t["net_pct"] for t in oos) / len(oos), 4),
                 oos_t_cl=round(t_cl_oos, 2), t_2x=round(t_2x, 2),
                 window=f"{min(t['entry_ts'] for t in trades)} to {max(t['exit_ts'] for t in trades)}",
                 last_close=str(df.index[-1].date()))
    with open(os.path.join(OUT, "trades_N07.json"), "w") as f:
        json.dump(trades, f, indent=1)
    print(json.dumps(stats, indent=1))

if __name__ == "__main__":
    main()
