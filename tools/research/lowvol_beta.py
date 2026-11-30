#!/usr/bin/env python3
"""IT-26 — is the low-volatility / low-beta premium real *against the equal-weight universe*?

Protocol: research/prereg_it23_30_2026-11-30.md (sealed before this ran).

The mistake this test exists to correct: a long-only equity book compared to zero looks like
skill. These 49 names are a 2026 snapshot and compounded enormously; their *level* of return is
survivorship fantasy. What can still be measured honestly is the cross-sectional spread — does
the low-vol tercile beat the equal-weight universe made of the same names, month after month?

Design: 21-trading-day non-overlapping cohorts, signal from data up to the cohort start,
2 bp round-trip cost charged to the long leg only.

Writes research/LOWVOL_LOWBETA_2026-11-30.json
"""
from __future__ import annotations

import glob
import json
from pathlib import Path

import sys

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from risk_metrics import compare, fmt  # noqa: E402

START = "2010-01-01"
HOLD = 21
COST_BP = 2.0
CLASSES = {"STOCKS": "data/cache/stock_long", "ETF": "data/cache/etf_long"}


def load_panel(folder: str) -> pd.DataFrame:
    cols = {}
    for f in sorted(glob.glob(f"{folder}/*_1d.csv")):
        df = pd.read_csv(f, usecols=lambda c: c.lower() in ("date", "close"))
        df.columns = [c.lower() for c in df.columns]
        s = pd.to_numeric(df["close"], errors="coerce")
        s.index = pd.to_datetime(df["date"], utc=True, errors="coerce")
        s = s[~s.index.isna()].sort_index()
        cols[Path(f).stem[:-len("_1d")]] = s
    px = pd.DataFrame(cols).sort_index()
    return px.loc[px.index >= pd.Timestamp(START, tz="UTC")]


def tstat(x: np.ndarray) -> float:
    x = np.asarray(x, float)
    x = x[~np.isnan(x)]
    return float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))) if len(x) > 2 else float("nan")


def run_class(name: str, px: pd.DataFrame) -> dict:
    rets = np.log(px).diff()
    cover = px.notna().mean(axis=1)
    valid = cover >= 0.80
    rets = rets[valid]
    px = px[valid]
    ew = rets.mean(axis=1, skipna=True)                      # equal-weight universe return
    vol60 = rets.rolling(60).std() * np.sqrt(252)
    cov = rets.rolling(250).cov(ew)
    var = ew.rolling(250).var()
    beta = cov.div(var, axis=0)
    dates = rets.index
    starts = list(range(250, len(dates) - HOLD, HOLD))
    recs = []
    for i in starts:
        t0, t1 = dates[i], dates[i + HOLD]
        window = px.loc[t0:t1]
        if len(window) < 2:
            continue
        leg_ret = np.log(window.iloc[-1] / window.iloc[0])
        bench = float(leg_ret[leg_ret.notna()].mean())        # EW over the same names/window
        for kind, sig in (("vol", vol60.loc[t0]), ("beta", beta.loc[t0])):
            s = sig.dropna()
            s = s[leg_ret.index.intersection(s.index)]
            if len(s) < 9 or leg_ret[s.index].notna().sum() < 9:
                continue
            n = len(s)
            k = max(2, n // 3)
            order = s.sort_values()
            low, high = order.index[:k], order.index[-k:]
            for tag, names in (("low", low), ("high", high)):
                r = leg_ret[names].dropna()
                if len(r) < 2:
                    continue
                recs.append({"class": name, "kind": kind, "leg": tag,
                             "start": str(t0.date()), "end": str(t1.date()),
                             "n_names": int(len(r)), "gross_pct": float(r.mean() * 100),
                             "bench_pct": bench * 100,
                             "excess_bp": float((r.mean() - bench) * 1e4)})
    d = pd.DataFrame(recs)
    out = {"class": name, "n_names": int(px.shape[1]), "bars": int(len(px)),
           "window": [str(px.index.min().date()), str(px.index.max().date())], "cells": {}}
    if d.empty:
        out["error"] = "no cohorts"
        return out
    split = int(d[["start"]].drop_duplicates().shape[0] * 0.60)
    cohorts = sorted(d["start"].unique())
    is_set = set(cohorts[:split])
    d["period"] = np.where(d["start"].isin(is_set), "IS", "OOS")
    for kind in ("vol", "beta"):
        for leg in ("low", "high"):
            cell = {}
            for period in ("IS", "OOS"):
                x = d[(d.kind == kind) & (d.leg == leg) & (d.period == period)]
                if x.empty:
                    continue
                ex = x["excess_bp"].to_numpy()
                cell[period] = {
                    "n_cohorts": int(len(ex)),
                    "mean_excess_bp_per_hold": float(ex.mean()),
                    "mean_excess_bp_per_day": float(ex.mean() / HOLD),
                    "net_excess_bp_per_day": float((ex.mean() - COST_BP) / HOLD),
                    "t": tstat(ex),
                    "hit_rate": float((ex > 0).mean()),
                    "gross_pct_mean": float(x["gross_pct"].mean()),
                    "bench_pct_mean": float(x["bench_pct"].mean()),
                }
            out["cells"][f"{kind}|{leg}"] = cell
    out["cost_bp"] = COST_BP
    out["note"] = ("survivorship-biased universe (2026 name list); the absolute level is not "
                   "evidence, only the within-universe spread")
    # risk-adjusted comparison: does the tercile leg improve Sharpe / max drawdown over EW?
    out["risk"] = {}
    for kind in ("vol", "beta"):
        for leg in ("low", "high"):
            x = d[(d.kind == kind) & (d.leg == leg)].sort_values("start")
            if len(x) < 6:
                continue
            leg_r = x["gross_pct"].to_numpy() / 100.0 - COST_BP / 1e4
            bench_r = x["bench_pct"].to_numpy() / 100.0
            out["risk"][f"{kind}|{leg}"] = compare(pd.Series(leg_r), pd.Series(bench_r), ppy=12)
    return out


def main() -> int:
    out = {"prereg": "research/prereg_it23_30_2026-11-30.md", "cost_bp": COST_BP,
           "hold_days": HOLD, "classes": {}}
    for name, folder in CLASSES.items():
        px = load_panel(folder)
        out["classes"][name] = run_class(name, px)
        r = out["classes"][name]
        print(f"\n{name}: {r.get('n_names')} names {r.get('window')}")
        for k, v in r.get("cells", {}).items():
            for period, s in v.items():
                print(f"  {k:10s} {period:3s} n={s['n_cohorts']:3d} "
                      f"excess={s['mean_excess_bp_per_day']:+6.2f} bp/d "
                      f"net={s['net_excess_bp_per_day']:+6.2f} t={s['t']:+5.2f} "
                      f"hit={s['hit_rate']:.2f}")
    for cls, r in out["classes"].items():
        for k, v in r.get("risk", {}).items():
            print(f"{cls} {k:9s} leg  {fmt(v['candidate'])}")
            print(f"{cls} {k:9s} EW   {fmt(v['baseline'])}")
    with open("research/LOWVOL_LOWBETA_2026-11-30.json", "w") as fh:
        json.dump(out, fh, indent=1)
    print("\nwrote research/LOWVOL_LOWBETA_2026-11-30.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
