#!/usr/bin/env python3
"""Shared helpers for the squad backtest harnesses (squad1/2/3).

PAPER RESEARCH ONLY. No orders, no broker, no database.

Honesty rules baked in here (do not relax them in the harnesses):
  * signal is evaluated on a bar *close*; entry is the *next* bar open;
    exit is the open of the bar after the exit signal (1-bar delay both ways);
  * 10 bps round-trip cost is subtracted from every trade;
  * a symbol that cannot be fetched is reported as UNMEASURED, never filled
    with synthetic data;
  * gates: n >= 30, Wilson lower bound > 50%, bootstrap CI (2000 resamples,
    seed 42) of the mean trade PnL excluding 0, at least 2 of 3 chronological
    thirds with positive mean PnL. Nothing below a gate is called a winner.
"""

from __future__ import annotations

import math
from typing import Any, Callable

import numpy as np
import pandas as pd

COST_FRAC = 0.0010          # 10 bps round trip, in return fraction
BOOT_RESAMPLES = 2000
BOOT_SEED = 42
MIN_N = 30
WILSON_Z = 1.96
FETCH_TIMEOUT_S = 20.0


# ---------------------------------------------------------------------------
# data
# ---------------------------------------------------------------------------
def fetch_daily(symbol: str, period: str) -> pd.DataFrame | None:
    """Daily OHLCV via yfinance. Returns None (UNMEASURED) on any failure."""
    try:
        import yfinance as yf

        frame = yf.download(
            symbol, period=period, interval="1d",
            progress=False, auto_adjust=True, timeout=FETCH_TIMEOUT_S,
        )
    except Exception:
        return None
    if frame is None or frame.empty:
        return None
    # yfinance may return a MultiIndex column frame for a single ticker.
    if isinstance(frame.columns, pd.MultiIndex):
        frame.columns = [c[0] for c in frame.columns]
    needed = {"Open", "High", "Low", "Close", "Volume"}
    if not needed.issubset(set(frame.columns)):
        return None
    frame = frame.dropna(subset=["Open", "High", "Low", "Close"])
    frame["Volume"] = frame["Volume"].fillna(0.0)
    return frame if len(frame) > 60 else None


# ---------------------------------------------------------------------------
# indicator primitives (all causal: value at i uses data up to and incl. i)
# ---------------------------------------------------------------------------
def ema(series: pd.Series, span: int) -> pd.Series:
    return series.ewm(span=span, adjust=False).mean()


def sma(series: pd.Series, window: int) -> pd.Series:
    return series.rolling(window).mean()


