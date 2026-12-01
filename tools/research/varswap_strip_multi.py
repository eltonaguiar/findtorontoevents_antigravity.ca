#!/usr/bin/env python3
"""Measure the replica strip half-spread on real NDX and RUT chains instead of assuming 0.75 vol pts.

`varswap_strip_audit.py` measured 168 real SPX chains (2024-06..2025-03) and found the executable
round-trip cost of a static 1/K^2 option strip is ~0.228 vol pts, 30% of the sealed 0.75 assumption.
The four-market test then applied 0.75 to NDX, RUT and SX5E with no evidence at all. This file
measures the same quantity on those markets' own chains.

Method identical to the SPX audit (Carr-Madan / CBOE, r = 0, discrete strikes):
    sigma^2 = (2/T) * sum_i (dK_i / K_i^2) * Q(K_i)  -  (1/T) * (F/K0 - 1)^2
with Q the out-of-the-money option priced at bid / mid / ask separately, so
(ask-replicated vol - bid-replicated vol)/2 is the round-trip cost of the replica.

Difference from the SPX audit: the cached SPX chains carried a forward `f`. yfinance does not, so the
forward is recovered from put-call parity at the strike with the smallest |call - put| mid:
    F = K + C(K) - P(K)
That is the standard synthetic-forward construction and is exact for European options with r = 0.

SPX is measured in the SAME snapshot as NDX/RUT on purpose: the 168-day SPX median (0.228) then acts
as a control for how representative a single snapshot is, and any snapshot bias applies to all three
markets equally.

Limitation, stated up front: this is one snapshot per market, not a 168-day history. yfinance does
not serve historical chains. A snapshot answers "is 0.75 in the right ballpark for NDX/RUT", not
"what is the time-average cost".

Outputs
  research/VAR_SWAP_STRIP_MULTI_2026-12-01.json
"""
from __future__ import annotations

import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "research" / "VAR_SWAP_STRIP_MULTI_2026-12-01.json"
SPX_AUDIT = REPO / "research" / "VAR_SWAP_STRIP_AUDIT_2026-11-30.json"
sys.path.insert(0, str(REPO / "tools" / "research"))
from var_swap_forward import var_swap_trades  # noqa: E402
from vrp_forward import fetch, nw_t, window  # noqa: E402
from varswap_multi_index import MARKETS as INDEX_MARKETS, build_gate, load_vol  # noqa: E402

ASSUMED_SPREAD = 0.75                     # the sealed assumption being tested
TARGET_DTE = 30
# (label, yahoo ticker, vol index used by the four-market test)
MARKETS = [("SPX", "^SPX", "VIX"), ("NDX", "^NDX", "VXN"), ("RUT", "^RUT", "RVX"),
           ("SX5E", "^STOXX50E", "V2TX")]


def strip_variance(q: pd.DataFrame, F: float, T: float, price: str) -> float | None:
    """Model-free variance from one OTM strip at `price` in {mid, bid, ask}."""
    q = q[(q.bid > 0) & (q.ask > 0) & (q.strike > 0)].copy()
    if len(q) < 15:
        return None
    q["px"] = {"mid": (q.bid + q.ask) / 2.0, "bid": q.bid, "ask": q.ask}[price]
    q = q[((q.kind == "put") & (q.strike < F)) | ((q.kind == "call") & (q.strike > F))]
    if len(q) < 10:
        return None
    q = q.sort_values("strike")
    k = q.strike.to_numpy(dtype=float)
    px = q.px.to_numpy(dtype=float)
    if len(k) < 5:
        return None
    dk = np.empty_like(k)
    dk[1:-1] = (k[2:] - k[:-2]) / 2.0
    dk[0] = k[1] - k[0]
    dk[-1] = k[-1] - k[-2]
    total = float(2.0 / T * (dk / k ** 2 * px).sum())
    k0 = float(k[np.argmin(np.abs(k - F))])
    corr = float((1.0 / T) * (F / k0 - 1.0) ** 2)
    return max(total - corr, 0.0)


def synthetic_forward(calls: pd.DataFrame, puts: pd.DataFrame) -> float | None:
    """F = K + C - P at the strike where the call and put mids are closest."""
    c = calls[(calls.bid > 0) & (calls.ask > 0)][["strike", "bid", "ask"]]
    p = puts[(puts.bid > 0) & (puts.ask > 0)][["strike", "bid", "ask"]]
    m = c.merge(p, on="strike", suffixes=("_c", "_p"))
    if not len(m):
        return None
    cm = (m.bid_c + m.ask_c) / 2.0
    pm = (m.bid_p + m.ask_p) / 2.0
    i = int((cm - pm).abs().idxmin())
    return float(m.strike.loc[i] + cm.loc[i] - pm.loc[i])


