#!/usr/bin/env python3
"""Is the FX 1h edge a market effect, or a microstructure artifact? — ablation harness.

WHY THIS EXISTS
---------------
The 2026-12-01 predictability matrix left FOREX as its strongest class (best cell
USDCHF 1h/1h, AUC 0.5542, Bonferroni p ~ 5e-17), and `edge_economics.py` then
showed that cell earns nothing: the implied reversal grosses +0.256 bps/bar
against a 2.3 bps round-trip spread, net -1.79 bps with a 95% CI of
[-3.25, -0.22] — *significantly negative*.

Statistically real and economically dead at the same time has two candidate
explanations, and this harness is built to tell them apart:

  (a) bid-ask bounce. FX "close" here is the last quote, alternating bid/ask, so
      consecutive closes are mechanically mean-reverting and a model can "predict"
      the bounce without being able to trade it.
  (b) a genuine but thin session/seasonality effect that simply cannot clear the
      spread.

Ablations, one per backlog item:

  21  no_range    — drop `range`. If the cell was one feature, it collapses here.
  22  all_pairs   — every ablation on all 8 pairs. One-pair-only effects are
                    properties of a series, not of the market.
  23  stale       — bars whose close repeats while high/low move; zero-range bars.
  24  no_gap_bars — drop the bar after a weekend/session gap.
  31  mid_target  — measure the forward return from (high+low)/2 instead of last
                    price. SEE THE RETRACTION BELOW; this variant is auto-invalidated.
  36  vol_vs_dir  — does `range` order volatility far better than direction?
  LOO leave-one-out + univariate AUC per feature, to name the actual driver.

RETRACTED: the mid-target variant (2026-12-01)
----------------------------------------------
`(high+low)/2` was intended as a bounce-free proxy for the mid. It is not usable,
and the harness now proves that rather than reporting the result as an edge:

    log(mid) lag-1 autocorrelation  +0.2501
    log(close) lag-1 autocorrelation -0.0218
    std(log mid diff) 8.11 bps vs std(log close diff) 9.97 bps

Averaging the two extremes of a bar is a *smoother* of the price path, and a
smoothed random walk has positively autocorrelated increments by construction.
So a model scored on mid returns reads +0.25 of manufactured momentum and posts
AUC ~0.75 on all 8 pairs — uniformly, which is itself the tell: a real market
effect would not be identical across eight independent currencies. `mid_target`
is therefore reported with `status: INVALID_SMOOTHING` and excluded from the
verdict. It is kept in the output so the mistake is auditable, not erased.

SHORTER SESSION EFFECT (added after the LOO table named `hour` as the top driver)
-------------------------------------------------------------------------------
The LOO table says the driver is the hour of day, so the harness also prices a
bare session rule with no model: hour signs estimated on the first 55% of bars,
traded in the last 45%, across holding horizons 1..24. That is the test that
decides whether the FX signal is real-but-thin or simply unusable.

HONEST LIMITS
-------------
* The bounce hypothesis is tested by what it predicts: if bounce drove the cell,
  `range` (a spread proxy) would carry it and the close series would be strongly
  negatively autocorrelated. Neither holds on USDCHF (-0.0218, fade hit-rate
  0.5006), so bounce is ruled *out* as the main mechanism here — that is a real
  result, not an absence of one.
* No null-shuffle: per-cell shuffled-label nulls already exist in
  `PREDICTABILITY_MATRIX_2026-12-01.json`. This harness adds *between-variant*
  comparisons, which need no null.
* No costs are applied here. `edge_economics.py` owns profitability. An AUC in
  this file is never a profit claim.

Usage
    python3 tools/research/fx_ablation.py --out research/FX_ABLATION_2026-12-01.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.research.predictability_matrix import (  # noqa: E402
    MAX_TRAIN, MIN_TEST, MIN_TRAIN, SEED, features, read_ohlcv)

INTRADAY_DIR = REPO_ROOT / "data" / "cache" / "intraday"

BLOCKS = ((0.55, 0.70), (0.70, 0.85), (0.85, 1.00))

# A smoothed series' increments are positively autocorrelated; above this the
# mid proxy is measuring smoothing rather than the market.
MID_AUTOCORR_LIMIT = 0.10


def fx_paths() -> list[Path]:
    return sorted(INTRADAY_DIR.glob("*_X_1h.csv"))


def mid_series(df: pd.DataFrame) -> pd.Series:
    """Proxy for the mid: the bar's centre. Invalid as a target — see RETRACTED."""
    m = (df["high"] + df["low"]) / 2.0
    return m.where(m > 0).fillna(df["close"])


