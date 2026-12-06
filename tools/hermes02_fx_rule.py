#!/usr/bin/env python3
"""Ledger recovery for the two FOREX rows that had only declared aggregates.

strategy-review cycle 27.  Both rows carried n/t/PF with ZERO per-trade ledger
rows anywhere (trade_log.csv / all_trades.csv / embedded trades all empty), so
the hub could not tell them apart from a row with real evidence.  This driver
re-runs each row's WRITTEN rule against the cached daily panel and writes the
per-trade ledger, so the row's numbers become recomputable instead of asserted.

Rules, as written in the submissions:

HERMES-02-RULE  z = (close - 200d SMA) / 200d population std; long when z < -1,
                short when z > 1; exit when |z| < 1; entry next open; 3 bps rt;
                pairs EURUSD, GBPUSD, USDJPY, AUDUSD, USDCAD, NZDUSD, USDCHF.
                The row's "hold: 1-99d" is the observed holding range, NOT a
                time stop: imposing a 99-bar cap changes n from 1631 to 1669.
                The declared n (1631) reproduces exactly with no cap, so no cap
                is what the row measured.

FX-02-FULLHIST  tools/registry_measure.py::r_fx02 unchanged (|z| > 2 fade,
                exit |z| < 0.3 or 10 bars, 4 pairs, 4 bps rt).

Neither rule is tuned here: constants come from the rows themselves.

Usage:
    python3 tools/hermes02_fx_rule.py [--out reports/hermes02_fx02_ledgers.json]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import pandas as pd  # noqa: E402

import registry_measure as rm  # noqa: E402

HERMES02_PAIRS = ["EURUSD=X", "GBPUSD=X", "USDJPY=X", "AUDUSD=X",
                  "USDCAD=X", "NZDUSD=X", "USDCHF=X"]
HERMES02_COST_BPS = 3


def clustered(trades):
    """Entry-date clustered mean / t, matching the hub's t_source contract."""
    g = defaultdict(list)
    for t in trades:
        g[t["entry_ts"]].append(t["net_pct"])
    means = [sum(v) / len(v) for v in g.values()]
    n = len(means)
    if n < 2:
        return (round(means[0], 4) if means else None), None, n
    m = sum(means) / n
    var = sum((x - m) ** 2 for x in means) / (n - 1)
    t = m / math.sqrt(var / n) if var > 0 else None
    return round(m, 4), (round(t, 2) if t is not None else None), n


def summary(trades):
    st = rm.stats(trades)
    cmean, ct, ncl = clustered(trades)
    return {"n": st["n"], "mean_net_pct": st["mean_net_pct"],
            "t_iid": st["t"], "t_clustered": ct, "cluster_mean": cmean,
            "n_clusters": ncl, "pf": st["pf"], "winrate_pct": st["wr"],
            "window": (trades[0]["entry_ts"] + ".." + trades[-1]["exit_ts"]) if trades else "no trades"}


def hermes02_trades():
    out = []
    used = {}
    for s in HERMES02_PAIRS:
        df = rm.frame(s)
        if df is None or len(df) < 250:
            continue
        used[s] = {"rows": int(len(df)),
                   "first": str(df.index[0].date()), "last": str(df.index[-1].date())}
        c = df["close"]
        z = (c - c.rolling(200).mean()) / c.rolling(200).std(ddof=0)
        exit_ = z.abs() < 1.0
        out += rm.scan(df, s, z < -1.0, z > 1.0, HERMES02_COST_BPS,
                       max_bars=len(df), exit_long=exit_, exit_short=exit_,
                       warmup=200)
    out.sort(key=lambda r: r["entry_ts"])
    return out, used


def fx02_trades():
    out = sorted(rm.r_fx02(), key=lambda r: r["entry_ts"])
    used = {}
    for s in ("EURUSD=X", "GBPUSD=X", "USDJPY=X", "AUDUSD=X"):
        df = rm.frame(s)
        if df is not None:
            used[s] = {"rows": int(len(df)),
                       "first": str(df.index[0].date()), "last": str(df.index[-1].date())}
    return out, used


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(REPO, "reports", "hermes02_fx02_ledgers.json"))
    args = ap.parse_args()

    h_trades, h_panels = hermes02_trades()
    f_trades, f_panels = fx02_trades()

    doc = {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "protocol": "strategy-record/v1",
        "tier": "BACKTEST",
        "engine": "tools/hermes02_fx_rule.py (HERMES-02-RULE) + tools/registry_measure.py::r_fx02 (FX-02-FULLHIST)",
        "note": ("Bar replay on the cached hub_scan daily panel. Trades are the rows' written rules, "
                 "not tuned: HERMES-02 uses population std (ddof=0), |z|>1 entry, |z|<1 exit, no time cap, "
                 "3 bps; FX-02 is r_fx02 unchanged at 4 bps."),
        "rows": {
            "HERMES-02-RULE": {
                "rule": ("long z<-1 / short z>1, z=(close-200d SMA)/200d population std, "
                         "exit |z|<1, entry next open, 3 bps rt, no time cap"),
                "cost_bps_rt": HERMES02_COST_BPS,
                "panels": h_panels,
                "stats": summary(h_trades),
                "trades": h_trades,
            },
            "FX-02-FULLHIST": {
                "rule": ("registry r_fx02: |z|>2 vs 200d mean -> fade (long only here), "
                         "exit |z|<0.3 or 10 bars, 4 pairs, 4 bps rt"),
                "cost_bps_rt": rm.COST.get("FOREX"),
                "panels": f_panels,
                "stats": summary(f_trades),
                "trades": f_trades,
            },
        },
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1)
    for rid, blk in doc["rows"].items():
        s = blk["stats"]
        print(rid, "n=%s mean=%s t_iid=%s t_cl=%s pf=%s wr=%s clusters=%s window=%s" % (
            s["n"], s["mean_net_pct"], s["t_iid"], s["t_clustered"], s["pf"],
            s["winrate_pct"], s["n_clusters"], s["window"]))
    print("wrote", args.out, os.path.getsize(args.out))


if __name__ == "__main__":
    main()
