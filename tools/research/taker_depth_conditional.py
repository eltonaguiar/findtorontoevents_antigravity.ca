#!/usr/bin/env python3
"""IT-28 — taker-flow imbalance conditioned on book thickness (adverse selection).

Registered in research/prereg_it23_30_2026-11-30.md.

Story: thin book + one-sided taker flow = the flow is picking off stale quotes, so fade it;
thick book + one-sided flow = someone informed is absorbing size, so follow it. This is the one
conditional that could rescue the (refuted) raw taker-flow signal.

Data: binance_flow/metrics (taker long/short volume ratio, 5-min) and bookDepth total notional
at ±1 % (bid = negative band; days with frozen inner bands from issue #496 are dropped).
Thickness ranking uses an expanding past-only 33rd / 67th percentile with a 30-day minimum.

Writes research/TAKER_DEPTH_CONDITIONAL_2026-11-30.json
"""
from __future__ import annotations

import glob
import json

import numpy as np
import pandas as pd

# 2026-11-30: bookDepth backfilled for the other four majors, so the thick-book arm
# is no longer empty on a BTC/ETH-only sample.
SYMS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT", "DOGEUSDT"]
COST_BP = 4.0
MIN_DISTINCT = 500


def depth_total(sym: str) -> pd.Series:
    frames = []
    for f in sorted(glob.glob(f"data/cache/binance_flow/bookDepth/{sym}/*.csv")):
        d = pd.read_csv(f)
        d["band"] = d["percentage"].astype(float).round(2)
        counts = d.groupby("band")["notional"].nunique()
        bad = {b for b, c in counts.items() if c < MIN_DISTINCT}
        if bad:
            d = d[~d["band"].isin(bad)]
        d = d[d["band"].isin([-1.0, 1.0])]
        d["dt"] = pd.to_datetime(d["timestamp"], utc=True)
        frames.append(d.groupby("dt")["notional"].sum())
    return pd.concat(frames).sort_index().resample("5min").mean()


def panel(sym: str, thickness: str = "expanding", window_days: int = 30) -> pd.DataFrame:
    """Build the 5-min panel with thin/thick thresholds.

    `thickness="expanding"` is the registered definition (past-only expanding 33rd/67th
    percentile, 30-day minimum). It breaks when the depth *level* shifts: from 2026-11
    BTC's depth fell ~25 % against a percentile anchored on earlier, deeper days, so only
    7 % of OOS rows qualify as thick and the arm cannot be estimated at all.

    `thickness="rolling"` uses a past-only rolling window of the same length instead, so
    the split tracks the level and each arm stays populated. It is a declared deviation
    from the sealed prereg, reported separately and labelled exploratory.
    """
    frames = []
    for f in sorted(glob.glob(f"data/cache/binance_flow/metrics/{sym}/*.csv")):
        frames.append(pd.read_csv(f))
    m = pd.concat(frames, ignore_index=True)
    m["dt"] = pd.to_datetime(m["create_time"], utc=True)
    m = m.drop_duplicates("dt").sort_values("dt").set_index("dt")
    r = pd.to_numeric(m["sum_taker_long_short_vol_ratio"], errors="coerce").clip(lower=1e-9)
    as_ = 1.0 / (1.0 + r)
    as_1h = as_.rolling(12).mean().resample("5min").last()
    k = []
    for f in sorted(glob.glob(f"data/cache/binance_flow/klines5m/{sym}/*.csv")):
        df = pd.read_csv(f, header=None)
        if isinstance(df.iloc[0, 0], str) and not df.iloc[0, 0].isdigit():
            df = df.iloc[1:]
        df = df.iloc[:, :5]
        df.columns = ["ts", "o", "h", "l", "close"]
        k.append(df)
    kk = pd.concat(k, ignore_index=True)
    kk["ts"] = pd.to_numeric(kk["ts"], errors="coerce")
    kk["close"] = pd.to_numeric(kk["close"], errors="coerce")
    kk = kk.dropna().drop_duplicates("ts").sort_values("ts")
    unit = "us" if kk["ts"].iloc[0] > 1e15 else "ms"
    kk["dt"] = pd.to_datetime(kk["ts"], unit=unit, utc=True)
    close = kk.set_index("dt")["close"].resample("5min").last()
    d = pd.DataFrame({"as_1h": as_1h, "close": close, "depth": depth_total(sym)})
    d = d.dropna(subset=["as_1h", "close", "depth"])
    d["fwd_1h"] = np.log(d["close"].shift(-12) / d["close"])
    if thickness == "rolling":
        win = 12 * 24 * window_days
        minp = min(win, 12 * 24 * 30)
        q33 = d["depth"].rolling(win, min_periods=minp).quantile(0.33)
        q67 = d["depth"].rolling(win, min_periods=minp).quantile(0.67)
    else:
        minp = 12 * 24 * 30
        q33 = d["depth"].expanding(min_periods=minp).quantile(0.33)
        q67 = d["depth"].expanding(min_periods=minp).quantile(0.67)
    d["q33"] = q33.shift(1)
    d["q67"] = q67.shift(1)
    return d.dropna(subset=["q33", "q67"])


