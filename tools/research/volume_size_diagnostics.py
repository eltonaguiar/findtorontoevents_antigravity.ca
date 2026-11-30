#!/usr/bin/env python3
"""Does volume or size explain the predictability? Pre-registered diagnostic.

For one (symbol, bar, horizon): fit the same walk-forward model, keep only
non-overlapping test rows, then split those rows by
  - volume tercile (thresholds from the *training* window), and
  - market-cap quintile (shares outstanding x close, point-in-time),
and report AUC inside each bucket with a permutation null *conditional on the fitted
model* (permute the bucket's test labels, 500 reps). A bucket "has an edge" only if its
AUC clears its own permuted null — being higher than another bucket is not evidence.

Run: /usr/bin/python3 tools/research/volume_size_diagnostics.py --symbol PYPL --horizon 3
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools/research"))
import predictability_matrix as pm  # noqa: E402
from validate_winner import folds_arrays, mk  # noqa: E402

SHARES = REPO_ROOT / "data/cache/fundamentals_shares_v2"


def perm_p(pred: np.ndarray, y: np.ndarray, reps: int = 500, seed: int = 11) -> tuple[float, float]:
    if len(np.unique(y)) < 2:
        return float("nan"), float("nan")
    obs = roc_auc_score(y, pred)
    rng = np.random.default_rng(seed)
    null = np.array([roc_auc_score(rng.permutation(y), pred) for _ in range(reps)])
    return float(obs), float((null >= obs).mean())


def load_shares(symbol: str) -> pd.Series | None:
    f = SHARES / f"{symbol}.csv"
    if not f.exists():
        return None
    df = pd.read_csv(f)
    if not {"end_date", "value"} <= set(df.columns):
        return None
    df["end_date"] = pd.to_datetime(df["end_date"], utc=True, errors="coerce")
    s = (df.dropna(subset=["end_date", "value"])
           .drop_duplicates("end_date")
           .set_index("end_date")["value"].sort_index())
    return s if len(s) else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbol", default="PYPL")
    ap.add_argument("--bar", default="1d", choices=["1d", "1h"])
    ap.add_argument("--horizon", type=int, default=3)
    a = ap.parse_args()

    path = (pm.STOCK if (pm.STOCK / f"{a.symbol}_1d.csv").exists()
            else pm.ETF) / f"{a.symbol}_1d.csv"
    df = pm.read_ohlcv(path)
    X = pm.features(df)
    fwd = np.log(df["close"].shift(-a.horizon) / df["close"])
    y = (fwd > 0).astype(float)
    y[fwd.isna()] = np.nan
    d = X.copy()
    d["y"] = y
    d["fwd"] = fwd
    d["volume"] = df["volume"].reindex(d.index)
    d["close"] = df["close"].reindex(d.index)
    d = d.dropna(subset=[c for c in d.columns if c not in ("volume",)])

    Xv, yv, fv, spec = folds_arrays(d, a.horizon, a.horizon)   # non-overlapping stride
    P, T, R, V, C, IDX = [], [], [], [], [], []
    for tr0, tr1, idx in spec:
        m = mk().fit(Xv[tr0:tr1], yv[tr0:tr1])
        P.append(m.predict_proba(Xv[idx])[:, 1])
        T.append(yv[idx]); R.append(fv[idx])
        V.append(d["volume"].to_numpy(float)[idx])
        C.append(d["close"].to_numpy(float)[idx])
        IDX.append(d.index.to_numpy()[idx])
    P = np.concatenate(P); T = np.concatenate(T); V = np.concatenate(V); C = np.concatenate(C)
    idx_all = np.concatenate(IDX)

    # volume terciles from the training half only
    tr_vol = d["volume"].to_numpy(float)[: int(len(d) * 0.55)]
    q1, q2 = np.nanpercentile(tr_vol, [33.3, 66.7])
    vol_bucket = np.where(V <= q1, "low", np.where(V <= q2, "mid", "high"))

    out = {"task": "VOLUME_SIZE_DIAGNOSTICS", "symbol": a.symbol,
           "bar": a.bar, "horizon_bars": a.horizon,
           "generated_utc": datetime.now(timezone.utc).isoformat(),
           "n_test_nonoverlap": int(len(T)),
           "volume_thresholds_from_train": [float(q1), float(q2)],
           "volume_terciles": {}, "market_cap_quintiles": {}}
    for b in ("low", "mid", "high"):
        sel = vol_bucket == b
        auc, p = perm_p(P[sel], T[sel])
        out["volume_terciles"][b] = {"n": int(sel.sum()), "auc": round(auc, 4),
                                     "base_rate": round(float(T[sel].mean()), 4),
                                     "p_value_perm": p}

    sh = load_shares(a.symbol)
    if sh is None:
        out["market_cap_quintiles"] = {"status": "no shares history for this ticker"}
    else:
        mc = []
        for ts, px in zip(pd.DatetimeIndex(idx_all), C):
            pos = sh.index.searchsorted(ts) - 1
            mc.append(float(sh.iloc[pos]) * px if pos >= 0 else np.nan)
        mc = np.array(mc)
        ok = np.isfinite(mc)
        if ok.sum() < 100:
            out["market_cap_quintiles"] = {"status": f"only {int(ok.sum())} rows with mcap"}
        else:
            edges = np.nanpercentile(mc[ok], [20, 40, 60, 80])
            lab = np.digitize(mc, edges)
            for q in range(5):
                sel = ok & (lab == q)
                auc, p = perm_p(P[sel], T[sel])
                out["market_cap_quintiles"][f"q{q + 1}"] = {
                    "n": int(sel.sum()), "auc": round(auc, 4),
                    "base_rate": round(float(T[sel].mean()), 4),
                    "mcap_median": float(np.nanmedian(mc[sel])) if sel.any() else None,
                    "p_value_perm": p}

    p = REPO_ROOT / f"research/VOLUME_SIZE_{a.symbol}_h{a.horizon}_2026-11-30.json"
    p.write_text(json.dumps(out, indent=2, default=str))
    print(json.dumps(out, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
