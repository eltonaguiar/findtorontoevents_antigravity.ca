#!/usr/bin/env python3
"""Is there any prediction with materially higher certainty than a coin flip?

The 1h/1d directional models top out at AUC 0.51-0.52 and 51-54 % hit rate, which is what "no
edge" looks like. This script tests the two families that are documented to sit far above that,
with no fitting and no free parameters:

  1. VARIANCE RISK PREMIUM — "will implied vol exceed the vol actually realised over the next
     month?" Forecast: IV_t (known at the close) vs realised vol over t+1..t+21 (unknown then).
     Nothing is estimated, so there is no overfitting channel; the risk premium is a
     well-documented risk compensation, not a pattern mined from this data.

  2. LONG-HORIZON TREND — "will the next 21 days be up, given the last 12 months?" The classic
     time-series momentum sign rule. Included because if the user wants DIRECTION with better
     than 55 % certainty, this is the only family that has ever delivered it.

Every series is non-overlapping at its horizon so the hit rates are counts of independent-ish
events, not the same 21 days counted 21 times.

Costs: the VRP P&L is quoted gross (there is no options chain on disk); the trend test charges
2 bp per 21-day round trip, the repo convention for equities.

Writes research/CERTAINTY_SCAN_2026-11-30.json
"""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "research" / "CERTAINTY_SCAN_2026-11-30.json"
sys.path.insert(0, str(REPO / "tools" / "research"))
from risk_metrics import perf  # noqa: E402

H21 = 21
H5 = 5
COST_BP = 2.0

PAIRS = {
    # implied-vol index -> underlying. MOVE is in ANNUALISED BASIS POINTS, so its underlying series
    # must be converted to bp too; mixing units once produced a fake 100 % hit rate.
    "^VIX": ("^GSPC", "pct"),
    "^VXN": ("^NDX", "pct"),
    "^GVZ": ("GC=F", "pct"),
    "^OVX": ("CL=F", "pct"),
    "^MOVE": ("^TNX", "bp"),
}


def _close(ticker: str, start: str = "2005-01-01") -> pd.Series | None:
    import yfinance as yf
    try:
        d = yf.download(ticker, start=start, progress=False, auto_adjust=False)["Close"]
    except Exception:
        return None
    if d is None or len(d) == 0:
        return None
    s = pd.Series(np.asarray(d).ravel(), index=d.index)
    return s.dropna()