def cell(s: pd.DataFrame) -> dict:
    """Non-overlapping quintile long-short on AS_1h at 1h horizon."""
    s = s.dropna(subset=["fwd_1h"]).iloc[::12]
    if len(s) < 60:
        return {"n": int(len(s)), "note": "too few non-overlapping rows"}
    qhi, qlo = s["as_1h"].quantile(0.8), s["as_1h"].quantile(0.2)
    ln = s.loc[s["as_1h"] >= qhi, "fwd_1h"]
    sh = s.loc[s["as_1h"] <= qlo, "fwd_1h"]
    ls = float((ln.mean() - sh.mean()) * 1e4)
    se = np.sqrt(ln.var(ddof=1) / len(ln) + sh.var(ddof=1) / len(sh))
    return {"n": int(len(s)), "n_long": int(len(ln)), "n_short": int(len(sh)),
            "long_bp": float(ln.mean() * 1e4), "short_bp": float(sh.mean() * 1e4),
            "ls_bp_gross": ls, "ls_bp_net": ls - COST_BP,
            "t": float(ls / (se * 1e4)) if se > 0 else float("nan")}


def run_variant(thickness: str, window_days: int = 30) -> dict:
    label = thickness if thickness == "expanding" else f"rolling{window_days}d"
    out = {"thickness": label, "window_days": window_days,
           "prereg": "research/prereg_it23_30_2026-11-30.md",
           "cost_bp": COST_BP, "symbols": {}, "verdicts": {}}
    for sym in SYMS:
        d = panel(sym, thickness=thickness, window_days=window_days)
        split = int(len(d) * 0.60)
        d = d.assign(period=np.where(np.arange(len(d)) < split, "IS", "OOS"))
        res = {"rows": int(len(d)), "window": [str(d.index.min()), str(d.index.max())],
               "cells": {}}
        for period in ("IS", "OOS"):
            s = d[d["period"] == period]
            res["cells"][f"all|{period}"] = cell(s)
            res["cells"][f"thin|{period}"] = cell(s[s["depth"] <= s["q33"]])
            res["cells"][f"thick|{period}"] = cell(s[s["depth"] >= s["q67"]])
            res[f"depth_median_{period}"] = float(s["depth"].median())
            res[f"q67_median_{period}"] = float(s["q67"].median())
            res[f"frac_thick_{period}"] = float((s["depth"] >= s["q67"]).mean())
        out["symbols"][sym] = res
        print(f"\n[{label}] {sym} rows={len(d)} {res['window'][0][:10]}.."
              f"{res['window'][1][:10]}  thick share IS/OOS "
              f"{res['frac_thick_IS']:.0%}/{res['frac_thick_OOS']:.0%}")
        for k, v in res["cells"].items():
            if "ls_bp_gross" in v:
                print(f"  {k:12s} n={v['n']:5d} LS={v['ls_bp_gross']:+7.1f} "
                      f"net={v['ls_bp_net']:+7.1f} t={v['t']:+5.2f}")
            else:
                print(f"  {k:12s} {v.get('note')}")
    return add_verdicts(out)


