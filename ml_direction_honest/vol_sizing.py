#!/usr/bin/env python3
"""Volatility / magnitude model for POSITION SIZING.

Direction has no edge after costs at these horizons (see README.md). Sizing is
not an alpha model: it asks whether forward realized volatility is predictable
enough to scale exposure so that *risk* is stable, which changes drawdowns even
when expected return is zero.

Target: forward realized variation over the next 6 bars (4h),
``y = sqrt(sum_{i=1..6} r_{t+i}^2) * 1e4`` in bps. Strictly future, so it is a
label only — features at bar t never use it.

Baselines (both point-in-time, no fitting):
  * trailing_vol: 20-bar daily-equivalent realized vol * sqrt(6)
  * constant: training median of y (expanding window)

Sizing rule evaluated out of sample:
  w_t = clip(target/pred_t, 0.25, 2.0), mean-normalised to 1
  target = expanding training median of pred

Run: /usr/bin/python3 ml_direction_honest/vol_sizing.py [--symbols ...]
Writes ml_direction_honest/artifacts/vol_sizing_<UTC>.{json,md}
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
from scipy import stats as sp_stats
from sklearn.ensemble import HistGradientBoostingRegressor

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from crypto_ml_edge.features.engine import WARMUP_BARS
from ml_direction_honest.data import load_all_symbols
from ml_direction_honest.features import build_all_features

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s | %(levelname)s | %(message)s",
                    datefmt="%H:%M:%S")
logger = logging.getLogger("vol_sizing")

HORIZON = 6          # bars held / horizon of the vol target
MIN_TRAIN = 1500     # bars before the first out-of-sample prediction
STEP = 400           # refit cadence
W_MIN, W_MAX = 0.25, 2.0


def forward_realized_vol_bps(close: pd.Series, h: int = HORIZON) -> pd.Series:
    r = np.log(close).diff()
    return np.sqrt(r.pow(2).rolling(h).sum().shift(-h)) * 1e4


def atr_bps(high: pd.Series, low: pd.Series, close: pd.Series, n: int = 14) -> pd.Series:
    prev = close.shift(1)
    tr = pd.concat([high - low, (high - prev).abs(), (low - prev).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean() / close * 1e4


def walk_forward(sym: str, X: pd.DataFrame, y: pd.Series, trail: pd.Series,
                 fwd1: pd.Series) -> pd.DataFrame | None:
    """Expanding-window OOS predictions of forward realized vol."""
    parts = []
    start = MIN_TRAIN
    n = len(X)
    while start < n - 1:
        stop = min(start + STEP, n)
        Xtr = X.iloc[:start]
        ytr = y.iloc[:start]
        mask_tr = ytr.notna()
        if mask_tr.sum() < MIN_TRAIN * 0.8:
            start = stop
            continue
        model = HistGradientBoostingRegressor(
            max_depth=3, max_iter=150, learning_rate=0.05,
            l2_regularization=1.0, random_state=42,
        )
        model.fit(Xtr[mask_tr].to_numpy(dtype=np.float32), ytr[mask_tr].to_numpy())
        pred = model.predict(X.iloc[start:stop].to_numpy(dtype=np.float32))
        out = pd.DataFrame({
            "pred": pred,
            "y": y.iloc[start:stop].to_numpy(),
            "trail": trail.iloc[start:stop].to_numpy(),
            "const": float(ytr[mask_tr].median()),
            "fwd1": fwd1.iloc[start:stop].to_numpy(),
        }, index=X.index[start:stop])
        parts.append(out)
        start = stop
    if not parts:
        return None
    oos = pd.concat(parts)
    oos["symbol"] = sym
    return oos.dropna(subset=["y", "pred", "fwd1"])


def _max_dd(rets: np.ndarray) -> float:
    eq = np.cumprod(1.0 + rets)
    peak = np.maximum.accumulate(eq)
    return float((eq / peak - 1.0).min())


def sizing_effect(oos: pd.DataFrame) -> dict:
    """Apply w = clip(target/pred) to a long-only exposure, compare to w = 1."""
    target = float(np.median(oos["pred"]))
    w = np.clip(target / np.clip(oos["pred"].to_numpy(), 1.0, None), W_MIN, W_MAX)
    w = w / w.mean()
    r = oos["fwd1"].to_numpy()
    scaled = w * r
    # vol-of-vol: dispersion of rolling realized vol over the OOS path
    def vol_of_vol(x: np.ndarray) -> float:
        s = pd.Series(x)
        rv = s.rolling(60).std() * np.sqrt(2190) * 100
        return float(rv.std()) if rv.notna().sum() > 10 else float("nan")
    return {
        "n_bars": int(len(oos)),
        "mean_weight": float(w.mean()),
        "weight_p10": float(np.percentile(w, 10)),
        "weight_p90": float(np.percentile(w, 90)),
        # percent annualized (0.6 raw fraction -> 60.0)
        "ann_vol_pct_unscaled": float(np.std(r, ddof=1) * np.sqrt(2190) * 100),
        "ann_vol_pct_scaled": float(np.std(scaled, ddof=1) * np.sqrt(2190) * 100),
        "vol_of_vol_unscaled": vol_of_vol(r),
        "vol_of_vol_scaled": vol_of_vol(scaled),
        "max_dd_unscaled": _max_dd(r),
        "max_dd_scaled": _max_dd(scaled),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default="data/cache/binance_4h_ext")
    ap.add_argument("--funding-dir", default="data/cache/funding")
    ap.add_argument("--symbols", nargs="+",
                    default=["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT", "XRPUSDT",
                             "ADAUSDT", "DOGEUSDT", "DOTUSDT", "AVAXUSDT", "LINKUSDT"])
    ap.add_argument("--out", default="ml_direction_honest/artifacts")
    args = ap.parse_args()

    t0 = time.time()
    data_dir = Path(args.data_dir)
    if not data_dir.is_absolute():
        data_dir = REPO_ROOT / data_dir
    funding_dir = Path(args.funding_dir)
    if not funding_dir.is_absolute():
        funding_dir = REPO_ROOT / funding_dir

    ohlcv, funding, _ = load_all_symbols(data_dir, args.symbols, funding_dir)
    if not ohlcv:
        logger.error("no symbols loaded from %s", data_dir)
        return 1
    btc_close = ohlcv["BTCUSDT"]["close"] if "BTCUSDT" in ohlcv else None

    per_symbol, parts = {}, []
    for sym in args.symbols:
        if sym not in ohlcv:
            continue
        o = ohlcv[sym]
        X = build_all_features(o, funding.get(sym), btc_close).iloc[WARMUP_BARS:]
        y = forward_realized_vol_bps(o["close"]).reindex(X.index)
        lr = np.log(o["close"]).diff()
        trail = (lr.rolling(20).std() * np.sqrt(HORIZON) * 1e4).reindex(X.index)
        fwd1 = (o["close"].pct_change().shift(-1)).reindex(X.index)
        oos = walk_forward(sym, X, y, trail, fwd1)
        if oos is None or len(oos) < 500:
            logger.warning("%s: not enough OOS rows", sym)
            continue
        parts.append(oos)
        eff = sizing_effect(oos)
        eff["spearman_ic"] = float(sp_stats.spearmanr(oos["pred"], oos["y"]).statistic)
        eff["r2"] = float(1 - np.sum((oos["y"] - oos["pred"]) ** 2)
                          / np.sum((oos["y"] - oos["y"].mean()) ** 2))
        per_symbol[sym] = eff
        logger.info("%s OOS=%d IC=%.3f R2=%.3f vol %.1f->%.1f bp DD %.1f%%->%.1f%%",
                    sym, len(oos), eff["spearman_ic"], eff["r2"],
                    eff["ann_vol_pct_unscaled"], eff["ann_vol_pct_scaled"],
                    eff["max_dd_unscaled"] * 100, eff["max_dd_scaled"] * 100)

    if not parts:
        logger.error("no symbol produced OOS rows")
        return 1

    pooled = pd.concat(parts, ignore_index=True)
    yt, yp = pooled["y"].to_numpy(), pooled["pred"].to_numpy()
    mae_model = float(np.mean(np.abs(yt - yp)))
    mae_const = float(np.mean(np.abs(yt - pooled["const"].to_numpy())))
    mae_trail = float(np.mean(np.abs(yt - pooled["trail"].to_numpy())))
    ic = float(sp_stats.spearmanr(yp, yt).statistic)
    r2 = float(1 - np.sum((yt - yp) ** 2) / np.sum((yt - yt.mean()) ** 2))

    # quintile monotonicity: does higher predicted vol mean higher realized vol?
    q = pd.qcut(pooled["pred"], 5, labels=False, duplicates="drop")
    quint = {int(k): float(v) for k, v in pooled.groupby(q)["y"].mean().items()}
    mono = all(quint[k] <= quint[k + 1] * 1.001 for k in sorted(quint)[:-1])

    # Pooled sizing effect = mean of per-symbol effects (concatenating symbols
    # into one equity path would not be an account).
    pooled_eff = {k: float(np.nanmean([e[k] for e in per_symbol.values()]))
                  for k in per_symbol[next(iter(per_symbol))]
                  if isinstance(per_symbol[next(iter(per_symbol))][k], (int, float))
                  and not isinstance(per_symbol[next(iter(per_symbol))][k], bool)}
    pooled_eff["n_bars"] = int(len(pooled))
    verdict = "VOL_FORECAST_USABLE" if (r2 > 0.0 and ic > 0.05 and mono) else "VOL_FORECAST_WEAK"

    result = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "schema_version": "1.0",
        "purpose": "risk sizing only — no directional claim",
        "config": {"horizon_bars": HORIZON, "min_train": MIN_TRAIN, "refit_step": STEP,
                   "weight_bounds": [W_MIN, W_MAX], "symbols": list(per_symbol),
                   "data_dir": str(data_dir)},
        "verdict": verdict,
        "pooled": {
            "n": int(len(pooled)),
            "mae_model_bps": mae_model, "mae_constant_bps": mae_const,
            "mae_trailing_bps": mae_trail,
            "beats_constant": bool(mae_model < mae_const),
            "beats_trailing": bool(mae_model < mae_trail),
            "r2": r2, "spearman_ic": ic, "quintile_mean_realized_bps": quint,
            "quintile_monotone": bool(mono),
        },
        "sizing_effect_pooled": pooled_eff,
        "per_symbol": per_symbol,
        "caveats": [
            "Overlapping bars: fwd1 is a 1-bar forward return, so equity paths overlap "
            "the 6-bar vol horizon; drawdowns are indicative, not an account.",
            "No transaction-cost model: sizes change every bar and the cost of "
            "rebalancing a 0.25x-2x weight is not charged. Treat vol numbers as gross.",
            "Vol is far more predictable than direction; this does NOT imply an edge.",
        ],
    }

    out_dir = REPO_ROOT / args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    (out_dir / f"vol_sizing_{ts}.json").write_text(json.dumps(result, indent=2))
    (out_dir / "vol_sizing_latest.json").write_text(json.dumps(result, indent=2))

    md = [f"# Volatility sizing model — {ts}", "",
          f"**Verdict:** {verdict}", "",
          f"- OOS rows: {len(pooled):,} across {len(per_symbol)} symbols",
          f"- MAE model {mae_model:.1f}bp vs constant {mae_const:.1f}bp vs trailing {mae_trail:.1f}bp",
          f"- R² {r2:.4f}, Spearman IC {ic:.3f}, quintiles monotone: {mono}",
          f"- Realized vol per predicted quintile (bp): {quint}",
          f"- Vol-targeting: ann vol {pooled_eff['ann_vol_pct_unscaled']:.0f}% -> "
          f"{pooled_eff['ann_vol_pct_scaled']:.0f}%, max DD "
          f"{pooled_eff['max_dd_unscaled']*100:.1f}% -> {pooled_eff['max_dd_scaled']*100:.1f}%",
          "", "Per symbol:", ""]
    for sym, e in per_symbol.items():
        md.append(f"- {sym}: IC {e['spearman_ic']:.3f}, R² {e['r2']:.3f}, "
                  f"vol {e['ann_vol_pct_unscaled']:.0f}%->{e['ann_vol_pct_scaled']:.0f}%, "
                  f"DD {e['max_dd_unscaled']*100:.1f}%->{e['max_dd_scaled']*100:.1f}%")
    md += ["", "Sizing is risk control; it makes no directional claim."]
    (out_dir / f"vol_sizing_{ts}.md").write_text("\n".join(md) + "\n")
    (out_dir / "vol_sizing_latest.md").write_text("\n".join(md) + "\n")

    logger.info("pooled: MAE %.1f vs const %.1f vs trail %.1f | R2 %.3f IC %.3f mono=%s",
                mae_model, mae_const, mae_trail, r2, ic, mono)
    logger.info("done in %.1fs -> %s", time.time() - t0, out_dir / f"vol_sizing_{ts}.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