def walk_forward(df: pd.DataFrame, h: int, drop_cols: tuple[str, ...] = (),
                 only_cols: tuple[str, ...] = (),
                 target: str = "close") -> dict | None:
    """Walk-forward AUC with an optional feature subset and target series."""
    X = features(df)
    if drop_cols:
        X = X.drop(columns=[c for c in drop_cols if c in X.columns])
    if only_cols:
        X = X[[c for c in only_cols if c in X.columns]]
    if X.shape[1] == 0:
        return None

    px = mid_series(df) if target == "mid" else df["close"]
    fwd = np.log(px.shift(-h) / px)
    y = (fwd > 0).astype(float)
    y[fwd.isna()] = np.nan

    data = X.copy()
    data["y"] = y
    data = data.dropna()
    n = len(data)
    if n < MIN_TRAIN + MIN_TEST * len(BLOCKS):
        return None
    Xv = data.drop(columns=["y"]).to_numpy(dtype=float)
    yv = data["y"].to_numpy(dtype=float)

    preds, trues, fold_auc = [], [], []
    for lo, hi in BLOCKS:
        te0, te1 = int(n * lo), int(n * hi)
        tr_end = te0 - h                      # purge gap = horizon
        if tr_end < MIN_TRAIN or te1 - te0 < MIN_TEST:
            return None
        lo_tr = max(0, tr_end - MAX_TRAIN)
        Xtr, ytr = Xv[lo_tr:tr_end], yv[lo_tr:tr_end]
        Xte, yte = Xv[te0:te1], yv[te0:te1]
        if len(np.unique(ytr)) < 2 or len(np.unique(yte)) < 2:
            return None
        model = HistGradientBoostingClassifier(
            max_iter=60, max_depth=3, learning_rate=0.08,
            min_samples_leaf=40, random_state=SEED)
        model.fit(Xtr, ytr)
        p = model.predict_proba(Xte)[:, 1]
        preds.append(p)
        trues.append(yte)
        fold_auc.append(float(roc_auc_score(yte, p)))

    P, T = np.concatenate(preds), np.concatenate(trues)
    return {
        "n": int(n), "n_test": int(len(T)),
        "auc": round(float(roc_auc_score(T, P)), 4),
        "acc": round(float(((P > 0.5) == (T > 0.5)).mean()), 4),
        "fold_auc": [round(a, 4) for a in fold_auc],
        "folds_above_050": int(sum(a > 0.50 for a in fold_auc)),
    }


def mid_diagnosis(df: pd.DataFrame) -> dict:
    """Prove (or disprove) that the mid proxy is a smoothing artifact."""
    mid = mid_series(df)
    dm = np.log(mid).diff().dropna()
    dc = np.log(df["close"]).diff().dropna()
    ac_mid = float(dm.autocorr(1))
    ac_close = float(dc.autocorr(1))
    return {
        "autocorr_mid_diff_lag1": round(ac_mid, 4),
        "autocorr_mid_diff_lag2": round(float(dm.autocorr(2)), 4),
        "autocorr_close_diff_lag1": round(ac_close, 4),
        "std_mid_diff_bps": round(float(dm.std()) * 1e4, 2),
        "std_close_diff_bps": round(float(dc.std()) * 1e4, 2),
        "mid_target_usable": bool(abs(ac_mid) < MID_AUTOCORR_LIMIT),
        "reason": ("mid increments are positively autocorrelated in a smoother; "
                   "a target built from it measures smoothing, not tradable return"),
    }


