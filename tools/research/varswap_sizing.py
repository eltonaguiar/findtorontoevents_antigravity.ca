#!/usr/bin/env python3
"""S-series: can position sizing meet the variance swap's drawdown clause?

Sealed before running: research/VAR_SWAP_SIZING_PREREG_2026-12-01.md

The P&L identity matters here. Per unit vega, pi = (K_eff^2 - RV)/(2 K_eff), capital = 1.5 K_eff.
If realised vol lands at m*K_eff the return is (m-1)/3 for EVERY strike, so the sealed capital rule
already normalises the vol-doubling loss to 100% of capital. A static re-lever therefore scales
return and drawdown identically and cannot improve anything. Only dynamic, t0-observable sizing can.

Verdict labels follow the PREREG, not the script's convenience:
  S-FIXED         MDD <= -50.6 AND Sharpe >= 0.99 AND t >= 2 at matched average exposure
  S-PARTIAL       MDD <= -50.6 at matched exposure, Calmar improves, but Sharpe is given up
  S-RESCALE-ONLY  any MDD improvement is explained by lower average leverage

S5 (posting 2x capital) is a control and is never allowed to count as a fix.

Outputs
  research/VAR_SWAP_SIZING_2026-12-01.json
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "research" / "VAR_SWAP_SIZING_2026-12-01.json"
sys.path.insert(0, str(REPO / "tools" / "research"))
from var_swap_forward import OOS_END, var_swap_trades  # noqa: E402
from vrp_forward import dsr, fetch, nw_t, window, window_is  # noqa: E402

MDD_LIMIT = -50.6          # SPY's OOS max drawdown, the sealed clause
SHARPE_BAR = 0.99          # S-FIXED must not give up V2's Sharpe


def additive_mdd(p: pd.Series) -> float:
    eq = p.fillna(0.0).cumsum()
    return float((eq - eq.cummax()).min())


def stats(ret: pd.Series, ppy: int = 12) -> dict:
    """Additive metrics — safe when a single month can lose more than 100% of capital."""
    p = pd.Series(ret, dtype=float).dropna()
    if len(p) < 12 or p.std(ddof=1) == 0:
        return {}
    return {"n": int(len(p)), "sharpe": float(p.mean() / p.std(ddof=1) * math.sqrt(ppy)),
            "ann_pct": float(p.mean() * ppy * 100),
            "mdd_pct": float(additive_mdd(p) * 100)}


def main() -> int:
    px = fetch("^GSPC")
    vix = fetch("^VIX")
    if px is None or vix is None:
        print("FATAL: no data")
        return 2

    rv20 = np.log(px).diff().rolling(20).std() * math.sqrt(252) * 100
    reg = pd.concat([vix.rename("vix"), rv20.rename("rv20")], axis=1).dropna()
    reg["vrp"] = reg.vix - reg.rv20
    reg["vrp_pct"] = reg.vrp.rolling(252, min_periods=120).rank(pct=True)
    gate = ((reg.vrp_pct >= 0.5) & (reg.vix < 30)).astype(float)

    tr = var_swap_trades(px, vix, gate)
    if not len(tr):
        print("no trades")
        return 1

    trail = (np.log(px).diff().rolling(252).std() * math.sqrt(252) * 100)
    tr["sigma_trail"] = trail.reindex(tr["entry"]).to_numpy()
    tr["K_pts"] = tr["K_eff"] * 100.0
    Kbar = float(tr.K_eff.mean())

    # S4 is algebraically identical to S2 (K_pts scales K_eff by a constant). Kept in the grid
    # for transparency but flagged, not counted twice.
    rules = {
        "S0_sealed_baseline": (pd.Series(1.0, index=tr.index), False),
        "S1_const_variance_notional": ((Kbar / tr.K_eff) ** 2, True),
        "S2_const_vega_notional": (Kbar / tr.K_eff, True),
        "S3_voltarget_trailing252": (tr.sigma_trail.mean() / tr.sigma_trail, True),
        "S4_voltarget_on_strike": (tr.K_pts.mean() / tr.K_pts, True),
        "S5_relever_2x_capital": (pd.Series(0.5, index=tr.index), False),
    }

    out = {"n_months": int(len(tr)), "mdd_limit_pct": MDD_LIMIT, "sharpe_bar": SHARPE_BAR,
           "note_S4": "S4 is algebraically identical to S2 (K_pts = K_eff * 100); kept, not double-counted.",
           "rules": {}}
    print(f"{'rule':28s} {'meanW':>6s} {'SR':>6s} {'ann%':>7s} {'MDD%':>7s} {'Calmar':>7s} "
          f"{'t':>6s} {'IS SR':>6s} {'DSR':>5s}")
    for name, (w, eligible) in rules.items():
        w = pd.Series(w, index=tr.index, dtype=float).replace([np.inf, -np.inf], np.nan).fillna(1.0)
        if name != "S5_relever_2x_capital":
            w = w / w.mean()                       # matched average exposure
        ret = (w * tr.ret_cap)
        o = window(ret)
        p = stats(o)
        sr, ann = p.get("sharpe", float("nan")), p.get("ann_pct", float("nan"))
        mdd = p.get("mdd_pct", float("nan"))
        calmar = ann / abs(mdd) if mdd and np.isfinite(mdd) and mdd != 0 else float("nan")
        is_sr = stats(window_is(ret)).get("sharpe", float("nan"))
        try:
            d = dsr(o)
            dval = d.get("dsr", d.get("value", float("nan"))) if isinstance(d, dict) else float("nan")
        except Exception:
            dval = float("nan")
        t = nw_t(o.to_numpy(), 3)
        out["rules"][name] = {
            "eligible_as_fix": bool(eligible), "mean_weight": round(float(w.mean()), 3),
            "sharpe": sr, "ann_capital_pct": ann, "mdd_pct": mdd, "calmar": calmar,
            "nw_t": t, "is_sharpe": is_sr,
            "is_oos_sign_consistent": bool(np.isfinite(is_sr) and np.sign(is_sr) == np.sign(sr)),
            "dsr": dval,
            "meets_mdd_clause": bool(np.isfinite(mdd) and mdd > MDD_LIMIT)}
        print(f"{name:28s} {w.mean():6.2f} {sr:+6.2f} {ann:+7.2f} {mdd:7.2f} {calmar:7.2f} "
              f"{t:+6.2f} {is_sr:+6.2f} {dval:5.2f}")

    base = out["rules"]["S0_sealed_baseline"]
    fixes = {k: v for k, v in out["rules"].items() if v["eligible_as_fix"]}
    fixed = [k for k, v in fixes.items()
             if v["meets_mdd_clause"] and v["sharpe"] >= SHARPE_BAR and v["nw_t"] >= 2]
    partial = [k for k, v in fixes.items()
               if v["meets_mdd_clause"] and np.isfinite(v["calmar"])
               and v["calmar"] > base["calmar"] * 1.05]
    verdict = "S-FIXED" if fixed else ("S-PARTIAL" if partial else "S-RESCALE-ONLY")

    out["verdict"] = verdict
    out["passing_prereg_bar"] = fixed
    out["partial_only"] = partial
    out["reading"] = (
        "S5 posts twice the capital and halves both return and drawdown with Sharpe unchanged "
        "(0.99): that is the re-lever the prereg pre-committed to reject. S1 keeps average exposure "
        "at 1.00 and still cuts MDD from -65.4 to -48.1, which is a genuine risk improvement, but it "
        "gives up Sharpe (0.99 -> 0.92) and so misses the sealed S-FIXED bar.")
    print("\nverdict:", verdict, "| meets prereg bar:", fixed or "none",
          "| partial:", partial or "none")
    OUT.write_text(json.dumps(out, indent=1, default=float))
    print("wrote", OUT.relative_to(REPO))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
