#!/usr/bin/env python3
"""
forex_family_engine.py -- FOREX new-family backtest panel (hub-identical engine).

Families:
  F1 G10 carry            : long high-carry vs short low-carry currency basket, 21-session hold
  F2 FX momentum 12/1 + PPP value composite
  F3 vol-targeted long-USD vs high-carry regime-gated

Hub-identical conventions (matches research/hermes_edge_lab/gates_audit3/vol_engine.py):
  - Signal computed on close of day t using data through close t; ENTRY at OPEN of t+1.
  - One position at a time (single-position guard).
  - Stop-first intraday tie-break if a stop is defined; time exit at close after max_hold sessions.
  - Cost: 5 bps per side per leg (0.0005/fill); per-leg round trip = 10 bps.
  - PnL per closed trade in %. Stats: n, mean net %, t_cl (entry-date clustered), PF (net),
    win rate, IS/OOS split on ENTRY DATE at 2024-01-01. IS 2019-01..2023-12, OOS 2024-01..now.
  - Deterministic. Cached files only. No downloads, no fabrication.

Data (cached only):
  /home/eaguiar2015/findtorontoevents_antigravity.ca/data/cache/hub_scan/<PAIR>_1d.csv
  /home/eaguiar2015/findtorontoevents_antigravity.ca/data/cache/fred/DFF.csv  (US Fed funds; high-carry regime proxy)
"""
from __future__ import annotations
import os, json, math
import pandas as pd
import numpy as np

BASE = "/home/eaguiar2015/findtorontoevents_antigravity.ca"
HUB = os.path.join(BASE, "data/cache/hub_scan")
FRED = os.path.join(BASE, "data/cache/fred")
OUT = os.path.join(BASE, "research/hermes_edge_lab/gates_audit4")

COST_PER_SIDE = 5.0 / 10000.0      # 5 bps per fill
RT_COST = 2 * COST_PER_SIDE          # 10 bps per leg round trip
OOS_CUT = pd.Timestamp("2024-01-01")
IS_START = pd.Timestamp("2019-01-01")
LAST = pd.Timestamp("2026-12-04")

# G10 non-USD currencies quoted as USD-per-base (invert USD_IS_BASE pairs)
PAIRS = {
    "EUR": (os.path.join(HUB, "EURUSD=X_1d.csv"), False),
    "GBP": (os.path.join(HUB, "GBPUSD=X_1d.csv"), False),
    "AUD": (os.path.join(HUB, "AUDUSD=X_1d.csv"), False),
    "NZD": (os.path.join(HUB, "NZDUSD=X_1d.csv"), False),
    "JPY": (os.path.join(HUB, "USDJPY=X_1d.csv"), True),
    "CHF": (os.path.join(HUB, "USDCHF=X_1d.csv"), True),
    "CAD": (os.path.join(HUB, "USDCAD=X_1d.csv"), True),
    "SEK": (os.path.join(HUB, "USDSEK=X_1d.csv"), True),
    "NOK": (os.path.join(HUB, "USDNOK=X_1d.csv"), True),
}

def load_pair(path, invert):
    df = pd.read_csv(path, parse_dates=["Date"])
    df = df.sort_values("Date").drop_duplicates("Date").reset_index(drop=True)
    df = df[["Date", "open", "high", "low", "close"]]
    df = df.dropna(subset=["close"])
    s = df.set_index("Date")["close"]
    return (1.0 / s) if invert else s

def load_dff():
    df = pd.read_csv(os.path.join(FRED, "DFF.csv"), parse_dates=["observation_date"])
    return df.set_index("observation_date")["DFF"]

def _norm(df):
    """Case-insensitive column rename: date->Date, adj_close/Adj Close->close if no plain close."""
    m = {str(c).lower().strip(" \r"): c for c in df.columns}
    df = df.rename(columns={m["date"]: "Date"})
    for col in ["open", "high", "low", "close"]:
        if col not in df.columns and "adj_" + col in m:
            df = df.rename(columns={m["adj_" + col]: col})
    return df

