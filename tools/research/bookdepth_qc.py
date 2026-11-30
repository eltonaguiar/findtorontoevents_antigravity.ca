#!/usr/bin/env python3
"""Band-freeze audit for the Binance Vision bookDepth archives.

Motivation: binance-public-data issue #496 reports the inner ask bands (+1 %, +2 %, +0.2 %)
froze on 2026-09-03 and stayed frozen afterwards, on every USD-M symbol. Our entire sample
is 2026-09 onward, so any band used for an imbalance test must first be proven to move.

For each symbol/day/band we count DISTINCT values across that day's snapshots (~2 880). A band
that emits the same number for a whole day is frozen for that day. Also reports the median
distinct count so a partially-frozen band is visible.

Writes research/BOOKDEPTH_QC_2026-11-30.json
"""
from __future__ import annotations

import glob
import json
from pathlib import Path

import pandas as pd

SYMS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT", "DOGEUSDT"]
BANDS = [-5.0, -4.0, -3.0, -2.0, -1.0, 1.0, 2.0, 3.0, 4.0, 5.0]
MIN_DISTINCT = 500


def main() -> int:
    out = {}
    for sym in SYMS:
        rows = []
        for f in sorted(glob.glob(f"data/cache/binance_flow/bookDepth/{sym}/*.csv")):
            d = pd.read_csv(f)
            d["band"] = d["percentage"].astype(float).round(2)
            d = d[d["band"].isin(BANDS)]
            day = Path(f).stem.split("-bookDepth-")[-1]
            counts = d.groupby("band")["notional"].nunique()
            rows.append({"day": day, **{f"b{b:g}": int(counts.get(b, -1)) for b in BANDS},
                         "snapshots": int(d["timestamp"].nunique())})
        df = pd.DataFrame(rows).sort_values("day")
        if df.empty:
            out[sym] = {"error": "no files"}
            continue
        med = {f"b{b:g}": float(df[f"b{b:g}"].median()) for b in BANDS}
        frozen_days = {f"b{b:g}": int((df[f"b{b:g}"] < MIN_DISTINCT).sum()) for b in BANDS}
        clean = df[[f"b{b:g}" for b in BANDS]].min(axis=1) >= MIN_DISTINCT
        out[sym] = {
            "files": int(len(df)), "days": [str(df["day"].iloc[0]), str(df["day"].iloc[-1])],
            "snapshots_per_day_median": float(df["snapshots"].median()),
            "median_distinct_values_per_band": med,
            "days_band_frozen": frozen_days,
            "fully_clean_days": int(clean.sum()),
            "fully_clean_day_list": df.loc[clean, "day"].tolist(),
        }
        first_bad = df.loc[df[[f"b{b:g}" for b in BANDS]].min(axis=1) < MIN_DISTINCT, "day"]
        out[sym]["first_dirty_day"] = str(first_bad.iloc[0]) if len(first_bad) else None
        print(sym, "median distinct:", {k: int(v) for k, v in med.items()},
              "frozen-day counts:", frozen_days, "clean days:", int(clean.sum()), "/", len(df))
    with open("research/BOOKDEPTH_QC_2026-11-30.json", "w") as fh:
        json.dump(out, fh, indent=1)
    print("wrote research/BOOKDEPTH_QC_2026-11-30.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
