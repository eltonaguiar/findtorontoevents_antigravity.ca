#!/usr/bin/env python3
"""Day-level estimator, frozen as the ONLY accepted inference for event-style signals (IT-30).

Registered in research/prereg_it23_30_2026-11-30.md. Rationale: events cluster inside a handful
of cascade days, so a trade-level t-stat counts the same day many times. The unit here is the DAY.

    effect_day = mean(fwd_h | event rows that day) - mean(fwd_h | ALL rows that day)

pooled equal-weight across symbols, tested with a stationary block bootstrap over days (block = 8).
Rule: a signal that passes at trade level and fails here is REFUTED, with no discretionary override.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd


def _nonoverlap(df: pd.DataFrame, mask: pd.Series, h_bars: int) -> pd.DataFrame:
    idx = np.flatnonzero(mask.to_numpy())
    keep, last = [], -10 ** 9
    for i in idx:
        if i - last >= h_bars:
            keep.append(i)
            last = i
    return df.iloc[keep]


def _boot_ci(x: np.ndarray, block: int = 8, reps: int = 2000, seed: int = 3):
    rng = np.random.default_rng(seed)
    n = len(x)
    out = []
    for _ in range(reps):
        starts = rng.integers(0, n, n // block + 1)
        idx = np.concatenate([np.arange(s, s + block) % n for s in starts])[:n]
        out.append(x[idx].mean())
    out = np.array(out)
    return float(np.percentile(out, 2.5)), float(np.percentile(out, 97.5)), float(
        2 * min((out <= 0).mean(), (out >= 0).mean()))


def run(panel: pd.DataFrame, mask: pd.Series, h: str = "1h", h_bars: int = 12,
        block: int = 8, label: str = "") -> dict:
    """panel: DatetimeIndex, columns fwd_<h>; mask: boolean Series aligned to panel."""
    df = panel.assign(period=np.where(np.arange(len(panel)) < int(len(panel) * 0.60), "IS", "OOS"))
    mask = mask.reindex(df.index).fillna(False).astype(bool)
    recs = []
    for period in ("IS", "OOS"):
        sub = df[df["period"] == period]
        m = mask.reindex(sub.index).fillna(False).astype(bool)
        ev = _nonoverlap(sub, m, h_bars).dropna(subset=[f"fwd_{h}"])
        all_day = sub.assign(day=sub.index.date).groupby("day")[f"fwd_{h}"].mean()
        if not len(ev):
            continue
        for day, grp in ev.assign(day=ev.index.date).groupby("day"):
            base = all_day.get(day, np.nan)
            recs.append({"period": period, "day": str(day), "n": len(grp),
                         "effect_bp": float((grp[f"fwd_{h}"].mean() - base) * 1e4)})
    d = pd.DataFrame(recs)
    out = {"signal": label, "horizon": h}
    if d.empty:
        out["verdict"] = "INCONCLUSIVE"
        return out
    for period in ("IS", "OOS"):
        x = d[d["period"] == period]["effect_bp"].to_numpy()
        if len(x) < 5:
            out[period] = {"n_days": int(len(x))}
            continue
        t = float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x))))
        lo, hi, p = _boot_ci(x, block)
        out[period] = {"n_days": int(len(x)), "mean_effect_bp": float(x.mean()),
                       "median_effect_bp": float(np.median(x)), "t": t,
                       "hit_rate": float((x > 0).mean()), "boot_ci95": [lo, hi],
                       "boot_p": p}
    out["verdict"] = _verdict(out)
    return out


def _verdict(out: dict) -> str:
    """OOS must clear t >= 2 AND keep the IS sign at >= 50 % of the IS magnitude.

    Sign-consistency is part of rule 2 of the forced-flow prereg. Without it, an IS-negative /
    OOS-positive cell would be crowned a pass on the strength of its later half alone.
    """
    ins, oos = out.get("IS", {}), out.get("OOS", {})
    if oos.get("n_days", 0) < 20:
        return "INCONCLUSIVE"
    if oos.get("t", 0) < 2 or oos.get("mean_effect_bp", 0) <= 0:
        return "REFUTED"
    if ins.get("n_days", 0) >= 5:
        if ins["mean_effect_bp"] <= 0:
            return "REFUTED_SIGN_FLIP_IS_OOS"
        if abs(oos["mean_effect_bp"]) < 0.5 * abs(ins["mean_effect_bp"]):
            return "REFUTED_DECAY"
    return "PASS_DAYLEVEL"


def main() -> int:
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from forced_flow_orderflow import annotate, build_panel

    syms = "BTCUSDT,ETHUSDT,SOLUSDT,BNBUSDT,XRPUSDT,DOGEUSDT".split(",")
    results = {}
    for h, hb in (("1h", 12), ("4h", 48)):
        per_sym_frames = {}
        for sym in syms:
            df = annotate(build_panel(sym))
            per_sym_frames[sym] = df
        for sig in ("sell_cascade", "buy_cascade", "ctrl_sell", "ctrl_buy"):
            recs = []
            for sym, df in per_sym_frames.items():
                r = run(df, df[sig], h=h, h_bars=hb, label=f"{sig}")
                recs.append(r)
            # pool the per-day effects across symbols by re-running on the union of days
            effects = {}
            for sym, df in per_sym_frames.items():
                sub_mask = df[sig]
                split = int(len(df) * 0.60)
                tmp = df.assign(period=np.where(np.arange(len(df)) < split, "IS", "OOS"))
                for period in ("IS", "OOS"):
                    s = tmp[tmp["period"] == period]
                    m = sub_mask.reindex(s.index).fillna(False).astype(bool)
                    ev = _nonoverlap(s, m, hb).dropna(subset=[f"fwd_{h}"])
                    base = s.assign(day=s.index.date).groupby("day")[f"fwd_{h}"].mean()
                    for day, grp in ev.assign(day=ev.index.date).groupby("day"):
                        effects.setdefault((period, str(day)), []).append(
                            (grp[f"fwd_{h}"].mean() - base.get(day, np.nan)) * 1e4)
            out = {"signal": sig, "horizon": h}
            for period in ("IS", "OOS"):
                x = np.array([np.nanmean(v) for (p, _), v in effects.items() if p == period])
                x = x[~np.isnan(x)]
                if len(x) < 5:
                    out[period] = {"n_days": int(len(x))}
                    continue
                lo, hi, pv = _boot_ci(x)
                out[period] = {"n_days": int(len(x)), "mean_effect_bp": float(x.mean()),
                               "t": float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))),
                               "hit_rate": float((x > 0).mean()), "boot_ci95": [lo, hi],
                               "boot_p": pv}
            o = out.get("OOS", {})
            out["verdict"] = _verdict(out)
            results[f"{sig}|{h}"] = out
            print(f"{sig:13s} {h:2s} IS={out.get('IS', {}).get('mean_effect_bp', float('nan')):+7.2f} bp "
                  f"(t={out.get('IS', {}).get('t', float('nan')):+5.2f}) "
                  f"OOS={o.get('mean_effect_bp', float('nan')):+7.2f} bp (t={o.get('t', float('nan')):+5.2f}) "
                  f"-> {out['verdict']}")
    with open("research/DAYLEVEL_REPLAY_2026-11-30.json", "w") as fh:
        json.dump({"prereg": "research/prereg_it23_30_2026-11-30.md", "results": results}, fh, indent=1)
    print("wrote research/DAYLEVEL_REPLAY_2026-11-30.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