def atr(frame: pd.DataFrame, window: int = 14) -> pd.Series:
    high, low, close = frame["High"], frame["Low"], frame["Close"]
    prev_close = close.shift(1)
    tr = pd.concat(
        [high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1
    ).max(axis=1)
    return tr.rolling(window).mean()


def rsi(series: pd.Series, window: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0.0).ewm(alpha=1.0 / window, adjust=False).mean()
    loss = (-delta.clip(upper=0.0)).ewm(alpha=1.0 / window, adjust=False).mean()
    rs = gain / loss.replace(0.0, np.nan)
    out = 100.0 - 100.0 / (1.0 + rs)
    return out.fillna(50.0)


def adx(frame: pd.DataFrame, window: int = 14) -> pd.Series:
    high, low, close = frame["High"], frame["Low"], frame["Close"]
    up = high.diff()
    down = -low.diff()
    plus_dm = pd.Series(np.where((up > down) & (up > 0), up, 0.0), index=frame.index)
    minus_dm = pd.Series(np.where((down > up) & (down > 0), down, 0.0), index=frame.index)
    tr = pd.concat([high - low, (high - close.shift(1)).abs(),
                    (low - close.shift(1)).abs()], axis=1).max(axis=1)
    atr_ = tr.ewm(alpha=1.0 / window, adjust=False).mean()
    plus_di = 100.0 * plus_dm.ewm(alpha=1.0 / window, adjust=False).mean() / atr_
    minus_di = 100.0 * minus_dm.ewm(alpha=1.0 / window, adjust=False).mean() / atr_
    dx = (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0.0, np.nan) * 100.0
    return dx.ewm(alpha=1.0 / window, adjust=False).mean().fillna(0.0)


# ---------------------------------------------------------------------------
# trade extraction
# ---------------------------------------------------------------------------
def trades_from_signals(frame: pd.DataFrame, entries: pd.Series, exits: pd.Series,
                        direction: int = 1) -> list[dict[str, Any]]:
    """Walk bars; entry signal on close i -> enter at open i+1; exit signal on
    close j -> exit at open j+1. Positions are non-overlapping. Direction +1
    long, -1 short. Cost is subtracted from every completed trade."""
    opens = frame["Open"].to_numpy(dtype=float)
    dates = frame.index
    ent = entries.fillna(False).to_numpy(dtype=bool)
    ex = exits.fillna(False).to_numpy(dtype=bool)
    trades: list[dict[str, Any]] = []
    in_pos = False
    entry_i = -1
    for i in range(len(frame) - 2):          # need i+1 for entry and later i+1 for exit
        if not in_pos and ent[i]:
            in_pos = True
            entry_i = i + 1
        elif in_pos and ex[i] and i + 1 > entry_i:
            entry_px, exit_px = opens[entry_i], opens[i + 1]
            if entry_px > 0 and exit_px > 0:
                gross = (exit_px / entry_px - 1.0) if direction > 0 else (entry_px / exit_px - 1.0)
                net = gross - COST_FRAC
                trades.append({
                    "entry_date": str(dates[entry_i])[:10],
                    "exit_date": str(dates[i + 1])[:10],
                    "entry_price": round(entry_px, 6),
                    "exit_price": round(exit_px, 6),
                    "direction": "LONG" if direction > 0 else "SHORT",
                    "ret_pct": round(net * 100.0, 6),
                })
            in_pos = False
    return trades


# ---------------------------------------------------------------------------
# statistics / gates
# ---------------------------------------------------------------------------
def wilson_lower(wins: int, n: int, z: float = WILSON_Z) -> float | None:
    if n <= 0:
        return None
    p = wins / n
    denom = 1.0 + z * z / n
    centre = p + z * z / (2.0 * n)
    margin = z * math.sqrt(p * (1.0 - p) / n + z * z / (4.0 * n * n))
    return round((centre - margin) / denom, 6)


def bootstrap_ci(returns_pct: list[float], resamples: int = BOOT_RESAMPLES,
                 seed: int = BOOT_SEED) -> dict[str, float | None]:
    """Percentile bootstrap CI of the mean trade return (%)."""
    if len(returns_pct) < 2:
        return {"mean": None, "lo": None, "hi": None}
    rng = np.random.default_rng(seed)
    arr = np.asarray(returns_pct, dtype=float)
    means = np.array([rng.choice(arr, size=len(arr), replace=True).mean()
                      for _ in range(resamples)])
    return {
        "mean": round(float(arr.mean()), 6),
        "lo": round(float(np.percentile(means, 2.5)), 6),
        "hi": round(float(np.percentile(means, 97.5)), 6),
    }


def thirds_positive(returns_pct: list[float]) -> dict[str, Any]:
    """Split trades chronologically in 3; count thirds with positive mean."""
    n = len(returns_pct)
    if n < 3:
        return {"positive": 0, "of": 3, "means": []}
    chunks = np.array_split(np.asarray(returns_pct, dtype=float), 3)
    means = [round(float(c.mean()), 6) if len(c) else None for c in chunks]
    positive = sum(1 for m in means if m is not None and m > 0)
    return {"positive": positive, "of": 3, "means": means}


def profile(trades: list[dict[str, Any]]) -> dict[str, Any]:
    """Full per-cell stats + gate verdict for one strategy-symbol pair."""
    rets = [t["ret_pct"] for t in trades]
    n = len(rets)
    if n == 0:
        return {"n": 0, "win_rate": None, "passes": False,
                "gates": {"n": False, "wilson": False, "bootstrap": False, "thirds": False},
                "reason": "no trades"}
    wins = [r for r in rets if r > 0]
    losses = [r for r in rets if r <= 0]
    gross_profit = sum(wins)
    gross_loss = abs(sum(losses))
    win_rate = len(wins) / n
    pf = round(gross_profit / gross_loss, 6) if gross_loss > 0 else None
    payoff = round((sum(wins) / len(wins)) / abs(sum(losses) / len(losses)), 6) if wins and losses else None
    ci = bootstrap_ci(rets)
    thirds = thirds_positive(rets)
    wil = wilson_lower(len(wins), n)
    gates = {
        "n": n >= MIN_N,
        "wilson": wil is not None and wil > 0.5,
        "bootstrap": ci["lo"] is not None and ci["lo"] > 0.0,
        "thirds": thirds["positive"] >= 2,
    }
    return {
        "n": n,
        "win_rate": round(win_rate, 6),
        "profit_factor": pf,
        "avg_pnl_pct": ci["mean"],
        "median_pnl_pct": round(float(np.median(rets)), 6),
        "payoff_ratio": payoff,
        "wilson_lo": wil,
        "bootstrap_lo": ci["lo"],
        "bootstrap_hi": ci["hi"],
        "thirds": thirds,
        "gates": gates,
        "passes": all(gates.values()),
    }


def sharpe(returns_pct: list[float]) -> float | None:
    """Per-trade Sharpe (mean / std), unannualized. Used only for ranking."""
    if len(returns_pct) < 2:
        return None
    arr = np.asarray(returns_pct, dtype=float)
    sd = float(arr.std(ddof=1))
    return round(float(arr.mean()) / sd, 6) if sd > 0 else None


def aggregate(cell_trades: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """Pool all trades of one strategy across symbols and re-apply the gates."""
    pooled: list[float] = []
    for trades in cell_trades.values():
        pooled.extend(t["ret_pct"] for t in trades)
    agg = profile([{"ret_pct": r} for r in pooled])
    agg["sharpe"] = sharpe(pooled)
    agg["symbols_with_trades"] = sum(1 for t in cell_trades.values() if t)
    return agg


def summarize_cells(cells: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Tiny helper to pick passers and the best by Sharpe from cell profiles."""
    passing = [k for k, v in cells.items() if v.get("passes")]
    ranked = sorted(
        [(k, v) for k, v in cells.items() if v.get("sharpe") is not None],
        key=lambda kv: kv[1]["sharpe"], reverse=True,
    )
    return {
        "passing": passing,
        "best_by_sharpe": (
            {"cell": ranked[0][0], "sharpe": ranked[0][1]["sharpe"]} if ranked else None
        ),
    }
