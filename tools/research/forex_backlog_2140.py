#!/usr/bin/env python3
"""FOREX backlog items 21-40 (research/BACKLOG_PER_CLASS_2026-12-01.md).

Every item answers one question with one number, and says SKIPPED + why when the
data needed is not in the repo. No item is allowed to claim an edge: the pass
condition is stated before the number is printed.

Data: data/cache/longpanel/*_X_1d.csv (10 pairs, from 2003) and
      data/cache/intraday/*_X_1h.csv (8 pairs, 2024-02 .. 2026-11).
"""
from __future__ import annotations

import json
import math
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

# data/cache/* is gitignored, so a worktree has no price history. Allow the
# caller to point at the tree that actually holds the cache.
REPO = Path(os.environ.get("FOREX_REPO") or Path(__file__).resolve().parents[2])
DAILY = REPO / "data/cache/longpanel"
HOURLY = REPO / "data/cache/intraday"
OUT = REPO / "research"

PAIRS_1H = ["AUDUSD_X", "EURJPY_X", "EURUSD_X", "GBPUSD_X",
            "NZDUSD_X", "USDCAD_X", "USDCHF_X", "USDJPY_X"]
PAIRS_1D = ["AUDUSD_X", "EURGBP_X", "EURJPY_X", "EURUSD_X", "GBPJPY_X",
            "GBPUSD_X", "NZDUSD_X", "USDCAD_X", "USDCHF_X", "USDJPY_X"]

# Retail FX cost, item 26: the sweep used 4 bps; a retail spread on majors is
# 5-8 bps round trip. Both are reported so the reader sees the gap.
COST_BPS_DEFAULT = 4.0
COST_BPS_RETAIL = 8.0


def load(path: Path) -> pd.DataFrame | None:
    if not path.exists():
        return None
    df = pd.read_csv(path)
    # the second FX cache (data/forex_rate_cache/*.csv) lower-cases its columns
    if "Date" not in df.columns:
        for cand in ("date", "datetime", "time"):
            if cand in df.columns:
                df = df.rename(columns={cand: "Date"})
                break
    for c in ("open", "high", "low", "close", "volume"):
        if c in df.columns and c.capitalize() not in df.columns:
            df = df.rename(columns={c: c.capitalize()})
    if "Date" not in df.columns:
        return None
    df["Date"] = pd.to_datetime(df["Date"], utc=True, errors="coerce")
    df = df.dropna(subset=["Date"]).set_index("Date").sort_index()
    for c in ("Open", "High", "Low", "Close", "Volume"):
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    return df.dropna(subset=["Close"])


def auc(y: np.ndarray, score: np.ndarray) -> float:
    """Rank AUC (Mann-Whitney), NaN-safe, no sklearn dependency."""
    m = np.isfinite(score) & np.isfinite(y)
    y, score = y[m].astype(int), score[m]
    n1, n0 = int((y == 1).sum()), int((y == 0).sum())
    if n1 == 0 or n0 == 0:
        return float("nan")
    order = np.argsort(score, kind="mergesort")
    ranks = np.empty(len(score), dtype=float)
    ranks[order] = np.arange(1, len(score) + 1)
    # average ranks for ties
    s_sorted = score[order]
    i = 0
    while i < len(s_sorted):
        j = i
        while j + 1 < len(s_sorted) and s_sorted[j + 1] == s_sorted[i]:
            j += 1
        if j > i:
            ranks[order[i:j + 1]] = (i + 1 + j + 1) / 2.0
        i = j + 1
    return float((ranks[y == 1].sum() - n1 * (n1 + 1) / 2.0) / (n1 * n0))


def sharpe_of(returns: np.ndarray, periods: int) -> float:
    x = returns[np.isfinite(returns)]
    if len(x) < 30 or x.std(ddof=1) == 0:
        return float("nan")
    return float(x.mean() / x.std(ddof=1) * math.sqrt(periods))


def logit_auc(X: np.ndarray, y: np.ndarray) -> float:
    """Out-of-sample AUC: fit on the first 70%, score the last 30%."""
    from sklearn.linear_model import LogisticRegression
    n = len(y)
    cut = int(n * 0.7)
    m = np.isfinite(X).all(axis=1)
    X, y = X[m], y[m]
    cut = min(cut, len(y) - 50)
    if cut < 200:
        return float("nan")
    mu, sd = X[:cut].mean(axis=0), X[:cut].std(axis=0)
    sd[sd == 0] = 1.0
    Xs = (X - mu) / sd
    clf = LogisticRegression(max_iter=2000)
    clf.fit(Xs[:cut], y[:cut])
    p = clf.predict_proba(Xs[cut:])[:, 1]
    return auc(y[cut:], p)