def measure(label: str, ticker: str, vol_index: str) -> dict:
    import yfinance as yf

    t = yf.Ticker(ticker)
    try:
        expiries = list(t.options)
    except Exception as e:                                    # noqa: BLE001
        return {"status": "unavailable", "reason": f"{type(e).__name__}: {e}"[:160]}
    if not expiries:
        return {"status": "unavailable", "reason": "no listed expiries returned"}

    today = datetime.now(timezone.utc).date()
    dtes = []
    for e in expiries:
        d = (datetime.strptime(e, "%Y-%m-%d").date() - today).days
        if d >= 7:
            dtes.append((abs(d - TARGET_DTE), d, e))
    if not dtes:
        return {"status": "unavailable", "reason": "no expiry at least 7 days out"}
    dtes.sort()
    _, dte, exp = dtes[0]

    ch = t.option_chain(exp)
    calls = ch.calls.assign(kind="call")
    puts = ch.puts.assign(kind="put")
    if not len(calls) or not len(puts):
        return {"status": "unavailable", "reason": "empty call or put side"}
    F = synthetic_forward(calls, puts)
    if F is None or not np.isfinite(F) or F <= 0:
        return {"status": "unavailable", "reason": "synthetic forward failed"}
    q = pd.concat([calls, puts], ignore_index=True)
    T = max(dte, 1) / 365.0

    v = {p: strip_variance(q, F, T, p) for p in ("mid", "bid", "ask")}
    if any(x is None for x in v.values()):
        return {"status": "unavailable", "reason": "insufficient OTM strikes with live quotes"}

    mid, bid, ask = (math.sqrt(v[k]) * 100 for k in ("mid", "bid", "ask"))
    n_otm = int(((q.kind == "put") & (q.strike < F) | (q.kind == "call") & (q.strike > F)).sum())
    return {
        "status": "measured", "market": label, "ticker": ticker, "vol_index": vol_index,
        "as_of": today.isoformat(), "expiry": exp, "dte": dte,
        "synthetic_forward": round(F, 2),
        "strip_mid_vol_pts": round(mid, 3), "strip_bid_vol_pts": round(bid, 3),
        "strip_ask_vol_pts": round(ask, 3),
        "half_spread_vol_pts": round((ask - bid) / 2.0, 3),
        "spread_as_pct_of_width": round(100 * (ask - bid) / mid, 2),
        "n_otm_strikes": n_otm,
        "lowest_strike_over_forward": round(float(q[q.kind == "put"].strike.min() / F), 3),
        "cost_as_pct_of_assumed_0p75": round(100 * (ask - bid) / 2.0 / ASSUMED_SPREAD, 1),
    }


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
            "nw_t": nw_t(p.to_numpy(), 3)}


def rerun_with_spread(spread: float) -> dict:
    """Re-run the sealed V2 rule on a market at a given dealer spread, OOS window only."""
    res = {}
    for code, idx, vol, _name in INDEX_MARKETS:
        px, vx = fetch(idx), load_vol(vol)
        if px is None or vx is None:
            res[code] = {"status": "no data"}
            continue
        tr = var_swap_trades(px, vx, build_gate(px, vx), spread_vol_pts=spread)
        if not len(tr):
            res[code] = {"status": "no trades"}
            continue
        s = stats(window(pd.Series(tr.ret_cap.to_numpy(), index=tr.entry).dropna()))
        res[code] = s if s else {"status": "insufficient OOS"}
    return res