def auc(y: np.ndarray, score: np.ndarray) -> float:
    """Rank-based AUC (Mann-Whitney), no sklearn dependency."""
    y = np.asarray(y, dtype=int)
    score = np.asarray(score, dtype=float)
    pos, neg = score[y == 1], score[y == 0]
    if len(pos) == 0 or len(neg) == 0:
        return float("nan")
    order = np.argsort(np.concatenate([pos, neg]))
    ranks = np.empty(len(order), dtype=float)
    ranks[order] = np.arange(1, len(order) + 1)
    r_pos = ranks[: len(pos)].sum()
    return float((r_pos - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def realised_vol(r: pd.Series, h: int, unit: str) -> pd.Series:
    """Annualised vol over the NEXT h periods (shifted, so it is the unknown)."""
    if unit == "bp":          # yields in %: stdev of daily change in pp -> bp per year
        return r.rolling(h).std().shift(-h) * np.sqrt(252) * 100
    return r.rolling(h).std().shift(-h) * np.sqrt(252) * 100


def vrp_one(iv_t: str, u_t: str, unit: str) -> dict | None:
    iv = _close(iv_t)
    ux = _close(u_t)
    if iv is None or ux is None or len(iv) < 600 or len(ux) < 600:
        return None
    r = ux.diff() if unit == "bp" else np.log(ux).diff()
    fwd21 = realised_vol(r, H21, unit)
    fwd5 = realised_vol(r, H5, unit)
    d = pd.concat([iv.rename("iv"), fwd21.rename("f21"), fwd5.rename("f5")],
                  axis=1, sort=True).dropna()
    if len(d) < 500:
        return None
    # non-overlapping monthly sample for the hit rates
    m = d.iloc[::H21].copy()
    hit21 = float((m.iv > m.f21).mean())
    hit5 = float((m.iv > m.f5).mean())
    # Certainty by regime: the premium is thinnest exactly where vol is cheapest.
    m["iv_q"] = pd.qcut(m.iv, 5, labels=False, duplicates="drop")
    by_q = {int(q): {"n": int(len(g)), "iv_median": round(float(g.iv.median()), 1),
                     "hit_rate": round(float((g.iv > g.f21).mean()), 3)}
            for q, g in m.groupby("iv_q")}
    yrs = m.groupby(m.index.year).apply(lambda g: float((g.iv > g.f21).mean()),
                                        include_groups=False)
    return {
        "implied": iv_t, "underlying": u_t, "unit": unit,
        "n_monthly": int(len(m)), "n_overlapping": int(len(d)),
        "window": [str(d.index.min().date()), str(d.index.max().date())],
        "hit_rate_21d": hit21, "hit_rate_5d": hit5,
        "median_premium_vol_pts": float((m.iv - m.f21).median()),
        "hit_rate_overlapping_21d": float((d.iv > d.f21).mean()),
        "by_iv_quintile": by_q,
        "worst_years": {str(y): round(float(v), 3)
                        for y, v in yrs.nsmallest(3).items()},
        "share_years_above_70pct": float((yrs > 0.70).mean()),
    }


def vrp_pnl_spx() -> dict | None:
    """Short-variance P&L in variance units: (IV/100)^2 - realised_variance over the month."""
    iv = _close("^VIX")
    spx = _close("^GSPC")
    if iv is None or spx is None:
        return None
    r = np.log(spx).diff()
    rv = r.rolling(H21).std().shift(-H21) * np.sqrt(252)          # decimal vol
    d = pd.concat([iv.rename("iv"), rv.rename("rv")], axis=1, sort=True).dropna()
    m = d.iloc[::H21].copy()
    m["pnl"] = (m.iv / 100.0) ** 2 - m.rv ** 2          # variance points per unit vega
    # P&L is in vol points, not returns, so a return series needs a declared capital base:
    # 10 vol points of collateral per unit of vega. Stated, not fitted.
    m["pnl_pct_vega"] = m.pnl * 100
    m["ret"] = m["pnl_pct_vega"] / (10 * 100)
    risk = perf(m["ret"], ppy=12)
    worst = m["pnl_pct_vega"].nsmallest(3)
    best = m["pnl_pct_vega"].nlargest(3)
    return {
        "n_months": int(len(m)), "share_positive": float((m.pnl > 0).mean()),
        "capital_convention": "10 vol points of collateral per unit of vega",
        "risk": risk,
        "worst_months": [{"date": str(i.date()), "pnl": round(float(v), 2)}
                         for i, v in worst.items()],
        "best_months": [{"date": str(i.date()), "pnl": round(float(v), 2)}
                        for i, v in best.items()],
        "note": ("P&L in 'vol point' units on 1 unit of vega per month, gross of option costs "
                 "and of the gamma/hedging slippage a real short-variance book pays."),
    }


def vrp_conditioning() -> dict:
    """Does conditioning sharpen the 81% claim? Answer: barely on hit rate, hugely on tail."""
    vix, vix3m, spx = _close("^VIX", "2006-07-01"), _close("^VIX3M", "2006-07-01"), _close("^GSPC")
    if vix is None or vix3m is None or spx is None:
        return {}
    r = np.log(spx).diff()
    rv = r.rolling(H21).std().shift(-H21) * np.sqrt(252) * 100
    d = pd.concat([vix.rename("iv"), vix3m.rename("iv3"), rv.rename("rv")],
                  axis=1, sort=True).dropna().iloc[::H21]
    d["premium"] = d.iv - d.rv
    buckets = {
        "all": d,
        "contango_iv_below_3m": d[d.iv < d.iv3],
        "backwardated": d[d.iv >= d.iv3],
        "iv_under_20": d[d.iv < 20],
        "iv_20_to_30": d[(d.iv >= 20) & (d.iv < 30)],
        "iv_over_30": d[d.iv >= 30],
    }
    out = {}
    for name, g in buckets.items():
        if len(g) < 10:
            continue
        out[name] = {"n": int(len(g)), "hit_rate": float((g.premium > 0).mean()),
                     "median_premium_vol_pts": float(g.premium.median()),
                     "mean_premium_vol_pts": float(g.premium.mean()),
                     "worst_month_vol_pts": float(g.premium.min())}
    return out


def _panel_series() -> dict[str, pd.Series]:
    out = {}
    for folder in ("longpanel", "etf_long", "stock_long"):
        for f in glob.glob(str(REPO / "data/cache" / folder / "*_1d.csv")):
            name = Path(f).stem.replace("_1d", "")
            if name in out:
                continue
            try:
                d = pd.read_csv(f)
            except (OSError, ValueError):
                continue
            cols = {c.lower(): c for c in d.columns}
            if "close" not in cols or "date" not in cols:
                continue
            s = pd.to_numeric(d[cols["close"]], errors="coerce")
            idx = pd.to_datetime(d[cols["date"]], utc=True, errors="coerce")
            s.index = idx
            s = s[~s.index.isna()].dropna().sort_index()
            if len(s) > 1500:
                out[name] = s
    return out


def tsmom_scan() -> dict:
    """12-1 momentum sign vs the next 21 days, non-overlapping. Does direction ever beat 55%?"""
    rows = {}
    for name, px in _panel_series().items():
        lr = np.log(px).diff()
        signal = lr.rolling(252 - 21).sum().shift(21)               # 12m, skip 1m
        fwd = lr.rolling(H21).sum().shift(-H21)                     # next 21 days
        d = pd.concat([signal.rename("sig"), fwd.rename("fwd")], axis=1, sort=True).dropna()
        if len(d) < 400:
            continue
        m = d.iloc[::H21]
        if len(m) < 60:
            continue
        y = (m.fwd > 0).astype(int)
        pred = (m.sig > 0).astype(int)
        hit = float((y == pred).mean())
        rows[name] = {
            "n": int(len(m)), "hit_rate": hit,
            "base_rate_up": float(y.mean()),
            "auc": auc(y.to_numpy(), m.sig.to_numpy()),
            "mean_fwd_bp_when_up": float(m.fwd[y == 1].mean() * 1e4),
            "mean_fwd_bp_when_down": float(m.fwd[y == 0].mean() * 1e4),
            "net_bp_per_month_long_short": float(((2 * pred - 1) * m.fwd * 1e4 - COST_BP).mean()),
        }
    if not rows:
        return {}
    hits = np.array([r["hit_rate"] for r in rows.values()])
    return {
        "assets": rows,
        "summary": {
            "n_assets": len(rows),
            "median_hit_rate": float(np.median(hits)),
            "share_assets_above_55pct": float((hits > 0.55).mean()),
            "best": max(rows, key=lambda k: rows[k]["hit_rate"]),
            "best_hit_rate": float(hits.max()),
            "median_net_bp_per_month": float(np.median(
                [r["net_bp_per_month_long_short"] for r in rows.values()])),
        },
    }


def main() -> int:
    res = {"protocol": ("parameter-free rules; non-overlapping samples; IV known at t, RV "
                        "measured over t+1..t+h; no model fitting anywhere"),
           "vrp": {}, "tsmom": {}}
    for iv_t, (u_t, unit) in PAIRS.items():
        r = vrp_one(iv_t, u_t, unit)
        if r:
            res["vrp"][iv_t] = r
            print(f"{iv_t:7s}/{u_t:7s} n={r['n_monthly']:4d} "
                  f"hit21={r['hit_rate_21d']:.3f} hit5={r['hit_rate_5d']:.3f} "
                  f"prem={r['median_premium_vol_pts']:+.2f} "
                  f"years>70%={r['share_years_above_70pct']:.0%} "
                  f"worst year {min(r['worst_years'], key=r['worst_years'].get)}")
    res["vrp_pnl_spx"] = vrp_pnl_spx()
    p = res["vrp_pnl_spx"]
    if p:
        print(f"\nshort-variance SPX: {p['n_months']} months, "
              f"{p['share_positive']:.1%} positive, Sharpe {p['risk'].get('sharpe'):+.2f}, "
              f"MDD {p['risk'].get('max_drawdown_pct'):.1f}%, "
              f"worst {p['worst_months'][0]['date']} ({p['worst_months'][0]['pnl']:+.0f})")
    res["vrp_conditioning"] = vrp_conditioning()
    for k, v in res["vrp_conditioning"].items():
        print(f"  {k:22s} n={v['n']:3d} hit={v['hit_rate']:.3f} "
              f"median_prem={v['median_premium_vol_pts']:+5.2f} "
              f"worst={v['worst_month_vol_pts']:+6.1f}")
    res["tsmom"] = tsmom_scan()
    s = res["tsmom"].get("summary", {})
    if s:
        med_edge = float(np.median([r["hit_rate"] - r["base_rate_up"]
                                    for r in res["tsmom"]["assets"].values()]))
        s["median_edge_over_base_rate"] = med_edge
        print(f"\nTSMOM 12-1: {s['n_assets']} assets, median hit {s['median_hit_rate']:.3f}, "
              f"median base rate {np.median([r['base_rate_up'] for r in res['tsmom']['assets'].values()]):.3f}, "
              f"**median edge over base rate {med_edge:+.3f}**, "
              f"{s['share_assets_above_55pct']:.0%} above 55% on raw hit")
    OUT.write_text(json.dumps(res, indent=1, default=float))
    print("wrote", OUT.relative_to(REPO))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