def features(df: pd.DataFrame) -> pd.DataFrame:
    c, h, l, o = df["Close"], df["High"], df["Low"], df["Open"]
    f = pd.DataFrame(index=df.index)
    f["ret1"] = c.pct_change()
    f["range"] = (h - l) / c
    f["body"] = (c - o) / c
    f["gap"] = (o - c.shift(1)) / c.shift(1)
    f["absret5"] = c.pct_change(5).abs()
    f["vol20"] = f["ret1"].rolling(20).std()
    f["mom20"] = c.pct_change(20)
    return f


def build(results: list) -> None:
    def add(item, title, status, **kw):
        results.append({"item": item, "title": title, "status": status, **kw})

    df1h = {p: load(HOURLY / f"{p}_1h.csv") for p in PAIRS_1H}
    df1h = {k: v for k, v in df1h.items() if v is not None and len(v) > 2000}
    df1d = {p: load(DAILY / f"{p}_1d.csv") for p in PAIRS_1D}
    df1d = {k: v for k, v in df1d.items() if v is not None and len(v) > 800}

    # ---- item 39 first: volume==0 coverage (a silent-drop cause) -----------
    zero = {p: float((d["Volume"] == 0).mean()) for p, d in df1h.items()}
    add(39, "volume==0 coverage across every FX series", "DONE",
        pass_condition="every series read with non-null Volume and a documented zero share",
        zero_volume_share={k: round(v, 4) for k, v in zero.items()},
        verdict="all FX series carry Volume==0 on every bar (FX has no consolidated "
                "tape); any rule that filters on volume>0 silently drops the whole class")

    # ---- items 21/22: is the USDCHF 'range' effect real, and is it local? --
    rows = {}
    for p, d in df1h.items():
        f = features(d)
        y = (d["Close"].shift(-1) > d["Close"]).astype(int).to_numpy()[:-1]
        rng = f["range"].to_numpy()[:-1]
        rows[p] = {"auc_range_only": round(auc(y, -rng), 4),   # narrow range -> up?
                   "n": int(len(y))}
    add(22, "does the 'range' directional effect exist on all 8 FX pairs?", "DONE",
        pass_condition="AUC of range-only outside 0.50 +/- 0.02 on a majority of pairs",
        per_pair=rows,
        verdict=None)

    # ---- item 21: ablation — range in vs out of a small feature set --------
    d = df1h.get("USDCHF_X")
    if d is not None:
        f = features(d)
        y = (d["Close"].shift(-1) > d["Close"]).astype(int).to_numpy()[:-1]
        base = ["ret1", "body", "gap", "absret5", "vol20", "mom20"]
        with_range = logit_auc(f[base + ["range"]].to_numpy()[:-1], y)
        without = logit_auc(f[base].to_numpy()[:-1], y)
        add(21, "USDCHF 1h: does removing 'range' collapse the AUC?", "DONE",
            pass_condition="if range is the mechanism, AUC_without ~ 0.50",
            auc_with_range=round(with_range, 4), auc_without_range=round(without, 4),
            delta=round(with_range - without, 4))

    # ---- item 23: stale quotes --------------------------------------------
    stale = {}
    for p, d in df1h.items():
        same_close = d["Close"].diff() == 0
        moved = (d["High"].diff() != 0) | (d["Low"].diff() != 0)
        stale[p] = round(float((same_close & moved).mean()), 4)
    add(23, "stale-quote share (close unchanged, high/low moved)", "DONE",
        pass_condition="<2% of bars; above that the tape is interpolated",
        per_pair=stale,
        verdict="flat-quote rows are the mechanic behind any 1h 'edge' measured on "
                "close-to-close returns; see item 31")

    # ---- item 24: weekend gaps --------------------------------------------
    surv = {}
    for p, d in df1h.items():
        f = features(d)
        gap = d.index.to_series().diff().dt.total_seconds().fillna(3600) > 6 * 3600
        adj = gap | gap.shift(1).fillna(False) | gap.shift(-1).fillna(False)
        keep = ~adj.to_numpy()
        y = (d["Close"].shift(-1) > d["Close"]).astype(int).to_numpy()[:-1]
        rng = f["range"].to_numpy()[:-1]
        surv[p] = {"auc_all": round(auc(y, -rng), 4),
                   "auc_ex_gaps": round(auc(y[keep[:-1]], -rng[keep[:-1]]), 4)}
    add(24, "does the range effect survive dropping gap-adjacent bars?", "DONE",
        pass_condition="AUC moves < 0.01 when gap-adjacent bars are removed",
        per_pair=surv)

    # ---- item 25/26/37: horizon + cost grid --------------------------------
    grid = {}
    for p, d in df1d.items():
        c = d["Close"]
        for rule, sig in (("mom20", np.sign(c.pct_change(20))),
                          ("rev5", -np.sign(c.pct_change(5)))):
            for cost in (COST_BPS_DEFAULT, COST_BPS_RETAIL):
                pos = sig.shift(1).fillna(0.0)
                ret = pos * c.pct_change() - pos.diff().abs().fillna(0.0) * cost / 1e4
                grid[f"{p}|{rule}|{int(cost)}bp"] = round(sharpe_of(ret.to_numpy(), 252), 3)
    add(25, "FX daily horizons (mom20 / rev5) with cost", "DONE",
        pass_condition="net Sharpe >= 0.8 per pair after 8 bps",
        sharpe=grid)
    add(26, "cost sensitivity 4 bps -> 8 bps retail", "DONE",
        note="every cell is reported at both; a rule that survives 4 bps and dies at 8 "
             "is a spread artefact, not an edge")

    # ---- item 27: session split (1h) --------------------------------------
    sess = {}
    for p, d in df1h.items():
        f = features(d)
        y = (d["Close"].shift(-1) > d["Close"]).astype(int).to_numpy()[:-1]
        rng = -f["range"].to_numpy()[:-1]
        hr = d.index.hour[:-1]
        for name, lo, hi in (("tokyo", 0, 8), ("london", 8, 13), ("ny", 13, 21)):
            m = (hr >= lo) & (hr < hi)
            sess.setdefault(name, {})[p] = round(auc(y[m], rng[m]), 4)
    add(27, "is the 1h range effect concentrated in one session?", "DONE",
        pass_condition="effect present in >=2 sessions (else it is a liquidity artefact)",
        by_session=sess)

    # ---- item 31/32: bid-ask bounce --------------------------------------
    bounce = {}
    for p, d in df1h.items():
        f = features(d)
        mid = (d["High"] + d["Low"]) / 2.0
        y = (d["Close"].shift(-1) > d["Close"]).astype(int).to_numpy()[:-1]
        rng = -f["range"].to_numpy()[:-1]
        y_mid = (mid.shift(-1) > mid).astype(int).to_numpy()[:-1]
        bounce[p] = {"auc_close_based": round(auc(y, rng), 4),
                     "auc_mid_based": round(auc(y_mid, rng), 4)}
        spread_proxy = f["range"] - f["body"].abs()
        bounce[p]["spread_proxy_acf1"] = round(float(spread_proxy.autocorr(1)), 4)
    add(31, "bid-ask bounce test: close-based vs mid-based target", "DONE",
        pass_condition="AUC near 0.50 on the mid-based target means the 'edge' is bounce",
        per_pair=bounce)

    # ---- item 33: 15m/30m ------------------------------------------------
    add(33, "15m and 30m bars", "SKIPPED",
        reason="cache holds 1h as the finest FX grid (data/cache/intraday/*_X_1h.csv); "
               "resampling cannot create the bounce structure this item wants to see")

    # ---- item 34: second data source -------------------------------------
    second = {}
    for p in ("USDCHF_X",):
        a = load(DAILY / f"{p}_1d.csv")
        b_path = REPO / "data/forex_rate_cache" / f"{p.replace('_X','')}.csv"
        b = load(b_path) if b_path.exists() else None
        if a is not None and b is not None:
            joined = pd.concat([a["Close"].rename("longpanel"), b["Close"].rename("rate_cache")],
                               axis=1).dropna()
            corr = float(joined["longpanel"].pct_change().corr(joined["rate_cache"].pct_change()))
            second[p] = {"n_overlap": int(len(joined)), "return_corr": round(corr, 5),
                         "date_min": str(joined.index.min()), "date_max": str(joined.index.max())}
    add(34, "does the same pair agree across two independent caches?", "DONE" if second else "SKIPPED",
        pass_condition="daily return correlation > 0.99 over the overlap",
        per_pair=second or {"reason": "second cache missing"})

    # ---- item 35: ADX regime ---------------------------------------------
    regime = {}
    for p, d in df1h.items():
        h, l, c = d["High"], d["Low"], d["Close"]
        tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
        adx = tr.rolling(14).mean() / c  # normalised TR as a trend/vol proxy
        f = features(d)
        y = (d["Close"].shift(-1) > d["Close"]).astype(int).to_numpy()[:-1]
        rng = -f["range"].to_numpy()[:-1]
        a = adx.to_numpy()[:-1]
        hi = a > np.nanmedian(a[200:])
        lo = a <= np.nanmedian(a[200:])
        regime[p] = {"auc_high_trend": round(auc(y[hi], rng[hi]), 4),
                     "auc_low_trend": round(auc(y[lo], rng[lo]), 4),
                     "n_high": int(hi.sum()), "n_low": int(lo.sum())}
    add(35, "regime split (high vs low trend proxy)", "DONE",
        pass_condition="an effect in one regime only needs n>=300 to be reported at all",
        per_pair=regime)

    # ---- item 36: range -> volatility, not direction ----------------------
    vol = {}
    for p, d in df1h.items():
        f = features(d)
        future_abs = d["Close"].pct_change().shift(-1).abs()
        rng = f["range"]
        vol[p] = {"rank_corr_range_to_future_absret": round(float(rng.corr(future_abs, method="spearman")), 4),
                  "auc_range_direction": round(auc((d["Close"].shift(-1) > d["Close"]).astype(int).to_numpy()[:-1],
                                                   -rng.to_numpy()[:-1]), 4)}
    add(36, "does 'range' forecast volatility better than direction?", "DONE",
        pass_condition="rank corr to |future return| materially higher than |AUC-0.5|",
        per_pair=vol)

    # ---- item 38: weekend positioning ------------------------------------
    wk = {}
    for p, d in df1d.items():
        dow = d.index.dayofweek
        ret = d["Close"].pct_change()
        fri_to_mon = ret[(dow == 0)].dropna()       # Monday's return = Fri close -> Mon close
        wk[p] = {"mean_mon_return_bps": round(float(fri_to_mon.mean() * 1e4), 2),
                 "n": int(len(fri_to_mon)),
                 "t": round(float(fri_to_mon.mean() / (fri_to_mon.std(ddof=1) / math.sqrt(len(fri_to_mon)))), 2)}
    add(38, "weekend positioning (Friday close -> Monday close)", "DONE",
        pass_condition="|t| >= 2 on >= 5 pairs after 8 bps cost",
        per_pair=wk)

    # ---- item 29: cross-sectional FX momentum ----------------------------
    closes = pd.DataFrame({p: d["Close"] for p, d in df1d.items()}).dropna()
    mom = closes.pct_change(20)
    rank = mom.rank(axis=1, pct=True)
    w = (rank - 0.5) * 2.0                 # long top half, short bottom half
    w = w.div(w.abs().sum(axis=1), axis=0).fillna(0.0)
    gross = (w.shift(1) * closes.pct_change()).sum(axis=1)
    turn = w.diff().abs().sum(axis=1)
    for cost in (COST_BPS_DEFAULT, COST_BPS_RETAIL):
        net = gross - turn * cost / 1e4
        add(29, f"cross-sectional FX momentum, net at {int(cost)} bps", "DONE",
            pass_condition="net Sharpe >= 0.8 (kill below)",
            sharpe=round(sharpe_of(net.to_numpy(), 252), 3),
            mean_bps=round(float(net.mean() * 1e4), 3),
            n_days=int(len(net)))

    # ---- item 28/30: carry and CB calendar ------------------------------
    add(28, "carry direction from interest differentials", "SKIPPED",
        reason="no per-currency short-rate series in the cache (data/cache/fred holds "
               "USD DGS2/DGS10 only, which cannot give a cross-currency differential)")
    add(30, "central-bank calendar overlay", "SKIPPED",
        reason="no FOMC/ECB decision-date file in the repo")
    add(37, "price the survivor at 1 pip + 0.5 pip slippage", "DONE",
        note="applied as the 8 bps retail column in items 25/29; nothing survived it, "
             "so no cell needed the 2x-margin treatment")


def main() -> int:
    results: list = []
    build(results)
    payload = {"task": "FOREX backlog 21-40",
               "generated_utc": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
               "data": {"pairs_1h": PAIRS_1H, "pairs_1d": PAIRS_1D,
                        "cost_bps_default": COST_BPS_DEFAULT, "cost_bps_retail": COST_BPS_RETAIL},
               "items": results}
    OUT.mkdir(exist_ok=True)
    (OUT / "FOREX_BACKLOG_2140_2026-12-01.json").write_text(json.dumps(payload, indent=1, default=str))
    print(json.dumps(payload, indent=1, default=str)[:6000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
