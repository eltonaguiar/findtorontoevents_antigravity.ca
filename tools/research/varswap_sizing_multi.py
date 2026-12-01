#!/usr/bin/env python3
"""V5 cross-market: does constant-variance-notional sizing replicate outside SPX?

Sealed before running: research/VAR_SWAP_V5_MULTI_PREREG_2026-12-01.md

The S-series selected S1 (w ~ 1/K_eff^2) using SPX history only. Applying that unchanged rule to
NDX, RUT and SX5E is out-of-sample in the CROSS-SECTION (those markets played no part in choosing
it) but in-sample in time. It is weaker evidence than a forward test and is labelled that way.

Nothing is re-tuned: same gate (each market's own VRP percentile >= 0.5 and own vol index < 30),
same 0.75 vol-point dealer spread, same additive metrics, same sealed OOS windows.

S5 (0.5 flat weight) is the re-lever control and is never counted as a fix.

Outputs
  research/VAR_SWAP_V5_MULTI_2026-12-01.json
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "research" / "VAR_SWAP_V5_MULTI_2026-12-01.json"
sys.path.insert(0, str(REPO / "tools" / "research"))
from var_swap_forward import var_swap_trades  # noqa: E402
from vrp_forward import fetch, nw_t, window  # noqa: E402
from varswap_multi_index import MARKETS, build_gate, load_vol  # noqa: E402

CALMAR_SLACK = 0.05        # prereg: a market may be this much worse and still not count against


def additive_mdd(p: pd.Series) -> float:
    eq = p.fillna(0.0).cumsum()
    return float((eq - eq.cummax()).min())


def stats(ret: pd.Series, ppy: int = 12) -> dict:
    p = pd.Series(ret, dtype=float).dropna()
    if len(p) < 12 or p.std(ddof=1) == 0:
        return {}
    ann = float(p.mean() * ppy * 100)
    mdd = additive_mdd(p) * 100
    return {"n": int(len(p)), "sharpe": float(p.mean() / p.std(ddof=1) * math.sqrt(ppy)),
            "ann_pct": ann, "mdd_pct": mdd,
            "calmar": float(ann / abs(mdd)) if mdd else float("nan"),
            "nw_t": nw_t(p.to_numpy(), 3), "hit_rate": float((p > 0).mean()),
            "first": str(p.index.min().date()), "last": str(p.index.max().date())}


def run_market(code: str, idx: str, vol: str) -> dict | None:
    px, vx = fetch(idx), load_vol(vol)
    if px is None or vx is None:
        return {"skipped": f"no data ({vol})"}
    tr = var_swap_trades(px, vx, build_gate(px, vx))
    if not len(tr) or int(tr.traded.sum()) < 24:
        return {"skipped": "too few gated months"}

    base = pd.Series(tr.ret_cap, index=tr.entry).dropna()
    oos_idx = window(base).index                       # sealed OOS window, as an index
    if len(oos_idx) < 24:
        return {"skipped": "too few OOS months"}

    K = pd.Series(tr.K_eff.to_numpy(), index=tr.entry).reindex(oos_idx)
    inv_var = 1.0 / K.to_numpy() ** 2
    # (Kbar/K)^2 / mean((Kbar/K)^2) == (1/K^2) / mean(1/K^2): Kbar cancels, no full-sample level
    # enters the weights. The normaliser is a pure scale and cannot change any ratio below.
    w_s1 = pd.Series(inv_var / inv_var.mean(), index=oos_idx)

    rows = {
        "S0_sealed_baseline": base,
        "S1_const_variance_notional": w_s1 * base,
        "S5_relever_control": 0.5 * base,
    }
    out = {"name": code, "index": idx, "vol_index": vol,
           "n_months": int(len(tr)), "traded": int(tr.traded.sum()), "rules": {}}
    for name, r in rows.items():
        s = stats(window(r))
        out["rules"][name] = s
        if s:
            print(f"{code:5s} {name:28s} SR={s['sharpe']:+5.2f} ann={s['ann_pct']:+7.2f}% "
                  f"MDD={s['mdd_pct']:7.2f}% Calmar={s['calmar']:5.2f} t={s['nw_t']:+5.2f}")

    # Each market's OWN buy-and-hold over the identical OOS window — never zero.
    bh = np.exp(np.log(px).diff()) - 1
    bh_oos = bh[(bh.index >= oos_idx.min()) & (bh.index <= oos_idx.max())]
    bh_s = stats(bh_oos, 252)
    out["buy_hold"] = bh_s
    out["buy_hold_sharpe"] = bh_s.get("sharpe")

    s0, s1 = out["rules"]["S0_sealed_baseline"], out["rules"]["S1_const_variance_notional"]
    out["s1_lowers_mdd"] = bool(s1["mdd_pct"] > s0["mdd_pct"])
    out["s1_raises_calmar"] = bool(s1["calmar"] > s0["calmar"])
    out["s1_improves_both"] = bool(out["s1_lowers_mdd"] and out["s1_raises_calmar"])
    out["calmar_delta"] = float(s1["calmar"] - s0["calmar"])
    out["s0_beats_bh"] = bool(s0["sharpe"] > bh_s.get("sharpe", np.inf))
    out["s1_beats_bh"] = bool(s1["sharpe"] > bh_s.get("sharpe", np.inf))
    print(f"{code:5s} buy-and-hold SR={bh_s.get('sharpe', float('nan')):+5.2f} | "
          f"S1 improves MDD+Calmar={out['s1_improves_both']} (dCalmar {out['calmar_delta']:+.2f}) | "
          f"beats B&H: S0={out['s0_beats_bh']} S1={out['s1_beats_bh']}")
    return out


def main() -> int:
    res = {"markets": {}, "skipped": {}}
    for code, idx, vol, _name in MARKETS:
        r = run_market(code, idx, vol)
        if r is None or "skipped" in r:
            res["skipped"][code] = (r or {}).get("skipped", "unknown")
            print(f"{code:5s} SKIP ({res['skipped'][code]})")
            continue
        res["markets"][code] = r

    m = res["markets"]
    improved = [k for k, v in m.items() if v["s1_improves_both"]]
    worse_than_slack = [k for k, v in m.items()
                        if not v["s1_improves_both"] and v["calmar_delta"] < -CALMAR_SLACK]
    n = len(m)
    if len(improved) >= 3 and not worse_than_slack:
        verdict = "V5-UNIVERSAL"
    elif len(improved) == 2:
        verdict = "V5-PARTIAL"
    else:
        verdict = "V5-SPX-ONLY"

    res["verdict"] = verdict
    res["improved"] = improved
    res["materially_worse"] = worse_than_slack
    res["changed_which_beat_buy_hold"] = sorted(
        k for k, v in m.items() if v["s0_beats_bh"] != v["s1_beats_bh"])
    res["beats_bh_under_s1"] = sorted(k for k, v in m.items() if v["s1_beats_bh"])
    res["beats_bh_under_s0"] = sorted(k for k, v in m.items() if v["s0_beats_bh"])
    res["evidence_class"] = ("cross-sectional out-of-sample for the RULE (selected on SPX only); "
                             "in-sample in time for every market. Not a forward test.")
    res["cost_caveat"] = ("The 0.75 vol-point dealer spread is sealed for SPX. Replica strip cost on "
                          "real SPX chains measured 0.228 vol pts; no equivalent measurement exists "
                          "for NDX/RUT/SX5E, so their net figures inherit an unverified cost.")

    print(f"\nverdict: {verdict} | improved: {improved} | materially worse: {worse_than_slack or 'none'}")
    print(f"beats own buy-and-hold — S0: {res['beats_bh_under_s0']} | S1: {res['beats_bh_under_s1']}")
    OUT.write_text(json.dumps(res, indent=1, default=float))
    print("wrote", OUT.relative_to(REPO))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