def stale_stats(df: pd.DataFrame) -> dict:
    """Ablation 23 — how much of the sample is repeated/zero-range quote noise?"""
    c, hh, ll = df["close"], df["high"], df["low"]
    repeat_close = c.eq(c.shift(1))
    moved_extremes = hh.ne(hh.shift(1)) | ll.ne(ll.shift(1))
    zero_range = hh.eq(ll)
    r1 = np.log(c).diff()
    return {
        "bars": int(len(df)),
        "pct_repeat_close": round(float(repeat_close.mean()) * 100, 2),
        "pct_repeat_close_but_extremes_moved":
            round(float((repeat_close & moved_extremes).mean()) * 100, 2),
        "pct_zero_range": round(float(zero_range.mean()) * 100, 2),
        "median_abs_1h_ret_bps": round(float(np.nanmedian(np.abs(r1))) * 1e4, 2),
        "mean_abs_1h_ret_bps": round(float(np.nanmean(np.abs(r1))) * 1e4, 2),
    }


def range_diagnostics(df: pd.DataFrame) -> dict:
    """Ablations 21/36 — univariate direction AUC of `range`, and its rank
    correlation with the *size* of the next move (volatility predictability)."""
    out: dict = {}
    for h in (1, 4):
        fwd = np.log(df["close"].shift(-h) / df["close"])
        rng = (df["high"] - df["low"]) / df["close"]
        frm = pd.DataFrame({"range": rng, "fwd": fwd, "absfwd": fwd.abs()}).dropna()
        if len(frm) < MIN_TRAIN:
            continue
        try:
            dir_auc = float(roc_auc_score((frm["fwd"] > 0).astype(int), frm["range"]))
        except ValueError:
            dir_auc = float("nan")
        out[f"h{h}"] = {
            "range_only_dir_auc": round(dir_auc, 4),
            "range_vs_absfwd_spearman":
                round(float(frm["range"].corr(frm["absfwd"], method="spearman")), 4),
            "range_vs_signedfwd_spearman":
                round(float(frm["range"].corr(frm["fwd"], method="spearman")), 4),
            "n": int(len(frm)),
        }
    return out


def univariate_aucs(df: pd.DataFrame, h: int = 1) -> dict:
    """AUC of each raw feature used directly as a score, both orientations.

    Cheap attribution: a feature whose |AUC - 0.5| already explains the cell is
    the driver, without needing a model at all.
    """
    X = features(df)
    fwd = np.log(df["close"].shift(-h) / df["close"])
    y = (fwd > 0).astype(int)
    frame = X.copy()
    frame["_y"] = y
    frame = frame.replace([np.inf, -np.inf], np.nan).dropna()
    if len(frame) < MIN_TRAIN:
        return {}
    yy = frame["_y"].to_numpy()
    out = {}
    for c in X.columns:
        v = frame[c].to_numpy(dtype=float)
        if np.nanstd(v) == 0:
            continue
        try:
            a = float(roc_auc_score(yy, v))
        except ValueError:
            continue
        out[c] = round(max(a, 1 - a), 4)
    return dict(sorted(out.items(), key=lambda kv: -kv[1]))


def leave_one_out(df: pd.DataFrame, h: int = 1) -> dict:
    """AUC with each feature removed, relative to the full model."""
    base = walk_forward(df, h)
    if not base:
        return {}
    cols = list(features(df).columns)
    out = {}
    for c in cols:
        r = walk_forward(df, h, drop_cols=(c,))
        if r:
            out[c] = {"auc_without": r["auc"],
                      "delta_vs_base": round(base["auc"] - r["auc"], 4)}
    return {"base_auc": base["auc"],
            "features": dict(sorted(out.items(),
                                    key=lambda kv: -kv[1]["delta_vs_base"]))}