def build_spot():
    """USD-per-base close per currency on union calendar; plus OHLC in USD-per-base."""
    pts = {}
    for c, (path, inv) in PAIRS.items():
        df = pd.read_csv(path)
        df = _norm(df)
        df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
        df = df.sort_values("Date").drop_duplicates("Date").reset_index(drop=True)
        for col in ["open", "high", "low", "close"]:
            df[col] = pd.to_numeric(df[col], errors="coerce")
        close = df.set_index("Date")["close"]
        if inv:
            for col in ["open", "high", "low", "close"]:
                df[col] = 1.0 / df[col]
        df = df.set_index("Date")[["open", "high", "low", "close"]]
        pts[c] = df
    U = pd.DatetimeIndex(sorted(set().union(*[set(d.index) for d in pts.values()])))
    S = pd.DataFrame({c: pts[c]["close"].reindex(U) for c in pts})
    O = pd.DataFrame({c: pts[c]["open"].reindex(U) for c in pts})
    return U, S, O

# ------------------------------------------------------------------ stats
def compute_stats(trades):
    if not trades:
        return {"n": 0, "mean": None, "t_cl": None, "pf": None, "win_rate": None,
                "n_cl": 0, "max_dd_pct": None, "first_entry": None, "last_entry": None}
    df = pd.DataFrame(trades)
    pnl = df["pnl"].astype(float)
    n = int(len(df))
    mean = float(pnl.mean())
    cl = df.groupby("entry_date")["pnl"].mean()
    n_cl = int(len(cl))
    mean_cl = float(cl.mean())
    sd_cl = float(cl.std(ddof=1)) if n_cl >= 2 else float("nan")
    t_cl = float(mean_cl / (sd_cl / math.sqrt(n_cl))) if (n_cl >= 2 and sd_cl > 0) else float("nan")
    pos_sum = float(pnl[pnl > 0].sum())
    neg_sum = float(-pnl[pnl < 0].sum())
    if neg_sum > 0:
        pf = pos_sum / neg_sum
    elif pos_sum > 0:
        pf = float("inf")
    else:
        pf = float("nan")
    win = float((pnl > 0).mean())
    # max drawdown on compounded cumulative net curve, ordered by exit date
    eq = 1.0; peak = 1.0; mdd = 0.0
    for _, r in df.sort_values("exit_date").iterrows():
        eq *= (1.0 + float(r["pnl"]) / 100.0)
        if eq > peak:
            peak = eq
        dd = (peak - eq) / peak * 100.0
        if dd > mdd:
            mdd = dd
    return {"n": n, "mean": mean, "t_cl": t_cl, "pf": pf, "win_rate": win,
            "n_cl": n_cl, "max_dd_pct": mdd,
            "first_entry": str(pd.Timestamp(df["entry_date"].min()).date()),
            "last_entry": str(pd.Timestamp(df["entry_date"].max()).date())}

def verdict(st):
    n, mean, t, pf = st["n"], st.get("mean"), st.get("t_cl"), st.get("pf")
    if mean is None:
        return "BLOCKED"
    if mean <= 0 and n >= 30:
        return "ELIMINATED"
    if n >= 100 and mean > 0 and t is not None and t >= 2 and pf is not None and pf >= 1.2:
        return "CANDIDATE"
    return "ACCUMULATING"

