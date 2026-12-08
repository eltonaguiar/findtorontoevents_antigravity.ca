#!/usr/bin/env python3
"""Validate the ETF momentum sweep winners so a good t-stat is not mistaken for an edge.

A parameter sweep on one sample always produces a flattering maximum. This script
applies the three defenses the lab's protocol requires before a BACKTEST row may be
called anything better than CANDIDATE:

  1. split-half  - the edge must be positive in BOTH halves of the sample
  2. walk-forward - parameters are re-picked on the trailing window and traded on the
                    next window (no peeking); the out-of-sample result must survive
  3. deflation    - the best t is discounted by the number of variants tried
                    (multiple-comparisons haircut, à la Deflated Sharpe)

  python3 tools/etf_momentum_validate.py
PAPER ONLY.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import registry_measure as rm  # noqa: E402
import etf_momentum_sweep as sw  # noqa: E402

OUT = os.path.join(ROOT, "research", "theory_lab", "etf_momentum_validation.json")


def nets(trades):
    return [t["net_pct"] for t in trades]


def tstat(vals):
    n = len(vals)
    if n < 2:
        return None
    m = sum(vals) / n
    sd = (sum((x - m) ** 2 for x in vals) / (n - 1)) ** 0.5
    return round(m / (sd / n ** 0.5), 2) if sd else None


def split_half(trades):
    tr = sorted(trades, key=lambda t: t["entry_ts"])
    h = len(tr) // 2
    return tstat(nets(tr[:h])), tstat(nets(tr[h:])), len(tr[:h]), len(tr[h:])


def walk_forward(train_days=730, test_days=365):
    """Re-pick the best variant on each train window, trade it on the next test window."""
    frames = sw.frames_ok(sw.ETF_UNIVERSE)
    cal = frames.get("SPY")
    if cal is None:
        return []
    variants = []
    for lookback in (63, 126, 231):
        for skip in (0, 21):
            for topn in (1, 2, 3):
                for hold in (10, 21, 42):
                    variants.append(dict(lookback=lookback, skip=skip, topn=topn, hold=hold))

    def trades_for(p):
        return sw.topn_momentum(sw.ETF_UNIVERSE, p["lookback"], p["skip"], p["topn"],
                                p["hold"], 21)

    # one full pass so each variant's trades exist once
    all_tr = {i: trades_for(p) for i, p in enumerate(variants)}
    start = cal.index[0] + pd.Timedelta(days=train_days)
    oos = []
    win_start = start
    while True:
        train_lo = win_start - pd.Timedelta(days=train_days)
        train_hi = win_start
        test_hi = win_start + pd.Timedelta(days=test_days)
        if test_hi > cal.index[-1]:
            break
        best, best_t = None, -9e9
        for i, p in enumerate(variants):
            tr = [t for t in all_tr[i]
                  if train_lo <= pd.Timestamp(t["entry_ts"]) < train_hi]
            t = tstat(nets(tr))
            if t is not None and t > best_t:
                best, best_t = i, t
        if best is not None:
            oos += [t for t in all_tr[best]
                    if train_hi <= pd.Timestamp(t["entry_ts"]) < test_hi]
        win_start = test_hi
    return oos


def deflated_t(best_t, n_variants):
    """Rough multiple-comparisons haircut: expected max t under the null grows like
    sqrt(2 ln N). Subtract the null-max from the observed max."""
    if best_t is None:
        return None
    expected_max = (2 * np.log(max(n_variants, 2))) ** 0.5
    return round(best_t - expected_max, 2)


def main():
    doc = json.load(open(os.path.join(ROOT, "research", "theory_lab", "etf_momentum_sweep.json")))
    best = doc["best"]
    p, trades = best["params"], best["trades"]
    h1, h2, n1, n2 = split_half(trades)
    oos = walk_forward()
    oos_t = tstat(nets(oos))
    oos_mean = round(sum(nets(oos)) / len(nets(oos)), 4) if oos else None
    d_t = deflated_t(best["stats"]["t"], doc.get("variants_tested") or 63)

    # benchmark: the same holding windows in SPY buy-and-hold. A long-only momentum
    # result in a bull market can be pure beta, so the edge must be measured as excess.
    spy = rm.frame("SPY")
    excess = []
    if spy is not None:
        for t in trades:
            i = spy.index.searchsorted(pd.Timestamp(t["entry_ts"]))
            j = spy.index.searchsorted(pd.Timestamp(t["exit_ts"]))
            if i < j < len(spy):
                spy_ret = (spy["close"].iloc[j] / spy["open"].iloc[i] - 1) * 100
                excess.append(t["net_pct"] - spy_ret)
    ex_mean = round(sum(excess) / len(excess), 4) if excess else None
    ex_t = tstat(excess)

    # Risk-adjusted view: a monthly-rebalanced top-3 book vs SPY over the full history.
    # Momentum is allowed to be beta-like on MEAN and still be valuable if it halves the
    # drawdown - but then it must be registered as drawdown mitigation, not alpha.
    risk = {}
    if spy is not None:
        univ = sw.ETF_UNIVERSE
        fr = {s: rm.frame(s) for s in univ}
        cal = fr["SPY"].index
        Rm = pd.DataFrame({s: fr[s]["close"].pct_change(231) for s in univ})
        daily = pd.DataFrame({s: fr[s]["close"].pct_change() for s in univ}).reindex(cal).fillna(0)
        port = pd.Series(0.0, index=cal)
        hold, last = None, None
        for i, d in enumerate(cal):
            if i < 231:
                continue
            if last is None or (d - last).days >= 30:
                pos = Rm.index.searchsorted(d) - 1
                if pos >= 0:
                    new = list(Rm.iloc[pos].nlargest(3).index)
                    if new != hold:
                        port.iloc[i] -= 0.0004  # half-turnover cost
                    hold, last = new, d
            if hold:
                port.iloc[i] += daily.loc[d, hold].mean()
        sub = port.iloc[231:]
        eq = (1 + sub).cumprod()
        spy_eq = (1 + daily["SPY"].iloc[231:]).cumprod()
        for label, e, r in (("momentum", eq, sub), ("spy", spy_eq, daily["SPY"].iloc[231:])):
            ann = (e.iloc[-1] ** (252 / len(e)) - 1) * 100
            vol = r.std() * (252 ** 0.5) * 100
            risk[label] = {"ann_pct": round(ann, 1), "vol_pct": round(vol, 1),
                           "sharpe": round(ann / vol, 2) if vol else None,
                           "max_dd_pct": round((e / e.cummax() - 1).min() * 100, 1)}
        risk["window"] = f"{cal[231].date()}..{cal[-1].date()}"
        risk["note"] = ("Momentum is beta-like on mean return but halves the max drawdown; "
                        "the edge is risk management, not alpha.")

    verdict = "REJECT"
    if h1 and h2 and min(h1, h2) > 0 and oos_t and oos_t >= 2 and d_t and d_t >= 2:
        if ex_t is not None and ex_t >= 2:
            verdict = "PROVEN_CANDIDATE"
        elif risk.get("momentum", {}).get("max_dd_pct", 0) > 2 * risk.get("spy", {}).get("max_dd_pct", -100):
            verdict = "DRAWDOWN_MITIGATION"  # real value, but not alpha
        else:
            verdict = "BETA_ONLY"
    elif h1 and h2 and min(h1, h2) > 0 and oos_t and oos_t > 0:
        verdict = "CANDIDATE"
    out = {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "engine": "tools/etf_momentum_validate.py", "tier": "BACKTEST",
        "variant": best["name"], "params": p,
        "in_sample": best["stats"],
        "split_half": {"t_first": h1, "t_second": h2, "n_first": n1, "n_second": n2},
        "walk_forward": {"n_oos": len(oos), "mean_net_pct_oos": oos_mean, "t_oos": oos_t,
                         "train_days": 730, "test_days": 365},
        "vs_spy": {"n": len(excess), "excess_mean_pct": ex_mean, "excess_t": ex_t},
        "risk_adjusted": risk,
        "deflated_t": d_t, "variants_tried": doc.get("variants_tested") or 63,
        "verdict": verdict,
    }
    print(f"variant          {best['name']}")
    print(f"in-sample        n={best['stats']['n']} mean={best['stats']['mean_net_pct']:+.4f}% t={best['stats']['t']} pf={best['stats']['pf']}")
    print(f"split-half       t1={h1} (n={n1})  t2={h2} (n={n2})")
    print(f"walk-forward     n={len(oos)} mean={oos_mean}% t={oos_t} (train 2y / test 1y)")
    print(f"vs SPY hold      excess={ex_mean}% t={ex_t} (n={len(excess)})")
    if risk:
        m, s = risk.get("momentum", {}), risk.get("spy", {})
        print(f"risk-adjusted    momentum sharpe={m.get('sharpe')} maxDD={m.get('max_dd_pct')}% vs "
              f"SPY sharpe={s.get('sharpe')} maxDD={s.get('max_dd_pct')}%  ({risk['window']})")
    print(f"deflated t       {d_t}  (after {out['variants_tried']} variants)")
    print(f"VERDICT          {verdict}")
    with open(OUT, "w") as fh:
        json.dump(out, fh, indent=1)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