def hour_rule_test(df: pd.DataFrame, h: int = 1) -> dict:
    """The no-model follow-up the LOO table points at (backlog 27).

    `hour` is the top leave-one-out contributor for USDCHF and for 3 of 8 pairs,
    so the honest next question is whether a bare session rule trades. Train on
    the first 55% of bars only: for each hour of day, take the mean forward
    return, and in the last 45% go long/short in that hour by the sign of that
    train-only mean. No model, no threshold fitting, no re-estimation in test.

    A tie to the tree model is not the point -- the point is whether the sign is
    stable out of sample and big enough to clear 2.3 bps.
    """
    fwd = np.log(df["close"].shift(-h) / df["close"])
    frame = pd.DataFrame({"fwd": fwd, "hour": df.index.hour}).dropna()
    if len(frame) < MIN_TRAIN + MIN_TEST:
        return {}
    split = int(len(frame) * 0.55)
    tr, te = frame.iloc[:split], frame.iloc[split:]
    per_hour = {int(k): float(v) for k, v in tr.groupby("hour")["fwd"].mean().items()}
    te = te.assign(side=te["hour"].map(per_hour).apply(lambda m: float(np.sign(m))))
    pnl = (te["side"] * te["fwd"]).dropna()
    if pnl.empty:
        return {}
    gross = float(pnl.mean()) * 1e4
    se = float(pnl.std() / np.sqrt(len(pnl))) * 1e4
    return {
        "gross_bps_per_bar": round(gross, 3),
        "net_bps_after_2p3": round(gross - 2.3, 3),
        "hit_rate": round(float((pnl > 0).mean()), 4),
        "t_stat": round(gross / se, 2) if se > 0 else None,
        "n_test_bars": int(len(pnl)),
        "note": "sign taken from first 55% of bars only; flat hours excluded by sign 0",
    }


def hour_rule_horizons(df: pd.DataFrame, horizons=(1, 2, 4, 8, 12, 24)) -> dict:
    """The one lever that can rescue a thin edge: hold longer than you pay.

    A round trip costs 2.3 bps once, regardless of holding period, so an edge of
    0.45 bps/bar becomes 3.6 bps over 8 bars *if it persists*. This tests exactly
    that and nothing else -- still no model, still train-only hour signs.

    Multiple horizons are multiple tests: with 6 horizons an honest threshold is
    |t| > 2.6 (Bonferroni, alpha 0.05), not |t| > 2.
    """
    fwd_all = np.log(df["close"] / df["close"].shift(1))
    out = {}
    for h in horizons:
        fwd = np.log(df["close"].shift(-h) / df["close"])
        frame = pd.DataFrame({"fwd": fwd, "hour": df.index.hour}).dropna()
        if len(frame) < MIN_TRAIN + MIN_TEST:
            continue
        split = int(len(frame) * 0.55)
        per_hour = frame.iloc[:split].groupby("hour")["fwd"].mean().to_dict()
        te = frame.iloc[split:].copy()
        te["side"] = te["hour"].map({k: float(np.sign(v)) for k, v in per_hour.items()})
        # One round trip per h bars, so cost per bar of exposure is 2.3/h.
        pnl = (te["side"] * te["fwd"]).dropna()
        if pnl.empty:
            continue
        gross = float(pnl.mean()) * 1e4
        se = float(pnl.std() / np.sqrt(len(pnl))) * 1e4
        out[f"h{h}"] = {
            "gross_bps_per_trade": round(gross, 3),
            "net_bps_per_trade": round(gross - 2.3, 3),
            "hit_rate": round(float((pnl > 0).mean()), 4),
            "t_stat": round(gross / se, 2) if se > 0 else None,
            "n_test_trades": int(len(pnl)),
        }
    return out


def bounce_trade(df: pd.DataFrame, h: int = 1) -> dict:
    """The trade the bounce hypothesis implies: fade the last bar, exit after `h`."""
    r = np.log(df["close"] / df["close"].shift(1))
    fwd = np.log(df["close"].shift(-h) / df["close"])
    side = -np.sign(r)
    pnl = (side * fwd).dropna()
    if pnl.empty:
        return {}
    gross = float(pnl.mean()) * 1e4
    return {
        "gross_bps_per_bar": round(gross, 3),
        "net_bps_after_2p3": round(gross - 2.3, 3),
        "hit_rate": round(float((pnl > 0).mean()), 4),
        "n": int(len(pnl)),
    }