# ------------------------------------------------------------------ F2: momentum 12/1 + PPP value composite
def f2(U, S, O):
    L = np.log(S)
    mom = S.shift(21) / S.shift(252) - 1.0
    lmean = L.rolling(1260).mean()
    lstd = L.rolling(1260).std()
    val = -(L - lmean) / lstd
    # cross-sectional z per date
    def crossz(df):
        m = df.mean(axis=1, skipna=True)
        s = df.std(axis=1, skipna=True)
        return df.sub(m, axis=0).div(s, axis=0)
    z_mom = crossz(mom)
    z_val = crossz(val)
    comp = z_mom + z_val
    eligible = comp.notna().sum(axis=1) >= 6
    idx = U[eligible.values]
    trades = []
    pos = None
    n = len(U)
    for i in range(n):
        if pos is not None:
            # time exit at close after 21 sessions
            pos["hold"] += 1
            if pos["hold"] >= 21:
                d = U[i]
                top, bot = pos["top"], pos["bot"]
                long_exit = S.loc[d, top]
                short_exit = S.loc[d, bot]
                long_net = (long_exit / pos["long_entry"] - 1.0) * 100.0 - RT_COST * 100.0
                short_net = (pos["short_entry"] / short_exit - 1.0) * 100.0 - RT_COST * 100.0
                pnl = (long_net + short_net) / 2.0
                trades.append({"entry_date": pos["entry_date"], "exit_date": d,
                              "pnl": pnl, "side": f"LONG {top} / SHORT {bot}"})
                pos = None
        if pos is None and i + 1 < n:
            d = U[i]
            if not eligible.iloc[i]:
                continue
            next_d = U[i + 1]
            if next_d < IS_START:
                continue
            row = comp.loc[d]
            good = row.dropna()
            if len(good) < 6:
                continue
            ranked = good.sort_values(ascending=False)
            top = ranked.index[0]
            bot = ranked.index[-1]
            next_d = U[i + 1]
            long_entry = O.loc[next_d, top]
            short_entry = O.loc[next_d, bot]
            if math.isnan(long_entry) or math.isnan(short_entry):
                continue
            pos = {"entry_date": next_d, "top": top, "bot": bot,
                   "long_entry": long_entry, "short_entry": short_entry, "hold": 0}
    return trades, {"signal": "composite = cross-sectional z(12/1 momentum) + z(PPP value proxy); "
                             "LONG top-ranked currency, SHORT bottom-ranked; 21-session hold; no stop"}

# ------------------------------------------------------------------ F3: vol-targeted long-USD, high-carry regime-gated
def f3(U, S, O):
    dff = load_dff().reindex(U)
    dff_med = dff.rolling(252, min_periods=60).median()
    regime = (dff > dff_med).fillna(False)   # high-carry regime proxy: USD funding above trailing 252d median
    ret = S.pct_change()
    basket = ret.mean(axis=1, skipna=True)
    rv = basket.rolling(21).std() * math.sqrt(252)
    scale = (0.08 / rv).clip(0.25, 3.0)
    trades = []
    pos = None
    n = len(U)
    for i in range(n):
        if pos is not None:
            pos["hold"] += 1
            if pos["hold"] >= 21:
                d = U[i]
                legs = []
                for c in S.columns:
                    sl_exit = S.loc[d, c]
                    leg = (pos["entry"][c] / sl_exit - 1.0) * 100.0 - RT_COST * 100.0
                    legs.append(leg)
                pnl = float(np.mean(legs)) * pos["scale"]
                trades.append({"entry_date": pos["entry_date"], "exit_date": d,
                              "pnl": pnl, "side": "LONG USD vs G10 basket (vol-scaled)"})
                pos = None
        if pos is None and i + 1 < n:
            d = U[i]
            if not bool(regime.iloc[i]):
                continue
            next_d = U[i + 1]
            if next_d < IS_START:
                continue
            scl = scale.iloc[i]
            if math.isnan(scl):
                continue
            next_d = U[i + 1]
            entry = {}
            ok = True
            for c in S.columns:
                e = O.loc[next_d, c]
                if math.isnan(e):
                    ok = False
                    break
                entry[c] = e
            if not ok:
                continue
            pos = {"entry_date": next_d, "entry": entry, "hold": 0, "scale": scl}
    return trades, {"signal": "LONG USD vs equal-weight G10 basket (short 9 non-USD ccys) when USD-funding "
                             "high-carry regime proxy true (DFF > trailing 252d median); position scaled by "
                             "0.08/realized-21d-vol (clip 0.25-3.0); 21-session hold; no stop"}

