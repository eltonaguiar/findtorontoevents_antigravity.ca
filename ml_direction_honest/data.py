"""
Data loader for binance_4h CSVs + optional funding.

Reads the 10 binance_4h pairs → normalized per-symbol OHLCV frame with a
common schema; parses ``dt`` as tz-aware UTC; drops duplicate/garbage rows;
asserts monotonic timestamps, no NaNs in OHLC, no gaps > 2 bars (reports gap
counts). Emits a small data manifest (symbol → rows, start, end).
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Dict, Optional

import numpy as np
import pandas as pd


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
BAR_SECONDS_4H = 4 * 3600
MAX_GAP_BARS = 2  # report gaps > 2 bars (flag, not hard-fail)


def load_binance_4h(csv_path: str | Path, symbol: str) -> pd.DataFrame:
    """Load a single binance_4h CSV into a clean OHLCV frame.

    Returns DataFrame indexed by tz-aware UTC DatetimeIndex with columns
    ``[open, high, low, close, volume]`` (float64).
    """
    df = pd.read_csv(csv_path)
    df.columns = [c.strip() for c in df.columns]

    # Parse dt column as tz-aware UTC
    if "dt" in df.columns:
        ts = pd.to_datetime(df["dt"], errors="coerce", utc=True)
    elif "open_time" in df.columns:
        # open_time is epoch ms
        ts = pd.to_datetime(df["open_time"], unit="ms", errors="coerce", utc=True)
    else:
        raise ValueError(f"{csv_path}: no dt/open_time column")

    # Build output using .values to avoid index alignment issues
    out = pd.DataFrame({
        "open": pd.to_numeric(df["open"], errors="coerce").values,
        "high": pd.to_numeric(df["high"], errors="coerce").values,
        "low": pd.to_numeric(df["low"], errors="coerce").values,
        "close": pd.to_numeric(df["close"], errors="coerce").values,
        "volume": pd.to_numeric(df["volume"], errors="coerce").values,
    }, index=ts)

    # Drop rows with NaT timestamp or NaN in OHLC (volume NaN ok → 0)
    out = out[~out.index.isna()]
    out["volume"] = out["volume"].fillna(0.0)
    out = out.dropna(subset=["open", "high", "low", "close"])

    # Drop garbage rows: close <= 0, high < low
    out = out[(out["close"] > 0) & (out["high"] >= out["low"]) & (out["open"] > 0)]

    # Dedup on index (keep last)
    out = out[~out.index.duplicated(keep="last")]

    # Sort ascending
    out = out.sort_index()

    return out


def check_monotonic_and_gaps(df: pd.DataFrame, symbol: str) -> dict:
    """Assert monotonic timestamps; report gaps > MAX_GAP_BARS."""
    idx = df.index
    info: dict = {"symbol": symbol, "rows": len(df)}
    if len(df) == 0:
        info["error"] = "empty"
        return info

    info["start"] = str(idx[0])
    info["end"] = str(idx[-1])

    # Monotonic check
    diffs = np.diff(idx.values).astype("timedelta64[s]").astype(np.int64)
    info["monotonic_increasing"] = bool(np.all(diffs > 0))

    # Gap analysis (4h = 14400s)
    expected = BAR_SECONDS_4H
    gap_bars = diffs // expected
    big_gaps = int(np.sum(gap_bars > MAX_GAP_BARS))
    info["n_gaps_gt_2bars"] = big_gaps
    if big_gaps > 0:
        info["max_gap_bars"] = int(gap_bars.max())

    # NaN check in OHLC
    ohlc_nan = int(out_nan_count := df[["open", "high", "low", "close"]].isna().sum().sum())
    info["ohlc_nan_count"] = ohlc_nan

    return info


def load_funding(csv_path: str | Path) -> pd.DataFrame:
    """Load a funding CSV into a frame with DatetimeIndex + ``funding_rate`` col."""
    df = pd.read_csv(csv_path)
    df.columns = [c.strip() for c in df.columns]
    if "datetime" in df.columns:
        ts = pd.to_datetime(df["datetime"], errors="coerce", utc=True)
    elif "timestamp" in df.columns:
        ts = pd.to_datetime(df["timestamp"], unit="ms", errors="coerce", utc=True)
    else:
        raise ValueError(f"{csv_path}: no datetime/timestamp column")

    rate_col = "fundingRate" if "fundingRate" in df.columns else "funding_rate"
    out = pd.DataFrame(index=ts)
    out["funding_rate"] = pd.to_numeric(df[rate_col], errors="coerce")
    out = out[~out.index.isna()].dropna(subset=["funding_rate"])
    out = out[~out.index.duplicated(keep="last")].sort_index()
    return out


def load_all_symbols(
    data_dir: str | Path,
    symbols: list[str],
    funding_dir: Optional[str | Path] = None,
) -> tuple[Dict[str, pd.DataFrame], Dict[str, Optional[pd.DataFrame]], dict]:
    """Load all symbol OHLCV + funding; return (ohlcv_dict, funding_dict, manifest)."""
    data_dir = Path(data_dir)
    ohlcv: Dict[str, pd.DataFrame] = {}
    funding: Dict[str, Optional[pd.DataFrame]] = {}
    manifest: dict = {"symbols": {}, "funding_present": {}}

    for sym in symbols:
        csv = data_dir / f"{sym}_4h.csv"
        if not csv.exists():
            manifest["symbols"][sym] = {"error": f"file not found: {csv}"}
            continue
        df = load_binance_4h(csv, sym)
        ohlcv[sym] = df
        manifest["symbols"][sym] = check_monotonic_and_gaps(df, sym)

        # Funding
        fpath = Path(funding_dir) / f"{sym}_funding.csv" if funding_dir else None
        if fpath and fpath.exists():
            try:
                funding[sym] = load_funding(fpath)
                manifest["funding_present"][sym] = True
            except Exception as exc:
                funding[sym] = None
                manifest["funding_present"][sym] = False
                manifest["symbols"][sym]["funding_error"] = str(exc)
        else:
            funding[sym] = None
            manifest["funding_present"][sym] = False

    return ohlcv, funding, manifest
