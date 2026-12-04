#!/usr/bin/env python3
"""Overlay analysis: does a Binance funding-rate filter improve R6 top-3?

Conventions (mirror engine): weekly Friday-close signal, top-3 positive-score
names among BTC/ETH/SOL/BNB, entry Mon open / exit next Fri open, 40bps RT.
Funding overlays tested:
  1) baseline (no funding)
  2) skip names whose mean funding over prior 7d is in the top decile (fade
     crowded longs): weekly funding >= 90th percentile of that symbol's history
  3) require mean weekly funding < positive cap (0.10%/8h -> 0.05% wk? cap=0.0005)
  4) rank score minus funding penalty: score' = score - 3 * weekly_funding
All metrics net of 40bps RT, IS<2019-01-01 OOS>=2019-01-01.
"""
import os
import sys
import json
import csv
import math
import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))

import pandas as pd
from engine import get_series, Trade
from candidates import COST

CLS = "CRYPTO"
UNIV = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT"]
LOOK = 90
N_TOP = 3
COST_BPS = COST[CLS]
OOS_START = pd.Timestamp("2019-01-01")

FUND_DIR = os.path.join(ROOT, "data", "cache", "ooshunt", "CRYPTO")


def load_funding():
    fund = {}
    for s in UNIV:
        p = os.path.join(FUND_DIR, f"funding_{s}.csv")
        if not os.path.exists(p):
            fund[s] = pd.Series(dtype=float)
            continue
        df = pd.read_csv(p, parse_dates=["Date"])
        fund[s] = df.set_index("Date")["fundingRate"].sort_index()
    return fund


def weekly_funding(fund, end_dt, days=7):
    """mean 8h funding rate over the [days] days before end_dt -> per-week score."""
    out = {}
    for s, ser in fund.items():
        if ser.empty:
            out[s] = float("nan")
            continue
        sub = ser[ser.index < end_dt]
        if len(sub) == 0:
            out[s] = float("nan")
            continue
        sub = sub.iloc[- (days * 3):]
        out[s] = float(sub.mean()) if len(sub) else float("nan")
    return out


def percentile_hist(fund, s, end_dt, win=365):
    ser = fund.get(s)
    if ser is None or ser.empty:
        return None
    sub = ser[ser.index < end_dt].iloc[-(win * 3):]
    return float(sub.quantile(0.90)) if len(sub) else None


def run_strategy(funding_filter):
    data = {s: get_series(CLS, s) for s in UNIV}
    data = {s: df for s, df in data.items() if df is not None}
    fund = load_funding()
    base = data["BTCUSDT"]
    trades = []
    fridays = [d for d in base.index if d.dayofweek == 4]
    for f in fridays[:-1]:
        after = base.index[base.index > f]
        if len(after) < 6:
            continue
        mon_in = after[0]; mon_out = after[5]
        scores = {}
        for s, df in data.items():
            sub = df.loc[:f]
            if len(sub) < LOOK + 30:
                continue
            c = sub["Close"]
            mom = c.iloc[-1] / c.iloc[-1 - LOOK] - 1.0
            vol = c.iloc[-31:-1].std()
            if mom > 0 and vol > 0:
                scores[s] = mom / vol
        if not scores:
            continue
        wf = weekly_funding(fund, f)
        # apply funding filter to candidate set
        if funding_filter == "none":
            cands = dict(scores)
        elif funding_filter == "skip_p90":
            cands = {}
            for s, sc in scores.items():
                p90 = percentile_hist(fund, s, f)
                if p90 is None or wf.get(s) is None or wf[s] < p90:
                    cands[s] = sc
        elif funding_filter == "cap":
            cands = {s: sc for s, sc in scores.items() if wf.get(s) is None or wf[s] <= 0.0005}
        elif funding_filter == "penalty":
            cands = {}
            for s, sc in scores.items():
                pen = 3.0 * (wf.get(s) if wf.get(s) is not None else 0.0)
                cands[s] = sc - pen
        if not cands:
            continue
        top = [s for _, s in sorted(((v, k) for k, v in cands.items()), reverse=True)[:N_TOP]]
        for s in top:
            df = data[s]
            try:
                ep = df.loc[mon_in, "Open"]; xp = df.loc[mon_out, "Open"]
            except KeyError:
                continue
            trades.append(Trade(s, "LONG", mon_in, mon_out, ep, xp, COST_BPS, "R6_top3_funding"))
    return trades