def add_verdicts(out: dict) -> dict:
    # Registered rule (gain >= 4 bp over the unconditional) is NOT sufficient on its own:
    # a noisy negative baseline flips it to PASS on a t=0.15 "gain" (XRPUSDT, 2026-11-30).
    # The programme's inference gate also applies — OOS t >= 2 and IS sign consistency
    # at >= 50 % of the OOS magnitude — so a cell must clear BOTH to count.
    verdicts = {}
    for sym, r in out["symbols"].items():
        base_c = r["cells"].get("all|OOS", {})
        base = base_c.get("ls_bp_gross", np.nan)
        arms = {}
        for arm in ("thin", "thick"):
            oos = r["cells"].get(f"{arm}|OOS", {})
            is_ = r["cells"].get(f"{arm}|IS", {})
            if "ls_bp_gross" not in oos:
                arms[arm] = {"oos": None, "note": oos.get("note", "empty")}
                continue
            same_sign = ("ls_bp_gross" in is_
                         and np.sign(is_["ls_bp_gross"]) == np.sign(oos["ls_bp_gross"])
                         and abs(is_["ls_bp_gross"]) >= 0.5 * abs(oos["ls_bp_gross"]))
            arms[arm] = {
                "oos_ls_bp": oos["ls_bp_gross"], "oos_t": oos["t"], "oos_n": oos["n"],
                "is_ls_bp": is_.get("ls_bp_gross") if "ls_bp_gross" in is_ else None,
                "is_t": is_.get("t") if "ls_bp_gross" in is_ else None,
                "gain_bp": (float(oos["ls_bp_gross"] - base)
                            if base == base else None),
                "registered_gain_ok": bool(base == base
                                           and oos["ls_bp_gross"] - base >= 4),
                "passes_t_gate": bool(oos["t"] >= 2.0),
                "is_sign_consistent": bool(same_sign),
            }
            arms[arm]["verdict"] = ("PASS" if (arms[arm]["registered_gain_ok"]
                                               and arms[arm]["passes_t_gate"]
                                               and arms[arm]["is_sign_consistent"])
                                    else "REFUTED")
        best = max((a.get("gain_bp", -np.inf) for a in arms.values()
                    if a.get("gain_bp") is not None), default=None)
        verdicts[sym] = {
            "unconditional_ls_bp": base if base == base else None,
            "best_gain_bp": best,
            "thin": arms.get("thin"), "thick": arms.get("thick"),
            "verdict": "PASS" if any(a.get("verdict") == "PASS" for a in arms.values())
            else "REFUTED",
        }
    out["verdicts"] = verdicts
    return out


def _clean(o):
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (float, np.floating)):
        return None if not np.isfinite(o) else float(o)
    if isinstance(o, np.integer):
        return int(o)
    return o


def main() -> int:
    variants = {
        "expanding": run_variant("expanding"),          # sealed prereg definition
        "rolling30d": run_variant("rolling", 30),        # adapts to a level shift
        "rolling5d": run_variant("rolling", 5),          # local rank: the right measure when
                                                         # depth trends inside every window
    }
    payload = {
        "prereg": "research/prereg_it23_30_2026-11-30.md",
        "registered_variant": "expanding",
        "exploratory_variant": (
            "rolling: 30-day past-only window quantiles. Declared deviation 2026-11-30 - the "
            "registered expanding percentile is anchored on deeper days, so after the ~25% "
            "depth drop only 7% of OOS rows qualify as thick and that arm cannot be "
            "estimated. Reported separately; the sealed verdict stays the expanding one."),
        "cost_bp": COST_BP,
        "variants": variants,
    }
    with open("research/TAKER_DEPTH_CONDITIONAL_2026-11-30.json", "w") as fh:
        json.dump(_clean(payload), fh, indent=1)
    for name, v in variants.items():
        passed = [s for s, d in v["verdicts"].items() if d["verdict"] == "PASS"]
        print(f"\n{name}: {len(passed)}/{len(v['verdicts'])} PASS {passed}")
    print("wrote research/TAKER_DEPTH_CONDITIONAL_2026-11-30.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
