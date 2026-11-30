#!/usr/bin/env python3
"""Vol-targeting overlay — the one place a real Sharpe/MDD gain could exist.

Everything measured so far says the predictable part of this data is the SIZE of the next move,
not its direction (R² 0.31, IC 0.62 on vol; direction AUC ≈ 0.50 everywhere). So the honest use of
the model is sizing, and sizing is exactly what Sharpe / max-drawdown measure.

Protocol: causal HAR OLS on daily bars — predict next-day |r| from [rv5, rv20, rv60, 1], fitted on
an expanding window ending 1 bar before the prediction, refit every 30 days. Weight =
min(1, target / pred), target = expanding median of past predictions over 252 days, so average
exposure ≈ 1 and the comparison is like-for-like. Rebalancing cost 1 bp per unit of |Δweight|.
Long-only, no leverage, no shorts: this is an overlay, not a strategy.

Writes research/VOL_TARGET_OVERLAY_2026-11-30.json
"""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from risk_metrics import compare, fmt  # noqa: E402

COST_BP = 1.0
REFIT = 30
PURGE = 1
MIN_TRAIN = 250


def px_daily(sym: str) -> pd.Series | None:
    files = sorted(glob.glob(f"data/cache/binance_flow/klines5m/{sym}/*.csv"))
    if files:
        frames = []
        for f in files:
            df = pd.read_csv(f, header=None)
            if isinstance(df.iloc[0, 0], str) and not df.iloc[0, 0].isdigit():
                df = df.iloc[1:]
            df = df.iloc[:, :5]
            df.columns = ["ts", "o", "h", "l", "close"]
            frames.append(df)
        k = pd.concat(frames, ignore_index=True)
        k["ts"] = pd.to_numeric(k["ts"], errors="coerce")
        k["close"] = pd.to_numeric(k["close"], errors="coerce")
        k = k.dropna().drop_duplicates("ts").sort_values("ts")
        unit = "us" if k["ts"].iloc[0] > 1e15 else "ms"
        k["dt"] = pd.to_datetime(k["ts"], unit=unit, utc=True)
        return k.set_index("dt")["close"].resample("1D").last().dropna()
    for folder in ("data/cache/longpanel", "data/cache/etf_long", "data/cache/stock_long"):
        f = Path(f"{folder}/{sym}_1d.csv")
        if f.exists():
            break
    else:
        f = None
    if f is not None and f.exists():
        d = pd.read_csv(f)
        d.columns = [c.lower() for c in d.columns]
        s = pd.to_numeric(d["close"], errors="coerce")
        s.index = pd.to_datetime(d["date"], utc=True)
        return s[~s.index.isna()].sort_index()
    return None


def causal_har(px: pd.Series, cost_bp: float = COST_BP,
               floor: float = 0.0, cap: float = 1.0) -> pd.DataFrame:
    """Causal HAR vol forecast and the resulting exposure path.

    Returns a frame indexed by decision date with columns `r` (the return that
    follows the decision), `pred`, `target`, `w`, `turn`, `net`. Row t's weight
    uses information through the close of t-1 only, so it is safe to consume at
    any time on day t. This is the single implementation behind both the research
    overlay and `paper_trading.vol_sizing`.
    """
    r = np.log(px).diff().dropna()
    rv = {k: r.rolling(k).std() for k in (5, 20, 60)}
    y = r.abs().shift(-1)                      # next-day |return| is the target at time t
    X = np.column_stack([rv[5], rv[20], rv[60], np.ones(len(r))])
    ok = np.isfinite(X).all(axis=1) & np.isfinite(y)
    pred = np.full(len(r), np.nan)
    i = max(60, min(MIN_TRAIN, len(r) // 4))   # crypto sample here is ~182 days
    while i < len(r):
        cut = max(0, i - PURGE)
        tr = ok[:cut]
        if tr.sum() > max(60, len(r) // 10):
            beta, *_ = np.linalg.lstsq(X[:cut][tr], y.iloc[:cut][tr], rcond=None)
            end = min(len(r), i + REFIT)
            good = ok[i:end]
            pred[i:end] = np.where(good, X[i:end] @ beta, np.nan)
        i += REFIT
    pred = pd.Series(pred, index=r.index)
    target = pred.expanding(min_periods=max(10, len(r) // 10)).median().shift(1)
    w = (target / pred).clip(lower=floor, upper=cap).shift(1).fillna(0.0)  # decided before the return
    valid = pred.notna() & target.notna()
    r = r[valid]
    w = w[valid]
    turn = w.diff().abs().fillna(w.abs())
    net = w * r - turn * cost_bp / 1e4
    return pd.DataFrame({"r": r, "pred": pred[valid], "target": target[valid],
                         "w": w, "turn": turn, "net": net})


def overlay(px: pd.Series) -> dict:
    d = causal_har(px)
    r, w, turn, net = d["r"], d["w"], d["turn"], d["net"]
    out = {"n_days": int(len(r)), "window": [str(r.index.min().date()), str(r.index.max().date())],
           "avg_weight": float(w.mean()), "avg_turnover": float(turn.mean()),
           "exposure_pct_of_days": float((w > 0.05).mean()),
           "risk": compare(net, r, ppy=365)}
    out["risk"]["cost_bp_per_unit_turnover"] = COST_BP
    return out


def main() -> int:
    out = {"protocol": "causal HAR, expanding, refit 30d, weights decided on prior close",
           "symbols": {}}
    # klines-derived crypto (BTCUSDT…) only spans 182 days once resampled to daily, which leaves
    # ~40 usable overlay days — far too few for a Sharpe/MDD claim — so the longpanel series
    # (2015→) are used for crypto instead.
    for sym in ("BTC-USD", "ETH-USD", "SOL-USD", "DOGE-USD", "SPY", "QQQ", "GLD", "TLT"):
        px = px_daily(sym)
        if px is None or len(px) < 150:
            out["symbols"][sym] = {"error": "insufficient data"}
            continue
        res = overlay(px)
        out["symbols"][sym] = res
        d = res["risk"]["delta"]
        print(f"{sym:9s} {res['window'][0]}..{res['window'][1]} n={res['n_days']} "
              f"w={res['avg_weight']:.2f} | BH {fmt(res['risk']['baseline'])} | "
              f"VT {fmt(res['risk']['candidate'])} | dSharpe {d['sharpe']:+.2f} "
              f"dMDD {d['max_drawdown_pct']:+.1f}pp")
    with open("research/VOL_TARGET_OVERLAY_2026-11-30.json", "w") as fh:
        json.dump(out, fh, indent=1)
    print("wrote research/VOL_TARGET_OVERLAY_2026-11-30.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