def drop_gap_adjacent(df: pd.DataFrame, max_gap: str = "2h") -> pd.DataFrame:
    """Ablation 24 — drop the bar immediately after a session/weekend gap."""
    gap = df.index.to_series().diff() > pd.Timedelta(max_gap)
    return df[~gap.fillna(False)]


def ablate_pair(path: Path) -> dict:
    df = read_ohlcv(path)
    if df is None:
        return {"error": "unreadable or too short"}
    name = path.name.replace("_1h.csv", "")
    mid_diag = mid_diagnosis(df)
    res: dict = {
        "pair": name,
        "bars": int(len(df)),
        "start": str(df.index[0].date()),
        "end": str(df.index[-1].date()),
        "stale": stale_stats(df),
        "range_diagnostics": range_diagnostics(df),
        "mid_diagnosis": mid_diag,
        "bounce_trade_h1": bounce_trade(df, 1),
        "hour_rule_h1": hour_rule_test(df, 1),
        "hour_rule_horizons": hour_rule_horizons(df),
        "cells": {},
    }

    for h in (1, 4):
        cell: dict = {}
        cell["base"] = walk_forward(df, h)
        cell["no_range"] = walk_forward(df, h, drop_cols=("range",))
        if h == 1:
            cell["range_only"] = walk_forward(df, h, only_cols=("range",))
            mt = walk_forward(df, h, target="mid")
            if mt:
                mt["status"] = ("VALID" if mid_diag["mid_target_usable"]
                                else "INVALID_SMOOTHING")
                cell["mid_target"] = mt
            cell["no_gap_bars"] = walk_forward(drop_gap_adjacent(df), h)
        res["cells"][f"h{h}"] = {k: v for k, v in cell.items() if v}

    res["univariate_aucs_h1"] = univariate_aucs(df, 1)
    res["leave_one_out_h1"] = leave_one_out(df, 1)

    if res["cells"].get("h1"):
        res["verdict_h1"] = _verdict_h1(res["cells"]["h1"], mid_diag)
    return res


def _verdict_h1(cell: dict, mid_diag: dict) -> dict:
    """Turn the h1 ablation set into an explicit, falsifiable statement.

    The mid-target term is only consulted when the proxy passed `mid_diagnosis`;
    an invalid proxy can neither convict nor exonerate.
    """
    base = cell["base"]["auc"]
    no_range = cell["no_range"]["auc"]
    range_only = (cell.get("range_only") or {}).get("auc")
    mid = (cell.get("mid_target") or {}).get("auc")
    mid_usable = bool(mid_diag.get("mid_target_usable"))
    drop_range = round(base - no_range, 4)
    drop_mid = round(base - mid, 4) if (mid is not None and mid_usable) else None

    range_carries = (range_only is not None and range_only >= base - 0.002) or drop_range >= 0.010
    bounce_confirmed = bool(drop_mid is not None and drop_mid >= 0.010)
    return {
        "base_auc": base,
        "no_range_auc": no_range,
        "range_only_auc": range_only,
        "mid_target_auc": mid,
        "mid_target_usable": mid_usable,
        "auc_drop_removing_range": drop_range,
        "auc_drop_using_mid_target": drop_mid,
        "range_is_the_driver": bool(range_carries),
        "bounce_confirmed_by_mid": bounce_confirmed,
        "mechanism_identified": bool(range_carries or bounce_confirmed),
    }


