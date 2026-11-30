#!/usr/bin/env python3
"""Live volatility forecast + sizing overlay on real picks.

Fits the same HistGradientBoosting regressor as `vol_sizing.py`, but instead of
walk-forward scoring it trains on *all* rows up to the last complete bar and
predicts forward 6-bar realized vol for the current bar. That forecast feeds
`alpha_engine.vol_target_overlay`, which scales real pick notionals.

This is the bridge from the research harness to production sizing. It makes no
directional claim: direction at 4h has no edge after costs (see README.md).

Run:
  /usr/bin/python3 ml_direction_honest/vol_forecast_live.py \
      --picks audit_dashboard/data/dashboard_data.json \
      --portfolio-value 10000
Writes ml_direction_honest/artifacts/vol_forecast_live.{json,md}
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from crypto_ml_edge.features.engine import WARMUP_BARS
from ml_direction_honest.data import load_all_symbols
from ml_direction_honest.features import build_all_features
from ml_direction_honest.vol_sizing import HORIZON, forward_realized_vol_bps
from alpha_engine.vol_target_overlay import apply_to_picks, summarize

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s | %(levelname)s | %(message)s",
                    datefmt="%H:%M:%S")
logger = logging.getLogger("vol_forecast_live")

MIN_TRAIN = 1500


def forecast_symbol(sym: str, o: pd.DataFrame, funding: pd.DataFrame | None,
                    btc_close: pd.Series | None) -> dict:
    """Train on every labelled bar, predict forward vol at the last bar."""
    X = build_all_features(o, funding, btc_close).iloc[WARMUP_BARS:]
    y = forward_realized_vol_bps(o["close"], HORIZON).reindex(X.index)
    mask = y.notna()
    if int(mask.sum()) < MIN_TRAIN:
        return {"symbol": sym, "ok": False, "reason": f"only {int(mask.sum())} labelled bars"}

    model = HistGradientBoostingRegressor(
        max_depth=3, max_iter=150, learning_rate=0.05,
        l2_regularization=1.0, random_state=42,
    )
    model.fit(X[mask].to_numpy(dtype=np.float32), y[mask].to_numpy())

    # Predict the most recent feature row (all features known at that bar).
    last = X.iloc[[-1]]
    pred = float(model.predict(last.to_numpy(dtype=np.float32))[0])
    trailing = float((np.log(o["close"]).diff().rolling(20).std()
                      * np.sqrt(HORIZON) * 1e4).iloc[-1])
    return {
        "symbol": sym,
        "ok": bool(np.isfinite(pred) and pred > 0),
        "forecast_bps": round(pred, 3),
        "trailing_bps": None if not np.isfinite(trailing) else round(trailing, 3),
        "train_bars": int(mask.sum()),
        "as_of": str(o.index[-1]),
        "last_close": float(o["close"].iloc[-1]),
    }


def load_picks(path: Path) -> tuple[list[dict], str]:
    d = json.loads(path.read_text())
    picks = d.get("picks", {})
    if isinstance(picks, dict):
        for key in ("active", "smart_picks", "active_raw"):
            if isinstance(picks.get(key), list) and picks[key]:
                return picks[key], key
    if isinstance(picks, list):
        return picks, "picks"
    return [], "none"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default="data/cache/binance_4h_ext")
    ap.add_argument("--funding-dir", default="data/cache/funding")
    ap.add_argument("--picks", default="audit_dashboard/data/dashboard_data.json")
    ap.add_argument("--portfolio-value", type=float, default=10000.0)
    ap.add_argument("--target-vol-bps", type=float, default=None,
                    help="default: median forecast across symbols")
    ap.add_argument("--symbols", nargs="+",
                    default=["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT", "XRPUSDT",
                             "ADAUSDT", "DOGEUSDT", "DOTUSDT", "AVAXUSDT", "LINKUSDT"])
    ap.add_argument("--out", default="ml_direction_honest/artifacts")
    args = ap.parse_args()

    t0 = time.time()
    data_dir = REPO_ROOT / args.data_dir
    funding_dir = REPO_ROOT / args.funding_dir
    ohlcv, funding, _ = load_all_symbols(data_dir, args.symbols, funding_dir)
    if not ohlcv:
        logger.error("no symbols loaded from %s", data_dir)
        return 1
    btc_close = ohlcv["BTCUSDT"]["close"] if "BTCUSDT" in ohlcv else None

    per_symbol, forecasts = {}, {}
    for sym in args.symbols:
        if sym not in ohlcv:
            continue
        r = forecast_symbol(sym, ohlcv[sym], funding.get(sym), btc_close)
        per_symbol[sym] = r
        if r.get("ok"):
            forecasts[sym] = r["forecast_bps"]
            logger.info("%s forecast %.1fbp (trailing %.1fbp) over %d train bars",
                        sym, r["forecast_bps"],
                        r["trailing_bps"] or float("nan"), r["train_bars"])
    if not forecasts:
        logger.error("no symbol produced a forecast")
        return 1

    target = args.target_vol_bps if args.target_vol_bps else float(np.median(list(forecasts.values())))

    picks_path = REPO_ROOT / args.picks
    picks, bucket = load_picks(picks_path) if picks_path.exists() else ([], "missing")
    crypto_picks = [p for p in picks
                    if str(p.get("asset_class", "")).upper() == "CRYPTO"
                    or str(p.get("symbol", "")).upper() in forecasts]
    overlaid = apply_to_picks(crypto_picks, forecasts, target, args.portfolio_value)

    result = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "schema_version": "1.0",
        "purpose": "vol-target sizing overlay — risk control only, no directional claim",
        "config": {
            "data_dir": str(args.data_dir),
            "horizon_bars": HORIZON,
            "min_train": MIN_TRAIN,
            "weight_bounds": [0.25, 2.0],
            "target_vol_bps": round(target, 3),
            "target_source": "arg" if args.target_vol_bps else "median_forecast",
            "portfolio_value": args.portfolio_value,
            "picks_path": str(args.picks),
        },
        "forecasts": per_symbol,
        "overlay_summary": summarize(overlaid),
        "picks_bucket": bucket,
        "overlaid_picks": [
            {
                "symbol": p.get("symbol"),
                "direction": p.get("direction"),
                "strategy": p.get("strategy"),
                "vol_overlay": p.get("vol_overlay"),
            }
            for p in overlaid
        ],
    }

    out_dir = REPO_ROOT / args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    for name in (f"vol_forecast_live_{ts}.json", "vol_forecast_live.json"):
        (out_dir / name).write_text(json.dumps(result, indent=2))

    s = result["overlay_summary"]
    md = [f"# Live vol forecast + sizing overlay — {ts}", "",
          f"- Target vol: {target:.1f}bp over {HORIZON} bars "
          f"({'explicit' if args.target_vol_bps else 'median forecast'})",
          f"- Picks bucket: `{bucket}`, crypto picks considered: {s['n_picks']}",
          f"- Coverage: {s['n_with_forecast']}/{s['n_picks']} "
          f"({s['coverage_pct']}%) have a forecast",
          f"- Multipliers: min {s['multiplier_min']}, mean {s['multiplier_mean']}, "
          f"max {s['multiplier_max']}",
          f"- Shrunk {s['n_shrunk']} / grown {s['n_grown']} / unchanged {s['n_unchanged']}",
          f"- Notional {s['notional_pre_sum']:,.2f} -> {s['notional_post_sum']:,.2f} "
          f"at portfolio ${args.portfolio_value:,.0f}", "",
          "Forecasts:", ""]
    for sym, r in per_symbol.items():
        if r.get("ok"):
            md.append(f"- {sym}: {r['forecast_bps']:.1f}bp "
                      f"(trailing {r['trailing_bps']:.1f}bp), {r['train_bars']} bars, "
                      f"as of {r['as_of'][:19]}")
        else:
            md.append(f"- {sym}: no forecast ({r.get('reason')})")
    md += ["", "Sizing is risk control. Direction at this horizon has no edge after costs."]
    for name in (f"vol_forecast_live_{ts}.md", "vol_forecast_live.md"):
        (out_dir / name).write_text("\n".join(md) + "\n")

    logger.info("overlay: %d picks, %d with forecast, multipliers %.2f-%.2f",
                s["n_picks"], s["n_with_forecast"],
                s["multiplier_min"] or float("nan"), s["multiplier_max"] or float("nan"))
    logger.info("done in %.1fs -> %s", time.time() - t0, out_dir / "vol_forecast_live.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