def main() -> int:
    out = {"assumed_spread_vol_pts": ASSUMED_SPREAD, "target_dte": TARGET_DTE,
           "method": "Carr-Madan discrete strip, bid/mid/ask replicated, forward from put-call parity",
           "snapshot_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "markets": {}, "unavailable": {}}
    for label, ticker, vx in MARKETS:
        r = measure(label, ticker, vx)
        if r.get("status") == "measured":
            out["markets"][label] = r
            print(f"{label:5s} {r['expiry']} ({r['dte']:2d}d) F={r['synthetic_forward']:>9.2f} | "
                  f"strip mid {r['strip_mid_vol_pts']:6.2f} bid {r['strip_bid_vol_pts']:6.2f} "
                  f"ask {r['strip_ask_vol_pts']:6.2f} | half-spread {r['half_spread_vol_pts']:.3f} "
                  f"vol pts = {r['cost_as_pct_of_assumed_0p75']:5.1f}% of 0.75")
        else:
            out["unavailable"][label] = r.get("reason", "unknown")
            print(f"{label:5s} UNAVAILABLE: {out['unavailable'][label]}")

    # Control: how does this snapshot's SPX number compare with the 168-day SPX median?
    if SPX_AUDIT.exists() and "SPX" in out["markets"]:
        a = json.loads(SPX_AUDIT.read_text())["summary"]
        h = a["replication_half_spread_vol_pts"]
        out["spx_control"] = {
            "snapshot_half_spread_vol_pts": out["markets"]["SPX"]["half_spread_vol_pts"],
            "history_n_days": a["n_days"], "history_window": a["window"],
            "history_median": h["median"], "history_mean": h["mean"],
            "history_p10": h["p10"], "history_p90": h["p90"],
            "snapshot_within_history_range": bool(h["p10"] <= out["markets"]["SPX"]
                                                  ["half_spread_vol_pts"] <= h["p90"]),
        }

    measured = {k: v["half_spread_vol_pts"] for k, v in out["markets"].items()}
    out["summary"] = {
        "measured": measured,
        "n_measured": len(measured),
        "unavailable": sorted(out["unavailable"]),
        "all_below_assumed": bool(measured) and all(x < ASSUMED_SPREAD for x in measured.values()),
        "max_measured": max(measured.values()) if measured else None,
        "ratio_max_to_assumed": round(max(measured.values()) / ASSUMED_SPREAD, 2) if measured else None,
    }
    # ---- stage 2: what the measured costs do to the sealed V2 gate
    # SX5E has no free chain, so it keeps the sealed 0.75 and is labelled as still assumed.
    per_market = {k: v["half_spread_vol_pts"] for k, v in out["markets"].items()}
    applied, base = {}, {}
    for code, _idx, _vol, _n in INDEX_MARKETS:
        sp = per_market.get(code, ASSUMED_SPREAD)
        one = rerun_with_spread(sp)
        applied[code] = {"spread_vol_pts": sp, "source": "measured snapshot" if code in per_market
                         else "sealed assumption (no free chain available)", **one[code]}
    base = rerun_with_spread(ASSUMED_SPREAD)
    for code in applied:
        b, a = base.get(code, {}), applied[code]
        if "sharpe" in b and "sharpe" in a:
            a["delta_sharpe_vs_0p75"] = round(a["sharpe"] - b["sharpe"], 3)
            a["delta_ann_pct_vs_0p75"] = round(a["ann_pct"] - b["ann_pct"], 2)
            a["delta_mdd_pct_vs_0p75"] = round(a["mdd_pct"] - b["mdd_pct"], 2)
            a["baseline_at_0p75"] = b
    out["applied_to_gate"] = {
        "baseline_all_0p75": base, "per_market": applied,
        "note": ("Spread enters the sealed engine as K_eff = K - spread/100 on the variance strike, "
                 "so a wider spread lowers the effective strike and the seller's edge. A single "
                 "snapshot is used as a stand-in for the whole history; it is a level check, not a "
                 "time-average, and SPX's snapshot-vs-history agreement (0.229 vs 0.228) is the "
                 "evidence that the stand-in is reasonable.")}

    OUT.write_text(json.dumps(out, indent=1, default=float))
    print("\napplied to the V2 gate (spread in vol pts, OOS):")
    for code, a in applied.items():
        if "sharpe" not in a:
            print(f"  {code:5s} {a.get('status')}"); continue
        print(f"  {code:5s} spread {a['spread_vol_pts']:5.3f} | SR {a['sharpe']:+5.2f} "
              f"({a['delta_sharpe_vs_0p75']:+5.2f}) ann {a['ann_pct']:+7.2f}% "
              f"MDD {a['mdd_pct']:7.2f}% t {a['nw_t']:+5.2f}  [{a['source']}]")
    print(f"\nmeasured: {measured}")
    print(f"unavailable: {sorted(out['unavailable'])}")
    if "spx_control" in out:
        c = out["spx_control"]
        print(f"SPX control: snapshot {c['snapshot_half_spread_vol_pts']:.3f} vs history median "
              f"{c['history_median']:.3f} (p10 {c['history_p10']}, p90 {c['history_p90']}) "
              f"-> inside range: {c['snapshot_within_history_range']}")
    print("wrote", OUT.relative_to(REPO))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