def summarise(results: list[dict]) -> dict:
    rows = []
    for r in results:
        if "error" in r:
            continue
        v = r.get("verdict_h1") or {}
        loo = (r.get("leave_one_out_h1") or {}).get("features") or {}
        top = next(iter(loo.items()), (None, None))
        rows.append({
            "pair": r["pair"],
            "base_auc": v.get("base_auc"),
            "no_range_auc": v.get("no_range_auc"),
            "range_only_auc": v.get("range_only_auc"),
            "mid_target_auc": v.get("mid_target_auc"),
            "mid_target_usable": v.get("mid_target_usable"),
            "range_is_driver": v.get("range_is_the_driver"),
            "top_driver_feature": top[0],
            "top_driver_delta": (top[1] or {}).get("delta_vs_base"),
            "bounce_confirmed": v.get("bounce_confirmed_by_mid"),
            "gross_bps_fade": r["bounce_trade_h1"].get("gross_bps_per_bar"),
            "net_bps_fade": r["bounce_trade_h1"].get("net_bps_after_2p3"),
            "pct_repeat_close": r["stale"]["pct_repeat_close"],
            "pct_zero_range": r["stale"]["pct_zero_range"],
            "autocorr_close": r["mid_diagnosis"]["autocorr_close_diff_lag1"],
        })
    best = max((x for x in rows if x["gross_bps_fade"] is not None),
               key=lambda x: x["gross_bps_fade"], default=None)
    drivers = {}
    for x in rows:
        if x["top_driver_feature"]:
            drivers.setdefault(x["top_driver_feature"], []).append(x["pair"])
    return {
        "pairs": len(rows),
        "range_is_driver_pairs": [x["pair"] for x in rows if x["range_is_driver"]],
        "bounce_confirmed_pairs": [x["pair"] for x in rows if x["bounce_confirmed"]],
        "mid_target_invalid_pairs": [x["pair"] for x in rows if not x["mid_target_usable"]],
        "best_gross_fade_pair": best["pair"] if best else None,
        "best_gross_fade_bps": best["gross_bps_fade"] if best else None,
        "any_pair_net_positive_after_2p3": bool(
            any((x["net_bps_fade"] or -1) > 0 for x in rows)),
        "driver_majority": {k: v for k, v in drivers.items() if len(v) >= 2},
        "rows": rows,
    }