# ------------------------------------------------------------------ main
def main():
    os.makedirs(OUT, exist_ok=True)
    U, S, O = build_spot()
    cache_files = {
        "fx_pairs": [v[0] for v in PAIRS.values()],
        "dff": os.path.join(FRED, "DFF.csv"),
    }
    specs = []
    # ---- F1: G10 carry -> BLOCKED (no cached per-pair rate differentials; hub precedent FX-01)
    f1_trades = []
    f1 = {"id": "F1_G10_carry", "verdict": "BLOCKED", "n": 0,
          "t": None, "pf": None, "oos_net_pct": None, "max_dd_pct": None,
          "cache_files_used": cache_files["fx_pairs"] + [cache_files["dff"]],
          "engine_script": "research/hermes_edge_lab/gates_audit4/forex_family_engine.py",
          "note": "BLOCKED: per-pair interest-rate differentials not in cache (hub row FX-01 "
                   "carry_long_high_yield is BLOCKED_ON_DATA for the same reason). G10 pair spot cache "
                   "verified present; only USD FRED rates (DFF/DGS*) cached; no foreign short-rate series.",
          "method": "long high-carry vs short low-carry G10 basket, 21-session hold, 5bps/side; "
                    "cannot rank carry without rate differentials."}
    specs.append(f1)

    # ---- F2
    f2_trades, f2_method = f2(U, S, O)
    f2_st_all = compute_stats(f2_trades)
    is_t = [t for t in f2_trades if pd.Timestamp(t["entry_date"]) < OOS_CUT]
    oos_t = [t for t in f2_trades if pd.Timestamp(t["entry_date"]) >= OOS_CUT]
    f2_is = compute_stats(is_t)
    f2_oos = compute_stats(oos_t)
    specs.append({"id": "F2_momentum12_1_PPP_value_composite",
                  "verdict": verdict(f2_st_all),
                  "n": f2_st_all["n"],
                  "t": f2_st_all["t_cl"],
                  "pf": f2_st_all["pf"],
                  "oos_net_pct": f2_oos["mean"],
                  "max_dd_pct": f2_st_all["max_dd_pct"],
                  "cache_files_used": cache_files["fx_pairs"],
                  "engine_script": "research/hermes_edge_lab/gates_audit4/forex_family_engine.py",
                  "note": "composite = x-sectional z(12/1 momentum: close[t-21]/close[t-252]-1) + "
                          "z(PPP value proxy: -zscore(log spot vs trailing 1260-session mean)); "
                          "LONG top-ranked ccy / SHORT bottom-ranked ccy; 21-session hold; no stop; "
                          "5bps/side/leg.",
                  "method": f2_method["signal"],
                  "IS": f2_is, "OOS": f2_oos})

    # ---- F3
    f3_trades, f3_method = f3(U, S, O)
    f3_st_all = compute_stats(f3_trades)
    is_t3 = [t for t in f3_trades if pd.Timestamp(t["entry_date"]) < OOS_CUT]
    oos_t3 = [t for t in f3_trades if pd.Timestamp(t["entry_date"]) >= OOS_CUT]
    f3_is = compute_stats(is_t3)
    f3_oos = compute_stats(oos_t3)
    specs.append({"id": "F3_vol_targeted_long_USD_high_carry_regime_gated",
                  "verdict": verdict(f3_st_all),
                  "n": f3_st_all["n"],
                  "t": f3_st_all["t_cl"],
                  "pf": f3_st_all["pf"],
                  "oos_net_pct": f3_oos["mean"],
                  "max_dd_pct": f3_st_all["max_dd_pct"],
                  "cache_files_used": cache_files["fx_pairs"] + [cache_files["dff"]],
                  "engine_script": "research/hermes_edge_lab/gates_audit4/forex_family_engine.py",
                  "note": "LONG USD vs equal-weight G10 basket when high-carry regime proxy true "
                          "(DFF > trailing 252d median); vol-scaled position (scale 0.08/rv21d, clip "
                          "0.25-3.0); 21-session hold; no stop; 5bps/side/leg.",
                  "method": f3_method["signal"],
                  "IS": f3_is, "OOS": f3_oos})

    payload = {"meta": {"engine": "forex_family_engine.py", "host": "eltonsgx10",
                        "last_data_date": "2026-12-04", "oos_cut": "2024-01-01 (entry date)",
                        "is_range": "2019-01-01..2023-12-31", "oos_range": "2024-01-01..2026-12-04",
                        "cost_bps_per_side": 5, "cost_bps_per_leg_rt": 10,
                        "fx_convention": "spot only, USD-per-base (USD_IS_BASE pairs inverted); "
                                         "no swap/funding accrual; PnL is price-only",
                        "gate": "CANDIDATE iff n>=100 & t_cl>=2 & PF>=1.2 & mean net>0 (IS+OOS); "
                                "mean net<=0 @ n>=30 -> ELIMINATED; else ACCUMULATING; BLOCKED on missing data"},
               "cache_files": cache_files,
               "specs": specs}
    with open(os.path.join(OUT, "forex_family_results.json"), "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2, default=str)

    # ---- panel md
    lines = []
    lines.append("# FOREX Family Panel — gates_audit4")
    lines.append("")
    lines.append("Engine: `research/hermes_edge_lab/gates_audit4/forex_family_engine.py` (hub-identical: "
                 "signal at close t, entry open t+1, one position at a time, stop-first tie-break, time "
                 "exit at close after 21 sessions, cost 5 bps per side per leg).")
    lines.append("")
    lines.append("- Last data date: 2026-12-04 (cached hub_scan FX dailies + FRED DFF)")
    lines.append("- IS: 2019-01-01..2023-12-31; OOS: 2024-01-01..2026-12-04 (split on entry date)")
    lines.append("- FX convention: spot-only, USD-per-base (USD_IS_BASE pairs inverted); price-only PnL; "
                 "no swap/funding accrual; cost 5 bps/side/leg (10 bps round trip per leg).")
    lines.append("- Metrics: n = closed trades; t = t_cl (entry-date clustered); PF on net PnL; "
                 "OOS-net = mean net %/trade in OOS; maxDD = max drawdown % of compounded net equity.")
    lines.append("")
    lines.append("## F1 — G10 carry (long high-carry vs short low-carry basket, 21-session hold) — **BLOCKED**")
    lines.append("")
    lines.append("Per-pair interest-rate differentials are **not in cache** (only USD FRED rates: "
                 "`data/cache/fred/DFF.csv`, DGS*). The hub's own FX carry row `FX-01 "
                 "carry_long_high_yield` is `BLOCKED_ON_DATA` for exactly this reason. G10 pair spot "
                 "cache verified present under `data/cache/hub_scan/`. Carry cannot be ranked without "
                 "rate differentials; no downloads/fabrication allowed -> BLOCKED.")
    lines.append("")
    for sp in specs[1:]:
        tag = sp["id"]
        lines.append(f"## {tag}")
        lines.append("")
        lines.append(f"- Verdict: **{sp['verdict']}**")
        lines.append(f"- n={sp['n']}, mean net %/trade={sp['mean'] if 'mean' in sp else ''}, "
                     f"t_cl={sp['t']}, PF={sp['pf']}, maxDD%={sp['max_dd_pct']}")
        lines.append(f"- OOS: n={sp['OOS']['n']}, mean net%={sp['OOS']['mean']}, t_cl={sp['OOS']['t_cl']}")
        lines.append(f"- IS: n={sp['IS']['n']}, mean net%={sp['IS']['mean']}, t_cl={sp['IS']['t_cl']}")
        lines.append(f"- Method: {sp['note']}")
        lines.append("- Cache files: " + ", ".join(sp["cache_files_used"]))
        lines.append("")
    with open(os.path.join(OUT, "forex_family_panel.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    for sp in specs:
        st = sp
        o = sp.get("OOS", {})
        oos_mean = f"{o.get('mean'):.4f}" if o.get("mean") is not None else "  -"
        print(f"{sp['id']:42s} {sp['verdict']:12s} n={sp['n']:5d} t={str(sp['t'])[:6]:6s} "
              f"pf={str(sp['pf'])[:6]:6s} oos_net={oos_mean} maxdd={sp['max_dd_pct']}")
    print("wrote", os.path.join(OUT, "forex_family_results.json"))
    print("wrote", os.path.join(OUT, "forex_family_panel.md"))

if __name__ == "__main__":
    main()
