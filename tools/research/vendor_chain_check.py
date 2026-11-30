#!/usr/bin/env python3
"""Independent out-of-sample check of the C5 re-pricing using two OTHER vendors' real chains.

The skew surface in `tools/research/spx_chain_repricing.py` was fitted on gar-c/OptionData chains
covering 2024-06-03 -> 2025-03-13. Both dates checked here fall outside that window and come from
different vendors, so neither the level nor the shape of the smile has been seen by the fit.

  ORATS             free public sample, 2024-01-03, SPX puts, bid/ask/mid IV per strike
  CBOE DataShop     free public sample, 2023-08-25, ^SPX puts at the 15:45 snapshot with IV/greeks

For each day: rebuild the C5 strikes from that day's VIX, snap to listed strikes, take the real
executable credit (sell the short at its bid, buy the wing at its ask), and compare against
  (a) the prereg model  (VIX +2 / +5),
  (b) the fitted surface from the gar-c calibration.

Outputs
  research/VENDOR_CHAIN_CHECK_2026-11-30.json
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
CACHE = REPO / "data" / "cache" / "spx_chain" / "samples"
OUT = REPO / "research" / "VENDOR_CHAIN_CHECK_2026-11-30.json"
FITSRC = REPO / "research" / "SPX_CHAIN_REPRICING_2026-11-30.json"
sys.path.insert(0, str(REPO / "tools" / "research"))
from vrp_forward import bs_put, fetch  # noqa: E402

SKEW_BASE = (0.020, 0.050)


def reprice(df: pd.DataFrame, day: str, S: float, vix_d: pd.Series,
            fit_short: list, fit_wing: list, skew_d: pd.Series) -> dict | None:
    df = df.copy()
    day_ts = pd.Timestamp(day)
    df["dte"] = (df["exp"] - day_ts).dt.days
    avail = sorted(int(x) for x in df.dte.unique() if 18 <= x <= 45)
    if not avail:
        return None
    dte = min(avail, key=lambda k: abs(k - 30))
    ch = df[df.dte == dte]
    ch = ch[(ch.bid > 0) & (ch.iv > 0.01) & (ch.iv < 3.0)].sort_values("strike")
    if len(ch) < 12:
        return None
    T = dte / 365.0
    V = float(vix_d.asof(day_ts))
    s = V / 100.0
    sk = float(skew_d.asof(day_ts))

    K1 = S * math.exp(-0.5 * s ** 2 * T - 0.75 * s * math.sqrt(T))
    K2 = S * math.exp(-0.5 * s ** 2 * T - 2.00 * s * math.sqrt(T))
    snap = lambda K: ch.loc[int((ch.strike - K).abs().idxmin())]  # noqa: E731
    r1, r2 = snap(K1), snap(K2)
    if r1.bid <= 0 or r2.ask <= 0:
        return None

    real = float(r1.bid) - float(r2.ask)                     # executable
    mid = float(r1.iv) and ((float(r1.bid) + float(r1.ask)) / 2
                            - (float(r2.bid) + float(r2.ask)) / 2)
    prereg = bs_put(S, r1.strike, T, s + SKEW_BASE[0]) - bs_put(S, r2.strike, T, s + SKEW_BASE[1])
    x = np.array([1.0, V, sk - 100.0])
    fitted = (bs_put(S, r1.strike, T, s + float(np.dot(fit_short, x)) / 100.0)
              - bs_put(S, r2.strike, T, s + float(np.dot(fit_wing, x)) / 100.0))
    width = float(r1.strike) - float(r2.strike)
    if width <= 0:
        return None
    return {
        "day": day, "spot": round(S, 2), "vix": round(V, 2), "skew_index": round(sk, 2),
        "dte": dte, "n_strikes_used": int(len(ch)),
        "K1": float(r1.strike), "K2": float(r2.strike), "width": round(width, 2),
        "iv_short_pct": round(float(r1.iv) * 100, 2),
        "iv_wing_pct": round(float(r2.iv) * 100, 2),
        "short_skew_vol_pts": round(float(r1.iv) * 100 - V, 2),
        "wing_skew_vol_pts": round(float(r2.iv) * 100 - V, 2),
        "real_credit_usd": round(real, 2),
        "real_mid_credit_usd": round(mid, 2),
        "real_credit_pct_width": round(100 * real / width, 2),
        "prereg_credit_usd": round(prereg, 2),
        "real_over_prereg_pct": round(100 * (real / prereg - 1), 1) if prereg > 0 else None,
        "fitted_credit_usd": round(fitted, 2),
        "fitted_over_real_pct": round(100 * (fitted / real - 1), 1) if real > 0 else None,
        "bid_ask_cost_usd": round(mid - real, 2),
    }


def main() -> int:
    if not FITSRC.exists():
        print(f"FATAL: run tools/research/spx_chain_repricing.py first ({FITSRC})")
        return 2
    fit = json.loads(FITSRC.read_text())["skew_fit"]
    fs, fw = fit["short"]["coef"], fit["wing"]["coef"]
    vix_d, skew_d = fetch("^VIX"), fetch("^SKEW")
    if vix_d is None or skew_d is None:
        print("FATAL: ^VIX / ^SKEW unavailable")
        return 2

    out = {"fits_used": {"short": fs, "wing": fw},
           "calibration_window": "2024-06-03 -> 2025-03-13 (gar-c/OptionData)", "days": []}

    # ---- ORATS, 2024-01-03
    f = CACHE / "orats_SPX_20240103.csv"
    if f.exists():
        o = pd.read_csv(f)
        o["exp"] = pd.to_datetime(o.expirDate, format="%m/%d/%Y")
        o = o.rename(columns={"strike": "strike", "pBidPx": "bid", "pAskPx": "ask", "pMidIv": "iv"})
        S = float(o.spot_px.dropna().iloc[0])
        r = reprice(o, "2024-01-03", S, vix_d, fs, fw, skew_d)
        if r:
            r["vendor"] = "ORATS"; r["source"] = "s3.amazonaws.com/assets.orats.com/ORATS_SMV_Strikes_20240103.zip"
            out["days"].append(r)

    # ---- CBOE DataShop, 2023-08-25 (^SPX, 15:45 snapshot)
    f = CACHE / "cboe_SPX_20230825.csv"
    if f.exists():
        c = pd.read_csv(f)
        c = c.rename(columns={"expiration": "exp", "strike": "strike",
                              "bid_1545": "bid", "ask_1545": "ask",
                              "implied_volatility_1545": "iv"})
        c["exp"] = pd.to_datetime(c["exp"])
        S = float(pd.to_numeric(c.get("active_underlying_price_1545"), errors="coerce")
                  .dropna().iloc[0])
        r = reprice(c, "2023-08-25", S, vix_d, fs, fw, skew_d)
        if r:
            r["vendor"] = "CBOE DataShop"; r["source"] = "datashop.cboe.com/download/sample/217"
            out["days"].append(r)

    if not out["days"]:
        print("no vendor sample days available - see updates/2026-11-30-spx-chain-repricing.md")
        return 1

    d = pd.DataFrame(out["days"])
    out["summary"] = {
        "n_days": int(len(d)),
        "real_over_prereg_pct_mean": round(float(d.real_over_prereg_pct.mean()), 1),
        "fitted_over_real_pct_mean": round(float(d.fitted_over_real_pct.mean()), 1),
        "all_negative_vs_prereg": bool((d.real_over_prereg_pct < 0).all()),
        "note": "out-of-sample for both the vendor and the date: neither chain was in the gar-c fit",
    }
    OUT.write_text(json.dumps(out, indent=1, default=float))

    print(f"{'vendor':14s} {'day':12s} {'VIX':>6s} {'K1':>7s} {'K2':>7s} {'real':>7s} "
          f"{'prereg':>7s} {'vs pre':>8s} {'fitted':>7s} {'vs real':>8s}")
    for r in out["days"]:
        print(f"{r['vendor']:14s} {r['day']:12s} {r['vix']:6.2f} {r['K1']:7.0f} {r['K2']:7.0f} "
              f"{r['real_credit_usd']:7.2f} {r['prereg_credit_usd']:7.2f} "
              f"{r['real_over_prereg_pct']:+7.1f}% {r['fitted_credit_usd']:7.2f} "
              f"{r['fitted_over_real_pct']:+7.1f}%")
    print(json.dumps(out["summary"], indent=1))
    print("wrote", OUT.relative_to(REPO))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
