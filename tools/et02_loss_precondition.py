#!/usr/bin/env python3
"""Do ET-02's loss years share one detectable precondition?

DESCRIPTIVE ONLY. This looks at four loss years; with n=4 events and a dozen
candidate signals, "they share a feature" is nearly guaranteed by chance. So the
test that matters is the second column: how many GOOD years would the same
precondition have flagged? A feature that fires on all four losses and on four
winners is not a precondition, it is a coin.

Every feature is measured on the last trading day BEFORE the year starts, so it
is knowable at the time and no lookahead is involved.

    python3 tools/et02_loss_precondition.py [--json PATH]
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.h284_variation_lab import SECTORS, et02, frame  # noqa: E402
from tools.h290_et02_crashgate_calmar import equity_curve  # noqa: E402
from tools.registry_measure import ind  # noqa: E402

FRED = os.path.join(ROOT, "data", "cache", "fred")


def fred(series):
    p = os.path.join(FRED, "%s.csv" % series)
    if not os.path.exists(p):
        return None
    d = pd.read_csv(p, na_values=".")
    d.columns = ["date", "value"]
    d["date"] = pd.to_datetime(d["date"], errors="coerce")
    return d.dropna().set_index("date")["value"].astype(float).sort_index()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json")
    a = ap.parse_args()

    cal = frame("SPY").index
    trades = et02(gated=False)
    nav, _, _ = equity_curve(trades, cal)

    # calendar-year returns of the ET-02 book
    yr_nav = nav.groupby(nav.index.year).last()
    prev = yr_nav.shift(1)
    yr_ret = ((yr_nav / prev) - 1.0) * 100.0
    yr_ret.iloc[0] = (yr_nav.iloc[0] / nav.iloc[0] - 1.0) * 100.0
    yr_ret = yr_ret[yr_ret.index >= nav.index[0].year]

    spy = frame("SPY")
    vix = frame("VIX")
    hyg, lqd, tlt, gld = frame("HYG"), frame("LQD"), frame("TLT"), frame("GLD")
    curve = fred("T10Y2Y")
    if curve is not None:
        curve = curve.reindex(cal, method="ffill")

    feats = {}
    for y in yr_ret.index:
        end = cal[cal < pd.Timestamp("%d-01-01" % y)]
        if not len(end):
            continue
        d0 = end[-1]
        def px(df, days):
            s = df["close"].loc[:d0]
            if len(s) <= days:
                return np.nan
            return float(s.iloc[-1] / s.iloc[-1 - days] - 1.0) * 100.0
        s = spy["close"].loc[:d0]
        sma = ind(spy)["sma200"].loc[:d0]
        v = vix["close"].loc[:d0]
        mom = {}
        for sym in SECTORS:
            f = frame(sym)["close"].loc[:d0]
            if len(f) > 252:
                mom[sym] = float(f.iloc[-22] / f.iloc[-253] - 1.0)
        feats[y] = {
            "spy_above_200d": bool(s.iloc[-1] > sma.iloc[-1]) if len(sma.dropna()) else None,
            "vix": round(float(v.iloc[-1]), 1) if len(v) else None,
            "vix_pctile_252": round(float((v.iloc[-252:] <= v.iloc[-1]).mean()), 2) if len(v) >= 252 else None,
            "curve_10y2y": round(float(curve.loc[d0]), 2) if curve is not None and np.isfinite(curve.loc[d0]) else None,
            "curve_6m_chg": round(float(curve.loc[d0] - curve.loc[:d0].iloc[-126]), 2) if curve is not None and len(curve.loc[:d0]) > 126 else None,
            "hyg_6m": round(px(hyg, 126), 1) if hyg is not None else None,
            "lqd_6m": round(px(lqd, 126), 1) if lqd is not None else None,
            "tlt_6m": round(px(tlt, 126), 1) if tlt is not None else None,
            "gld_6m": round(px(gld, 126), 1) if gld is not None else None,
            "spy_6m": round(px(spy, 126), 1),
            "breadth_200d": sum(1 for sym in SECTORS
                                if len(frame(sym)["close"].loc[:d0]) > 200
                                and frame(sym)["close"].loc[:d0].iloc[-1]
                                > frame(sym)["close"].loc[:d0].iloc[-200:].mean()),
            "disp_12_1": round(float(np.std(list(mom.values()))) * 100, 1) if len(mom) == len(SECTORS) else None,
            "spy_vol60": round(float(spy["close"].loc[:d0].pct_change().iloc[-60:].std() * np.sqrt(252) * 100), 1),
        }

    rows = []
    for y in sorted(feats):
        rows.append((y, round(float(yr_ret.get(y, np.nan)), 1), feats[y]))

    loss_years = [y for y, r, _ in rows if r < 0]
    print("ET-02 calendar-year returns and the state at each year's start\n")
    keys = ["spy_above_200d", "vix", "vix_pctile_252", "curve_10y2y", "curve_6m_chg",
            "hyg_6m", "lqd_6m", "tlt_6m", "gld_6m", "spy_6m", "breadth_200d",
            "disp_12_1", "spy_vol60"]
    print("%-6s %8s " % ("year", "ret%") + " ".join("%10s" % k[:10] for k in keys))
    for y, r, f in rows:
        print("%-6d %8.1f " % (y, r) + " ".join("%10s" % f.get(k) for k in keys))
    print("\nloss years in scope:", loss_years)

    # Which single condition separates losses from the rest, and at what cost?
    print("\nSingle-condition screen (fires at year start -> would sit the year out)\n")
    cands = {
        "SPY below 200d": lambda f: f["spy_above_200d"] is False,
        "VIX pctile > 0.80": lambda f: (f["vix_pctile_252"] or 0) > 0.80,
        "VIX > 25": lambda f: (f["vix"] or 0) > 25,
        "curve inverted (<0)": lambda f: f["curve_10y2y"] is not None and f["curve_10y2y"] < 0,
        "curve 6m change < -0.5": lambda f: f["curve_6m_chg"] is not None and f["curve_6m_chg"] < -0.5,
        "credit: HYG 6m < 0": lambda f: (f["hyg_6m"] or 0) < 0,
        "credit: HYG 6m < LQD 6m": lambda f: f["hyg_6m"] is not None and f["lqd_6m"] is not None and f["hyg_6m"] < f["lqd_6m"],
        "TLT 6m > +10 (flight to safety)": lambda f: (f["tlt_6m"] or 0) > 10,
        "GLD 6m > +10": lambda f: (f["gld_6m"] or 0) > 10,
        "breadth <= 2 of 5 above 200d": lambda f: f["breadth_200d"] <= 2,
        "dispersion < 5": lambda f: f["disp_12_1"] is not None and f["disp_12_1"] < 5,
        "SPY vol60 > 20": lambda f: (f["spy_vol60"] or 0) > 20,
    }
    out = []
    for name, fn in cands.items():
        fired = [y for y, r, f in rows if fn(f)]
        caps = [y for y in loss_years if y in fired]
        fps = [y for y in fired if y not in loss_years]
        out.append({"cond": name, "fires": len(fired), "captures": len(caps),
                    "of": len(loss_years), "false_positives": len(fps),
                    "fp_years": fps})
        print("%-34s fires %2d | captures %d/%d losses | false-positives %2d %s"
              % (name, len(fired), len(caps), len(loss_years), len(fps),
                 ("(" + ",".join(map(str, fps)) + ")") if fps else ""))

    if a.json:
        with open(a.json, "w") as fh:
            json.dump({"years": [{"year": y, "ret_pct": r, **f} for y, r, f in rows],
                       "loss_years": loss_years, "screens": out}, fh, indent=1)
        print("\nwrote", a.json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
