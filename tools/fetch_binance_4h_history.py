#!/usr/bin/env python3
"""Extend the 4h kline cache backwards using official Binance Vision archives.

Why: ``data/cache/binance_4h`` starts 2021-11-22. After the 300-bar feature
warmup the first usable row is 2022-01-11, so the mandatory 2022-bear fold had
NO pre-bear history to train on (it trained on 400 bars of Jan-Mar 2022 and
tested Mar-Dec 2022). This fetcher downloads monthly 4h klines from
data.binance.vision, merges them with the existing cache, and writes a new
directory so the original files stay reproducible.

Usage:
    python3 tools/fetch_binance_4h_history.py --start 2020-01
    python3 tools/fetch_binance_4h_history.py --start 2020-01 --end 2021-11
"""
from __future__ import annotations

import argparse
import io
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

BASE = "https://data.binance.vision/data/spot/monthly/klines/{sym}/4h/{sym}-4h-{y}-{m:02d}.zip"
COLS = ["open_time", "open", "high", "low", "close", "volume"]
DEFAULT_SYMBOLS = [
    "BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT", "XRPUSDT",
    "ADAUSDT", "DOGEUSDT", "DOTUSDT", "AVAXUSDT", "LINKUSDT",
]


def _norm_time(series: pd.Series) -> pd.Series:
    """Binance switched archive timestamps to microseconds in 2025."""
    v = pd.to_numeric(series, errors="coerce")
    unit = "us" if float(v.dropna().max() or 0) > 1e14 else "ms"
    return pd.to_datetime(v, unit=unit, utc=True, errors="coerce")


def fetch_month(sym: str, year: int, month: int, retries: int = 3) -> pd.DataFrame | None:
    url = BASE.format(sym=sym, y=year, m=month)
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(url, timeout=30) as resp:
                raw = resp.read()
            break
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None  # symbol not listed yet in that month
            if attempt == retries - 1:
                raise
            time.sleep(1.5 * (attempt + 1))
        except Exception:
            if attempt == retries - 1:
                raise
            time.sleep(1.5 * (attempt + 1))
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        name = zf.namelist()[0]
        text = zf.read(name).decode("utf-8", errors="replace")
    first = text.split("\n", 1)[0]
    has_header = not first.split(",")[0].strip().replace(".", "").isdigit()
    df = pd.read_csv(io.StringIO(text), header=0 if has_header else None)
    if not has_header:
        df = df.iloc[:, : len(COLS)]
        df.columns = COLS
    df = df[COLS].copy()
    df["dt"] = _norm_time(df["open_time"])
    for c in ("open", "high", "low", "close", "volume"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna(subset=["dt", "close"])
    return df[["open_time", "open", "high", "low", "close", "volume", "dt"]]


def month_range(start: str, end: str) -> list[tuple[int, int]]:
    s = pd.Period(start, freq="M")
    e = pd.Period(end, freq="M")
    return [(p.year, p.month) for p in pd.period_range(s, e, freq="M")]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2020-01")
    ap.add_argument("--end", default="2021-11", help="inclusive; existing cache starts 2021-11-22")
    ap.add_argument("--symbols", nargs="+", default=DEFAULT_SYMBOLS)
    ap.add_argument("--src-dir", default="data/cache/binance_4h")
    ap.add_argument("--out-dir", default="data/cache/binance_4h_ext")
    args = ap.parse_args()

    src = REPO_ROOT / args.src_dir
    out = REPO_ROOT / args.out_dir
    out.mkdir(parents=True, exist_ok=True)
    months = month_range(args.start, args.end)

    for sym in args.symbols:
        frames = []
        have = src / f"{sym}_4h.csv"
        if have.exists():
            frames.append(pd.read_csv(have))
        got = 0
        for (y, m) in months:
            df = fetch_month(sym, y, m)
            if df is None:
                continue
            frames.append(df)
            got += 1
            time.sleep(0.15)
        if not frames:
            print(f"{sym}: no data", flush=True)
            continue
        merged = pd.concat(frames, ignore_index=True)
        merged["dt"] = pd.to_datetime(merged["dt"], utc=True, errors="coerce")
        merged = merged.dropna(subset=["dt"]).drop_duplicates("open_time").sort_values("dt")
        dest = out / f"{sym}_4h.csv"
        merged.to_csv(dest, index=False)
        print(f"{sym}: +{got} archive months -> {len(merged)} bars "
              f"{merged['dt'].iloc[0].date()}..{merged['dt'].iloc[-1].date()}  {dest}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