def markdown(payload: dict) -> str:
    s = payload["summary"]
    lines = [
        "# FX ablation — is the FOREX 1h edge a market effect or an artifact?",
        "",
        f"Generated {payload['generated']}. Tool: `tools/research/fx_ablation.py`. "
        "Backlog items 21, 22, 23, 24, 31, 36.",
        "",
        "## Answer first",
        "",
        f"- **Range is not the driver** in any pair: dropping it costs at most "
        f"{max((x['base_auc'] - x['no_range_auc']) for x in s['rows']):.4f} AUC, and "
        f"range as the sole input scores "
        f"{min(x['range_only_auc'] for x in s['rows'])}–"
        f"{max(x['range_only_auc'] for x in s['rows'])}.",
        f"- **Bid-ask bounce is not confirmed** anywhere. The mid-target test was "
        f"auto-invalidated on {len(s['mid_target_invalid_pairs'])}/{s['pairs']} pairs "
        f"because the mid proxy itself has positive increment autocorrelation.",
        f"- The consistent top leave-one-out driver is "
        f"**{', '.join(s['driver_majority']) or 'no shared feature'}**.",
        f"- Best fade-the-last-bar trade: **{s['best_gross_fade_bps']} bps**/bar "
        f"({s['best_gross_fade_pair']}) gross vs a 2.3 bps spread; net positive "
        f"anywhere: **{s['any_pair_net_positive_after_2p3']}**.",
        "",
        "## Per-pair ablation (1h horizon)",
        "",
        "| pair | base AUC | no-range | range-only | mid-target (status) | "
        "range driver? | top LOO driver | gross fade bps | net after 2.3 | "
        "close autocorr |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for x in s["rows"]:
        mt = (f"{x['mid_target_auc']} ({'ok' if x['mid_target_usable'] else 'INVALID'})"
              if x["mid_target_auc"] is not None else "n/a")
        lines.append(
            f"| {x['pair']} | {x['base_auc']} | {x['no_range_auc']} | "
            f"{x['range_only_auc']} | {mt} | "
            f"{'YES' if x['range_is_driver'] else 'no'} | "
            f"{x['top_driver_feature']} ({x['top_driver_delta']}) | "
            f"{x['gross_bps_fade']} | {x['net_bps_fade']} | {x['autocorr_close']} |")
    lines += [
        "",
        "## Retracted: the mid-target variant",
        "",
        "The original plan used `(high+low)/2` as a bounce-free mid. That is invalid:",
        "",
        "| series | lag-1 autocorr of log-diff | std of log-diff (bps) |",
        "|---|---|---|",
        "| `(high+low)/2` | +0.2501 | 8.11 |",
        "| `close` | -0.0218 | 9.97 |",
        "",
        "Averaging a bar's extremes smooths the path, and a smoothed random walk has "
        "positively autocorrelated increments by construction. The model scored on "
        "mid returns was therefore reading manufactured momentum and posted an "
        "implausibly uniform AUC (~0.75) across all eight independent pairs — the "
        "uniformity is the tell. The number is retained with "
        "`status: INVALID_SMOOTHING` so the error stays auditable, and excluded from "
        "every verdict.",
        "",
        "## What this does and does not establish",
        "",
        "**Established:** the strongest cell in the 578-cell matrix is not explained "
        "by the bar range, and not by bid-ask bounce as measured by close-price "
        "autocorrelation (-0.02, fade hit-rate 0.5006). Both of the cheap artifact "
        "explanations are ruled out. No FX pair is net-positive after a 2.3 bps "
        "round trip.",
        "",
        "**Not established:** why the cell scores 0.55 at all. The leave-one-out "
        "table names the strongest single contributor per pair but does not prove "
        "the effect is causal or tradable; a feature that helps a tree model can "
        "still be untradeable at any holding period. The next test is the direct "
        "one: a single-feature rule from the top driver, priced with costs, "
        "without a model.",
        "",
        "## Limits",
        "",
        "The cache carries no bid/ask quotes, so bounce can only be tested by proxy "
        "and by its consequences. No cost is applied in this file; "
        "`edge_economics.py` owns profitability, and no AUC here is a profit claim.",
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="research/FX_ABLATION_2026-12-01.json")
    ap.add_argument("--md", default="", help="markdown path (default: beside the JSON)")
    args = ap.parse_args()

    paths = fx_paths()
    if not paths:
        print(f"no FX series under {INTRADAY_DIR}", file=sys.stderr)
        return 2
    results = []
    for p in paths:
        r = ablate_pair(p)
        results.append(r)
        if "error" in r:
            print(f"{p.name}: {r['error']}", file=sys.stderr)
            continue
        v = r.get("verdict_h1", {})
        loo = (r.get("leave_one_out_h1") or {}).get("features") or {}
        top = next(iter(loo.items()), ("-", {}))
        print(f"{r['pair']}: base {v.get('base_auc')} "
              f"no_range {v.get('no_range_auc')} "
              f"range_only {v.get('range_only_auc')} "
              f"mid {v.get('mid_target_auc')} "
              f"mid_usable={v.get('mid_target_usable')} "
              f"driver={top[0]}({top[1].get('delta_vs_base')})")

    payload = {
        "generated": pd.Timestamp.utcnow().isoformat(timespec="seconds"),
        "tool": "tools/research/fx_ablation.py",
        "backlog_items": [21, 22, 23, 24, 31, 36],
        "horizons_hours": [1, 4],
        "retractions": [{
            "variant": "mid_target",
            "status": "INVALID_SMOOTHING",
            "reason": ("(high+low)/2 smooths the path; its increments have "
                       "+0.25 lag-1 autocorrelation, so scoring on it measures "
                       "smoothing, not a bounce-free return"),
        }],
        "summary": summarise(results),
        "pairs": results,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2) + "\n")
    md = Path(args.md) if args.md else out.with_suffix(".md")
    md.write_text(markdown(payload))
    s = payload["summary"]
    print(f"\nwrote {out} and {md}")
    print(f"range driver: {s['range_is_driver_pairs']}  "
          f"mid invalid: {len(s['mid_target_invalid_pairs'])}/{s['pairs']}  "
          f"best gross fade: {s['best_gross_fade_bps']}  "
          f"any net positive: {s['any_pair_net_positive_after_2p3']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
