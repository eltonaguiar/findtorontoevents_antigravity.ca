"""Vol-target position sizing for the paper book.

Everything this repo's ML work has demonstrated out of sample is that forward
realized *volatility* is predictable (R² ≈ 0.31, Spearman IC ≈ 0.62) while 4h/1d
*direction* is not (AUC ≈ 0.50 after costs). So the model is used for sizing and
never for picking: `portfolio_manager._try_open_position` multiplies a pick's
notional by the multiplier returned here. Selection, direction, TP and SL are
untouched.

Rule — identical to `tools/research/vol_target_overlay.py`, the version that was
measured: causal HAR OLS on daily bars predicting next-day |return|, weight
= clip(median_forecast / forecast, W_MIN, W_MAX), decided from data through the
prior close. Because the target is the expanding median forecast, average exposure
is ≈ 1 — this is vol targeting, not de-risking.

Safety: any missing, short or stale history returns W_NEUTRAL (1.0). A missing
forecast must never look like a risk signal.

Kill switch: `PAPER_VOL_TARGET=0` disables the overlay entirely.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = REPO_ROOT / "data" / "cache"

# Asymmetric bound kept tighter than alpha_engine.vol_target_overlay (0.25/2.0) —
# the paper book holds 10 names at 2% risk each, so a 2x name would dominate it.
W_MIN = 0.5
W_MAX = 1.5
W_NEUTRAL = 1.0
MIN_BARS = 120

_SERIES_CACHE: dict[str, pd.Series | None] = {}


def _csv_to_daily(path: Path) -> pd.Series | None:
    """Read any of the repo's cached OHLC files and return a daily close series."""
    try:
        d = pd.read_csv(path)
    except (OSError, ValueError, pd.errors.ParserError):
        return None
    cols = {str(c).lower(): c for c in d.columns}
    close_col = cols.get("close")
    if close_col is None:
        return None
    date_col = None
    for candidate in ("date", "dt", "open_time", "timestamp", "datetime"):
        if candidate in cols:
            date_col = cols[candidate]
            break
    if date_col is None:
        return None

    close = pd.to_numeric(d[close_col], errors="coerce")
    raw = d[date_col]
    if pd.api.types.is_numeric_dtype(raw):
        # binance `open_time` epoch: microseconds for spot, milliseconds otherwise.
        nums = pd.to_numeric(raw, errors="coerce")
        unit = "us" if float(nums.dropna().iloc[0]) > 1e14 else "ms"
        idx = pd.to_datetime(nums, unit=unit, utc=True, errors="coerce")
    else:
        idx = pd.to_datetime(raw, utc=True, errors="coerce")

    s = pd.Series(close.to_numpy(), index=idx)
    s = s[~s.index.isna()].dropna()
    if s.empty:
        return None
    # Intraday caches (4h/1h) are collapsed to the last close of each UTC day.
    return s.sort_index().resample("1D").last().dropna()


def _candidate_paths(symbol: str) -> list[Path]:
    sym = str(symbol).strip()
    base = sym[:-4] if sym.upper().endswith("USDT") else sym
    paths = [
        CACHE_DIR / "binance_1d" / f"{sym}_1d.csv",
        CACHE_DIR / "asset_class_review" / f"{base}-USD_5y.csv",
        CACHE_DIR / "longpanel" / f"{base}-USD_1d.csv",
        CACHE_DIR / "binance_4h" / f"{sym}_4h.csv",
        CACHE_DIR / "binance_4h_ext" / f"{sym}_4h.csv",
        CACHE_DIR / "intraday" / f"{sym}_1h.csv",
        CACHE_DIR / "stock_long" / f"{sym}_1d.csv",
        CACHE_DIR / "etf_long" / f"{sym}_1d.csv",
        CACHE_DIR / "longpanel" / f"{sym}_1d.csv",
    ]
    if sym.upper().endswith("USDT"):
        paths.append(CACHE_DIR / "binance_flow" / "klines5m" / sym)
    return paths


def load_daily(symbol: str) -> pd.Series | None:
    """Daily close series for `symbol`, or None when no cache covers it."""
    key = str(symbol).upper()
    if key in _SERIES_CACHE:
        return _SERIES_CACHE[key]
    series = None
    for path in _candidate_paths(symbol):
        if path.is_dir():
            frames = []
            for f in sorted(path.glob("*.csv")):
                s = _csv_to_daily(f)
                if s is not None:
                    frames.append(s)
            if frames:
                merged = pd.concat(frames)
                series = merged[~merged.index.duplicated(keep="last")].sort_index()
                break
            continue
        if path.exists():
            series = _csv_to_daily(path)
            if series is not None and len(series) >= MIN_BARS:
                break
            series = None
    _SERIES_CACHE[key] = series
    return series


def har_weights(symbol: str, w_min: float = W_MIN, w_max: float = W_MAX) -> pd.DataFrame | None:
    """Causal HAR weight path for one symbol (indexed by decision date)."""
    px = load_daily(symbol)
    if px is None or len(px) < MIN_BARS:
        return None
    sys.path.insert(0, str(REPO_ROOT / "tools" / "research"))
    try:
        from vol_target_overlay import causal_har  # noqa: PLC0415
    except Exception:  # pragma: no cover - research tooling absent
        return None
    frame = causal_har(px, floor=w_min, cap=w_max)
    return frame if frame is not None and not frame.empty else None


def weight_at(frame: pd.DataFrame, as_of) -> dict | None:
    """Weight the model would have used on `as_of`, or None if too early.

    Row t's weight was decided from data through the close of t-1, so picking the
    last row at or before `as_of` is look-ahead free even for same-day entries.
    """
    if frame is None or frame.empty:
        return None
    ts = pd.Timestamp(as_of)
    if ts.tzinfo is None:
        ts = ts.tz_localize("UTC")
    pos = int(frame.index.searchsorted(ts, side="right")) - 1
    if pos < 20:
        return None
    row = frame.iloc[pos]
    mult = float(row["w"])
    if not np.isfinite(mult) or mult <= 0:
        return None
    return {
        "multiplier": round(float(np.clip(mult, W_MIN, W_MAX)), 4),
        "decision_date": str(frame.index[pos].date()),
        "predicted_abs_ret_bps": round(float(row["pred"]) * 1e4, 2),
        "target_abs_ret_bps": round(float(row["target"]) * 1e4, 2),
    }


def size_multiplier_detail(symbol: str, as_of) -> dict:
    """Multiplier plus the evidence behind it, for logging and audit."""
    if os.environ.get("PAPER_VOL_TARGET", "1").strip() in {"0", "false", "False", ""}:
        return {"multiplier": W_NEUTRAL, "applied": False, "reason": "disabled"}
    frame = har_weights(symbol)
    if frame is None:
        return {"multiplier": W_NEUTRAL, "applied": False, "reason": "no price history"}
    hit = weight_at(frame, as_of)
    if hit is None:
        return {"multiplier": W_NEUTRAL, "applied": False, "reason": "insufficient prior history"}
    return dict(hit, applied=True, reason="har")


def size_multiplier(symbol: str, as_of) -> float:
    """Clip(median forecast / forecast, W_MIN, W_MAX); 1.0 when unknown."""
    return size_multiplier_detail(symbol, as_of)["multiplier"]
