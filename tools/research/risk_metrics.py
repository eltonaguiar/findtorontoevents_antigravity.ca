#!/usr/bin/env python3
"""Risk-adjusted metrics used to judge every candidate: Sharpe, Sortino, max drawdown, Calmar.

A signal is not an improvement because it earns more. It is an improvement only if, on the same
sample and net of cost, it raises the Sharpe ratio or cuts the max drawdown relative to the thing
it replaces. These helpers make that comparison one line.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def perf(r: pd.Series | np.ndarray, ppy: int = 252) -> dict:
    """r = periodic simple returns, ppy = periods per year (252 daily, 12 monthly, 52 weekly)."""
    r = pd.Series(r, dtype=float).dropna()
    if len(r) < 3:
        return {"n": int(len(r))}
    eq = (1 + r).cumprod()
    peak = eq.cummax()
    dd = (eq / peak - 1)
    mdd = float(dd.min())
    ann = float(eq.iloc[-1] ** (ppy / len(r)) - 1)
    sd = float(r.std(ddof=1))
    mu = float(r.mean())
    down = r[r < 0]
    dsd = float(down.std(ddof=1)) if len(down) > 2 else np.nan
    return {
        "n": int(len(r)),
        "ann_return_pct": ann * 100,
        "ann_vol_pct": sd * np.sqrt(ppy) * 100,
        "sharpe": mu / sd * np.sqrt(ppy) if sd > 0 else np.nan,
        "sortino": mu / dsd * np.sqrt(ppy) if dsd and dsd > 0 else np.nan,
        "max_drawdown_pct": mdd * 100,
        "calmar": ann / abs(mdd) if mdd < 0 else np.nan,
        "hit_rate": float((r > 0).mean()),
    }


def compare(candidate: pd.Series, baseline: pd.Series, ppy: int = 252) -> dict:
    c, b = perf(candidate, ppy), perf(baseline, ppy)
    return {"candidate": c, "baseline": b,
            "delta": {"sharpe": (c.get("sharpe", np.nan) - b.get("sharpe", np.nan)),
                      "max_drawdown_pct": (c.get("max_drawdown_pct", np.nan)
                                           - b.get("max_drawdown_pct", np.nan)),
                      "calmar": (c.get("calmar", np.nan) - b.get("calmar", np.nan)),
                      "ann_return_pct": (c.get("ann_return_pct", np.nan)
                                         - b.get("ann_return_pct", np.nan))}}


def fmt(m: dict) -> str:
    if "sharpe" not in m:
        return f"n={m.get('n')}"
    return (f"ann={m['ann_return_pct']:+6.2f}% vol={m['ann_vol_pct']:5.2f}% "
            f"Sharpe={m['sharpe']:+.2f} Sortino={m['sortino']:+.2f} "
            f"MDD={m['max_drawdown_pct']:6.2f}% Calmar={m['calmar']:+.2f}")