def summarize(trades):
    if not trades:
        return None
    nets = pd.Series([t.net_pct for t in trades])
    gross = pd.Series([t.gross_pct for t in trades])
    n = len(nets)
    mean = float(nets.mean())
    std = float(nets.std(ddof=1)) if n > 1 else 0.0
    tstat = mean / (std / math.sqrt(n)) if std > 0 else 0.0
    wins = float(gross[gross > 0].sum()); losses = float(-gross[gross < 0].sum())
    pf = wins / losses if losses > 0 else float("inf")
    wr = float((gross > 0).mean() * 100)
    # tail: drop top 5% trades by net
    k = max(1, int(round(0.05 * n)))
    tail = sorted(nets.tolist())[:-k] if k < n else nets.tolist()
    tail_mean = float(pd.Series(tail).mean())
    is_t = [t for t in trades if t.entry_dt < OOS_START]
    oos_t = [t for t in trades if t.entry_dt >= OOS_START]
    def sub(ts):
        if not ts:
            return None
        nn = pd.Series([t.net_pct for t in ts])
        gg = pd.Series([t.gross_pct for t in ts])
        m = float(nn.mean()); s = float(nn.std(ddof=1)) if len(nn) > 1 else 0.0
        tt = m / (s / math.sqrt(len(nn))) if s > 0 else 0.0
        w = float(gg[gg > 0].sum()); l = float(-gg[gg < 0].sum())
        return dict(n=len(nn), mean=m, t=tt, pf=(w/l if l > 0 else float("inf")), wr=float((gg > 0).mean() * 100))
    return dict(n=n, mean_net=mean, t=tstat, pf=pf, wr=wr, tail=tail_mean,
                oos=sub(oos_t), is_=sub(is_t))


def main():
    out = {"source": "Binance funding rates + cached OHLCV (engine conventions)",
           "funding_fetch": {}, "overlays_tested": [], "recommendation": "",
           "overfit_warning": "", "note": ""}
    # report fetch stats
    fund = load_funding()
    for s in UNIV:
        ser = fund[s]
        if ser.empty:
            out["funding_fetch"][s] = {"rows": 0}
        else:
            out["funding_fetch"][s] = {"rows": len(ser),
                                       "date_start": str(ser.index[0].date()),
                                       "date_end": str(ser.index[-1].date())}
    filters = ["none", "skip_p90", "cap", "penalty"]
    names = {"none": "baseline (no funding filter)",
             "skip_p90": "skip names with weekly funding >= 90th pct (fade crowded longs)",
             "cap": "require weekly funding <= 0.05% (0.0005)",
             "penalty": "rank score' = score - 3*weekly_funding"}
    for f in filters:
        trades = run_strategy(f)
        m = summarize(trades)
        if m is None:
            out["overlays_tested"].append({"name": names[f], "rule": f,
                                           "metrics": None, "all_gates_pass": False,
                                           "vs_baseline": "no trades"})
            continue
        tail_ok = m["tail"] > 0
        net_ok = m["mean_net"] >= 1.5 * COST_BPS / 100.0
        oos = m["oos"] or {}
        oos_ok = (oos.get("n", 0) or 0) >= 30 and (oos.get("t", 0) or 0) >= 2
        is_ = m["is_"] or {}
        is_ok = (is_.get("n", 0) or 0) >= 30
        wr_ok = m["wr"] >= 35 or abs(float(pd.Series([t.net_pct for t in trades]).skew()) < 2)
        allpass = tail_ok and net_ok and oos_ok and is_ok and wr_ok
        out["overlays_tested"].append({
            "name": names[f], "rule": f,
            "metrics": {"n": m["n"], "mean_net": round(m["mean_net"], 4),
                        "t": round(m["t"], 4), "pf": round(m["pf"], 4),
                        "wr": round(m["wr"], 2), "tail": round(m["tail"], 4),
                        "oos": {k: (round(v, 4) if isinstance(v, float) else v)
                                for k, v in oos.items() if k in ("n", "mean", "t", "pf", "wr")},
                        "is": {k: (round(v, 4) if isinstance(v, float) else v)
                               for k, v in is_.items() if k in ("n", "mean", "t", "pf", "wr")}},
            "all_gates_pass": allpass,
            "vs_baseline": ""})
        print(f"{f}: n={m['n']} mean={m['mean_net']:.3f} t={m['t']:.2f} pf={m['pf']:.2f} "
              f"wr={m['wr']:.1f} tail={m['tail']:.3f} allpass={allpass}")
    # baseline comparison
    base = out["overlays_tested"][0]
    for ov in out["overlays_tested"][1:]:
        if base["metrics"] and ov["metrics"]:
            delta = ov["metrics"]["tail"] - base["metrics"]["tail"]
            ov["vs_baseline"] = f"tail {delta:+.4f} vs baseline"
    out["recommendation"] = ("Use skip_p90 if tail improves and gates stay green; "
                             "otherwise keep baseline (no funding filter).")
    out["overfit_warning"] = "4 overlay variants tested; no knob tuning beyond the three stated filters."
    json.dump(out, open(os.path.join(HERE, "results", "funding_overlay_results.json"), "w",
                        encoding="utf-8"), indent=2)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
