#!/usr/bin/env python3
"""Sell the variance swap directly: receive VIX^2, pay realised variance.

Why this test exists
--------------------
C5/C6 (tools/research/vrp_forward.py) sold a 1-month SPY put spread, and were refuted once the
credit was calibrated to what the live chain actually quotes. That structure pays for the put wing
twice over:

  1. it BUYS the ~2-sigma wing at the richest point of the smile (live 2026-11-30 chain: the 643
     put trades at 29.80 vol against a VIX of 22.08, i.e. +7.7 vol points), and
  2. it SELLS the ~0.75-sigma leg at a strike whose implied vol is already lifted by that same
     skew, while forgoing every other part of the premium (calls, the near-ATM body, the upside).

VIX^2 is by construction the model-free fair strike of a 30-day variance swap: the CBOE calculation
IS a discretised variance-swap replication over the whole strip. So a variance swap integrates the
smile exactly once, at fair value. If the put spread failed only because of the wing, selling the
variance swap recovers the premium; if it fails too, the wing was not the problem and the tail is.

Protocol: research/VAR_SWAP_PREREG_2026-11-30.md (sealed before the OOS window was read; §10 records
the two deviations taken after the first run — GK withdrawn, additive capital drawdown).

Outputs
  research/VAR_SWAP_FORWARD_2026-11-30.json   every number in the report
  research/var_swap_ledger.jsonl              prospective ticket, status=pending
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
CACHE = REPO / "data" / "cache" / "vol"
OUT = REPO / "research" / "VAR_SWAP_FORWARD_2026-11-30.json"
LEDGER = REPO / "research" / "var_swap_ledger.jsonl"
PARENT = REPO / "research" / "VRP_FORWARD_2026-11-30.json"
sys.path.insert(0, str(REPO / "tools" / "research"))

from risk_metrics import perf  # noqa: E402
from vrp_forward import (  # noqa: E402
    bs_put, chain_quote, dsr, fetch, fetch_chain_smile, month_ends, nw_t,
    smile_skew, window, window_is, _CHAIN,
)

IS_END = "2019-12-31"
OOS_START = "2020-01-01"
OOS_END = "2026-11-30"

SPREAD_BASE = 0.75                       # vol points of dealer bid-ask, sealed in the prereg
SPREAD_GRID = [0.0, 0.25, 0.75, 1.5, 3.0]
RV_STRESS = [1.00, 1.10, 1.25, 1.50]     # seller-adverse realised-variance stress (prereg §10)
CAPITAL_MULT = 1.5                       # capital = 1.5*K = loss if realised vol doubles
MIN_TRADING_DAYS = 10


# ---- data ---------------------------------------------------------------------------------
def load_ohlc(ticker: str = "^GSPC") -> pd.DataFrame | None:
    """Daily OHLC, cached. Used only for the flagged Garman-Klass diagnostic (prereg §10)."""
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / f"{ticker.replace('^', '')}_ohlc_1d.csv"
    if f.exists():
        d = pd.read_csv(f)
        d["date"] = pd.to_datetime(d["date"], utc=True, errors="coerce")
        d = d.dropna(subset=["date"]).set_index("date").sort_index()
        d.index = d.index.tz_convert(None).normalize()
        d = d[["open", "high", "low", "close"]].astype(float)
        if len(d) > 250:
            return d
    import yfinance as yf
    try:
        raw = yf.download(ticker, start="2004-01-01", progress=False, auto_adjust=False)
    except Exception as e:                                       # pragma: no cover - network
        print(f"  ! ohlc {ticker}: {type(e).__name__}: {e}")
        return None
    if raw is None or len(raw) == 0:
        print(f"  ! ohlc {ticker}: empty")
        return None

    def col(name: str) -> pd.Series:
        c = raw[name]
        if isinstance(c, pd.DataFrame):
            c = c.iloc[:, 0]
        return pd.Series(np.asarray(c, dtype=float).ravel(), index=pd.DatetimeIndex(raw.index))

    d = pd.DataFrame({"open": col("Open"), "high": col("High"),
                      "low": col("Low"), "close": col("Close")}).dropna().sort_index()
    d.index = d.index.tz_convert(None).normalize() if d.index.tz is not None else d.index.normalize()
    d = d[~d.index.duplicated(keep="last")]
    out = d.reset_index()
    out.columns = ["date", "open", "high", "low", "close"]
    out["date"] = pd.to_datetime(out["date"]).dt.strftime("%Y-%m-%d")
    out.to_csv(f, index=False)
    return d


# ---- realised variance --------------------------------------------------------------------
def rv_close(px: pd.Series, t0: pd.Timestamp, t1: pd.Timestamp) -> float:
    """Annualised realised variance, close-to-close, over the trading days in (t0, t1]."""
    seg = px.loc[(px.index > t0) & (px.index <= t1)]
    if len(seg) < MIN_TRADING_DAYS + 1:
        return float("nan")
    r = np.log(seg).diff().dropna()
    return float(252.0 * (r ** 2).mean())


def rv_garman_klass(ohlc: pd.DataFrame, t0: pd.Timestamp, t1: pd.Timestamp) -> float:
    """Annualised Garman-Klass variance. DIAGNOSTIC ONLY — see prereg §10.

    Yahoo's ^GSPC open frequently equals the prior close, so ln(C/O) spans the overnight gap while
    ln(H/L) does not; the identity then returns ~0.575x the close-to-close variance.
    """
    seg = ohlc.loc[(ohlc.index > t0) & (ohlc.index <= t1)]
    if len(seg) < MIN_TRADING_DAYS:
        return float("nan")
    hl = np.log(seg["high"] / seg["low"])
    co = np.log(seg["close"] / seg["open"])
    gk = 0.5 * hl ** 2 - (2.0 * math.log(2.0) - 1.0) * co ** 2
    return float(252.0 * gk.clip(lower=0.0).mean())


# ---- statistics ---------------------------------------------------------------------------
def additive_mdd(x: pd.Series) -> float:
    """Peak-to-trough of the CUMULATIVE (additive) return, in units of x.

    A var-swap month can lose more than the posted capital, so compounding 1+r flips the equity
    curve negative and makes the drawdown meaningless. Additive accumulation records the ruin.
    """
    c = np.cumsum(np.asarray(x, dtype=float))
    peak = np.maximum.accumulate(c)
    return float((c - peak).min())


def quick(p: pd.Series, ppy: int = 12) -> dict:
    """Sharpe + ADDITIVE annual return + additive drawdown.

    Used wherever a single month can exceed -100% (wide dealer spreads push low-K months past
    ruin), so that compounding cannot produce a negative equity curve and a NaN annualisation.
    """
    p = pd.Series(p, dtype=float).dropna()
    if len(p) < 12 or p.std(ddof=1) == 0:
        return {}
    return {"n": int(len(p)),
            "sharpe": float(p.mean() / p.std(ddof=1) * math.sqrt(ppy)),
            "ann_return_pct": float(p.mean() * ppy * 100),
            "mdd_additive_pct": additive_mdd(p) * 100,
            "hit_rate": float((p > 0).mean())}


# ---- the structure ------------------------------------------------------------------------
def var_swap_trades(px: pd.Series, vix: pd.Series, gate: pd.Series | None = None,
                    spread_vol_pts: float = SPREAD_BASE,
                    side: int = 1, ohlc: pd.DataFrame | None = None) -> pd.DataFrame:
    """Monthly 1-month SPX variance swap. side=+1 short (receive K^2), side=-1 long.

    Everything except `rv_*` is known at t0; the realised variance is the outcome, used only for
    evaluation.
    """
    me = month_ends(px[(px.index >= "2007-01-01") & (px.index <= OOS_END)])
    rows = []
    for i in range(len(me) - 1):
        t0, t1 = me[i], me[i + 1]
        if t0 not in vix.index or t1 not in px.index:
            continue
        K = float(vix[t0]) / 100.0
        if not (0.02 < K < 3.0):
            continue
        K_eff = K - spread_vol_pts / 100.0
        if K_eff <= 0.02:
            continue
        traded = 1
        if gate is not None and float(gate.reindex([t0]).ffill().fillna(0.0).iloc[0]) <= 0:
            traded = 0
        rvc = rv_close(px, t0, t1)
        if not np.isfinite(rvc):
            continue
        rvg = rv_garman_klass(ohlc, t0, t1) if ohlc is not None else float("nan")
        pi = side * (K_eff ** 2 - rvc) / (2.0 * K_eff) if traded else 0.0
        rows.append({
            "entry": t0, "expiry": t1, "traded": traded, "K": K, "K_eff": K_eff,
            "variance_strike": K ** 2, "variance_strike_eff": K_eff ** 2,
            "rv_close": rvc, "rv_gk": rvg,
            "rv_close_vol_pts": math.sqrt(rvc) * 100 if rvc > 0 else float("nan"),
            "rv_gk_vol_pts": math.sqrt(rvg) * 100 if np.isfinite(rvg) and rvg > 0 else float("nan"),
            "capital_per_vega": CAPITAL_MULT * K_eff,
            "T_days": (t1 - t0).days,
            "pi": pi,                                   # per unit vega notional, decimal vol
            "ret_cap": pi / (CAPITAL_MULT * K_eff),      # per unit posted capital
            "premium_vol_pts": (K_eff ** 2 - rvc) / (2.0 * K_eff) * 100,
        })
    d = pd.DataFrame(rows)
    if len(d):
        d.index = pd.DatetimeIndex(d["entry"])
    return d


def series_of(tr: pd.DataFrame, field: str) -> pd.Series:
    return pd.Series(tr[field].to_numpy(dtype=float), index=pd.DatetimeIndex(tr["entry"]),
                     name=field)


def stressed_pi(tr: pd.DataFrame, mult: float, side: int = 1) -> pd.Series:
    """P&L with realised variance multiplied by `mult` — the seller-adverse bias check."""
    pi = np.where(tr["traded"] == 1,
                  side * (tr["K_eff"] ** 2 - tr["rv_close"] * mult) / (2.0 * tr["K_eff"]), 0.0)
    return pd.Series(pi, index=pd.DatetimeIndex(tr["entry"]), name=f"pi_rv_x{mult:g}")


# ---- chain diagnostics --------------------------------------------------------------------
def cboe_var_from_strip(frame: pd.DataFrame, spot: float, T: float) -> dict:
    """Model-free implied variance from a put-only strip (r = 0), CBOE-style discretisation.

    sigma^2 = (2/T) * sum (dK/K^2) Q(K)  -  (1/T)(F/K0 - 1)^2 ,  F ~= spot (r = 0, no divs).
    Truncated at the lowest listed strike, so the gap to quoted VIX^2 IS the truncation error:
    the variance living below the lowest available put.
    """
    d = frame.sort_values("strike")
    k = d.strike.to_numpy(dtype=float)
    q = (d.bid.to_numpy(dtype=float) + d.ask.to_numpy(dtype=float)) / 2.0
    if len(k) < 8:
        return {}
    dk = np.empty_like(k)
    dk[1:-1] = (k[2:] - k[:-2]) / 2.0
    dk[0] = k[1] - k[0]
    dk[-1] = k[-1] - k[-2]
    contrib = dk / k ** 2 * q
    total = float(2.0 / T * contrib.sum())
    k0 = float(k[np.argmin(np.abs(k - spot))])
    fwd_term = float((1.0 / T) * (spot / k0 - 1.0) ** 2)
    var = max(total - fwd_term, 0.0)
    deep = float(2.0 / T * contrib[k < 0.80 * spot].sum())
    return {"var_implied": var, "vol_implied_pts": math.sqrt(var) * 100,
            "deep_wing_var_share": deep / total if total > 0 else float("nan"),
            "lowest_strike": float(k[0]), "n_strikes": int(len(k)),
            "fwd_correction_var": fwd_term}


def chain_diagnostics(smile: dict | None, vix_now: float) -> dict:
    """All prices in the chain's own (SPY) basis; every output is a vol point or a % of spot."""
    if not smile:
        return {"available": False}
    frame = _CHAIN.get("frame")
    if frame is None or not len(frame):
        return {"available": False}
    spot = float(smile["spot"])
    T = 31.0 / 365.0
    strip = cboe_var_from_strip(frame, spot, T)
    out: dict = {"available": True, "as_of": smile["as_of"], "expiry": smile["expiry"],
                 "ticker": smile.get("ticker", "SPY"), "spot": round(spot, 2),
                 "vix": round(vix_now, 2), "atm_iv_pct": smile["atm_iv_pct"],
                 "vix_minus_atm_vol_pts": round(vix_now - smile["atm_iv_pct"], 2),
                 "vix_squared_var": round((vix_now / 100.0) ** 2, 6),
                 "strip": {k: (round(v, 4) if isinstance(v, float) else v)
                           for k, v in strip.items()}}
    if strip:
        out["strip_minus_vix_vol_pts"] = round(strip["vol_implied_pts"] - vix_now, 2)

    # ---- the put spread's double tax, in dollars, on the same chain
    s = vix_now / 100.0
    K1 = spot * math.exp(-0.5 * s ** 2 * T - 0.75 * s * math.sqrt(T))
    K2 = spot * math.exp(-0.5 * s ** 2 * T - 2.00 * s * math.sqrt(T))
    qs, ql = chain_quote(K1), chain_quote(K2)
    flat = bs_put(spot, K1, T, s) - bs_put(spot, K2, T, s)
    prereg = bs_put(spot, K1, T, s + 0.020) - bs_put(spot, K2, T, s + 0.050)
    measured = (bs_put(spot, K1, T, s + smile_skew(math.log(K1 / spot), smile))
                - bs_put(spot, K2, T, s + smile_skew(math.log(K2 / spot), smile)))
    tax = {"flat_vol_credit_usd": round(flat, 2), "prereg_skew_credit_usd": round(prereg, 2),
           "measured_smile_credit_usd": round(measured, 2),
           "strikes_modelled": [round(K1, 2), round(K2, 2)]}
    if qs and ql:
        real = qs["bid"] - ql["ask"]
        tax.update({
            "real_credit_usd": round(real, 2),
            "chain_strikes": [qs["strike"], ql["strike"]],
            "wing_ask_usd": round(ql["ask"], 2),
            "short_leg_bid_usd": round(qs["bid"], 2),
            "wing_share_of_short_receipt_pct": round(100 * ql["ask"] / qs["bid"], 1),
            "short_leg_iv_pct": qs["iv_pct"], "wing_iv_pct": ql["iv_pct"],
            "short_leg_skew_vs_vix_vol_pts": round(qs["iv_pct"] - vix_now, 2),
            "wing_skew_vs_vix_vol_pts": round(ql["iv_pct"] - vix_now, 2),
            "real_vs_flat_pct": round(100 * (real / flat - 1), 1) if flat > 0 else None,
            "real_vs_prereg_pct": round(100 * (real / prereg - 1), 1) if prereg > 0 else None,
            "wing_implied_var_vs_vix2_ratio": round((ql["iv_pct"] / 100.0) ** 2 / (s ** 2), 2),
        })
    out["put_spread_tax"] = tax

    # ---- retail replication: the same strip bought at the ask
    d = frame.sort_values("strike")
    k = d.strike.to_numpy(dtype=float)
    ask = d.ask.to_numpy(dtype=float)
    bid = d.bid.to_numpy(dtype=float)
    dk = np.empty_like(k)
    dk[1:-1] = (k[2:] - k[:-2]) / 2.0
    dk[0] = k[1] - k[0]
    dk[-1] = k[-1] - k[-2]
    w = dk / k ** 2
    ask_vol = math.sqrt(max(float(2.0 / T * (w * ask).sum()), 0)) * 100
    bid_vol = math.sqrt(max(float(2.0 / T * (w * bid).sum()), 0)) * 100
    out["retail_strip"] = {
        "buy_at_ask_vol_pts": round(ask_vol, 2),
        "sell_at_bid_vol_pts": round(bid_vol, 2),
        "half_spread_vol_pts": round((ask_vol - bid_vol) / 2.0, 2),
        "note": "1/K^2-weighted put strip, truncated at the lowest listed strike; every monthly roll "
                "pays this half-spread across ~170 strikes.",
    }
    return out


# ---- main ---------------------------------------------------------------------------------
def main() -> int:
    print("loading …")
    px = fetch("^GSPC")
    vix = fetch("^VIX")
    if px is None or vix is None:
        print("FATAL: ^GSPC or ^VIX unavailable")
        return 2
    ohlc = load_ohlc("^GSPC")
    print(f"  ^GSPC {len(px)} rows  ^VIX {len(vix)} rows  OHLC "
          f"{0 if ohlc is None else len(ohlc)} rows")

    lr = np.log(px).diff()
    rv20 = lr.rolling(20).std() * math.sqrt(252) * 100
    df = pd.concat([vix.rename("vix"), rv20.rename("rv20")], axis=1, sort=True).dropna()
    df["vrp_past"] = df.vix - df.rv20
    df["vrp_pct"] = df.vrp_past.rolling(252, min_periods=120).rank(pct=True)

    g_v2 = ((df.vrp_pct >= 0.5) & (df.vix < 30)).astype(float)
    g_v3 = (df.vrp_past > 0).astype(float)

    specs = {"V1_short_varswap_always": (None, 1),
             "V2_short_varswap_gated": (g_v2, 1),
             "V3_short_varswap_no_negative_vrp": (g_v3, 1),
             "V4_long_varswap_control": (None, -1)}
    tr = {k: var_swap_trades(px, vix, g, side=s, ohlc=ohlc) for k, (g, s) in specs.items()}

    spy_tr = fetch("SPY_TR", "adj")
    bench = {"SPY_total_return": perf(window(spy_tr.pct_change()) if spy_tr is not None else
                                      pd.Series(dtype=float), 252)}

    pi = {k: series_of(v, "pi") for k, v in tr.items()}
    cap = {k: series_of(v, "ret_cap") for k, v in tr.items()}

    trial_srs = []
    for k, s in pi.items():
        o = window(s)
        if len(o) > 12 and o.std() > 0:
            trial_srs.append(float(o.mean() / o.std(ddof=1)))

    res: dict[str, dict] = {}
    for name in tr:
        o, i = window(pi[name]), window_is(pi[name])
        oc = window(cap[name])
        po = perf(o, 12)
        yr = {str(y): float((1 + g).prod() - 1) * 100 for y, g in o.groupby(o.index.year)}
        yrc = {str(y): float(g.sum()) * 100 for y, g in oc.groupby(oc.index.year)}
        o2 = o.copy()
        o2.attrs = {"trials": len(trial_srs), "trial_srs": trial_srs}
        res[name] = {
            "periods_per_year": 12,
            "oos_on_vega_notional": po,
            "oos_is_on_vega_notional": perf(i, 12),
            # a LONG variance swap posts premium, not margin on 1.5*K, so the capital view is N/A
            "capital": ({"mdd_additive_pct": additive_mdd(oc) * 100,
                         "worst_month_pct_of_capital": float(oc.min()) * 100,
                         "median_capital_per_vega": float(tr[name]["capital_per_vega"].median())}
                        if specs[name][1] > 0 else
                        {"mdd_additive_pct": None, "worst_month_pct_of_capital": None,
                         "median_capital_per_vega": None,
                         "note": "N/A: a long variance swap posts premium, not a 1.5*K margin"}),
            "oos_yearly_pct_on_capital": yrc,
            "oos_years_positive_share": (float(np.mean([v > 0 for v in yrc.values()]))
                                         if yrc else float("nan")),
            "oos_nw_t": nw_t(o.to_numpy(), 3),
            "dsr": dsr(o2),
            "worst_months": [{"date": str(d.date()), "pi_vol_pts": round(float(v) * 100, 2),
                              "pct_of_capital": round(float(oc.loc[d]) * 100, 1)}
                             for d, v in o.nsmallest(4).items()],
            "best_month_pi_vol_pts": round(float(o.max()) * 100, 2),
            "mean_premium_vol_pts": round(float(o.mean()) * 100, 2),
            "median_premium_vol_pts": float(tr[name].loc[tr[name].traded == 1,
                                                         "premium_vol_pts"].median()),
            "n_traded": int(tr[name].traded.sum()), "n_months": int(len(tr[name])),
        }

    # ---- dealer spread sensitivity
    for name, (gate, side) in specs.items():
        res[name]["spread_sensitivity"] = {
            f"{s:g}": quick(window(series_of(var_swap_trades(px, vix, gate, spread_vol_pts=s,
                                                           side=side), "pi")))
            for s in SPREAD_GRID}

    def breakeven(gate, side=1):
        for s in np.arange(0.0, 8.001, 0.05):
            p = series_of(var_swap_trades(px, vix, gate, spread_vol_pts=float(s), side=side), "pi")
            if quick(window(p)).get("ann_return_pct", -1) <= 0:
                return float(s)
        return float("inf")

    for name, (gate, side) in specs.items():
        if side > 0:
            res[name]["breakeven_spread_vol_pts"] = breakeven(gate, side)

    # ---- realised-variance bias stress (prereg §10)
    for name, (gate, side) in specs.items():
        res[name]["rv_stress"] = {
            f"x{m:g}": quick(window(stressed_pi(tr[name], m, side))) for m in RV_STRESS}

    def rv_multiple_at(target_sr: float, tr_frame: pd.DataFrame, side: int = 1) -> float | None:
        """The realised-variance multiple at which OOS Sharpe falls to `target_sr`.

        This is the least survivable number: how much the measured variance may be understated
        before the edge disappears.
        """
        if side < 0:
            return None
        lo, hi = 1.0, 6.0
        if quick(window(stressed_pi(tr_frame, lo, side))).get("sharpe", -9) <= target_sr:
            return 1.0
        for _ in range(60):
            mid = 0.5 * (lo + hi)
            sr = quick(window(stressed_pi(tr_frame, mid, side))).get("sharpe", -9)
            if sr > target_sr:
                lo = mid
            else:
                hi = mid
        return float(0.5 * (lo + hi))

    spy_sr_pre = bench["SPY_total_return"].get("sharpe", float("nan"))
    for name, (gate, side) in specs.items():
        res[name]["rv_multiple_at_spy_sharpe"] = rv_multiple_at(spy_sr_pre, tr[name], side)

    # ---- GK diagnostic, flagged
    for name in tr:
        rvg = tr[name]["rv_gk"]
        ok = np.isfinite(rvg) & (rvg > 0) & (tr[name]["traded"] == 1)
        ratio = (rvg[ok] / tr[name]["rv_close"][ok]).median() if ok.any() else float("nan")
        res[name]["garman_klass_diagnostic"] = {
            "median_gk_over_close_variance": round(float(ratio), 3) if np.isfinite(ratio) else None,
            "usable": False,
            "why": "Yahoo ^GSPC open equals prior close on ~14% of rows, so ln(C/O) spans the "
                   "overnight gap while ln(H/L) does not; GK returns ~0.575x true variance.",
        }

    # ---- sleeve: sized by VEGA NOTIONAL, the way the product is actually held
    for name in ("V1_short_varswap_always", "V2_short_varswap_gated"):
        o = window(pi[name])
        res[name]["sleeve_by_vega_notional"] = {
            f"{int(w * 100)}pct_of_nav": perf(o * w, 12) for w in (0.05, 0.10, 0.25)}

    # ---- head-to-head with the put spread, same window, from the parent run
    parent = {}
    if PARENT.exists():
        pj = json.loads(PARENT.read_text())
        for k in ("C5_putspread", "C6_putspread_gated", "C5c_putspread_chain_calibrated",
                  "C6c_putspread_chain_calibrated"):
            d = pj.get("candidates", {}).get(k, {})
            if d:
                parent[k] = {"oos": d.get("oos", {}), "nw_t": d.get("oos_nw_t"),
                             "verdict": pj.get("gate", {}).get(k, {}).get("verdict")}

    # ---- gate
    gate_out = {}
    spy_sr = bench["SPY_total_return"].get("sharpe", float("nan"))
    spy_mdd = bench["SPY_total_return"].get("max_drawdown_pct", float("nan"))
    for name, d in res.items():
        po = d["oos_on_vega_notional"]
        if "sharpe" not in po:
            continue
        mdd = d["capital"]["mdd_additive_pct"]
        clauses = {
            "net_return_positive": po["ann_return_pct"] > 0,
            "sharpe_beats_spy": po["sharpe"] > spy_sr,
            "capital_mdd_within_1p5x_spy": (mdd >= 1.5 * spy_mdd) if mdd is not None else False,
            "years_positive_ge_70pct": d["oos_years_positive_share"] >= 0.70,
            "nw_t_ge_2": d["oos_nw_t"] >= 2.0,
        }
        # the RV stress governs if it disagrees: it can only reject more
        st = d["rv_stress"]["x1.5"]
        clauses_stress = dict(clauses)
        if "sharpe" in st:
            clauses_stress["net_return_positive"] = st["ann_return_pct"] > 0
            clauses_stress["sharpe_beats_spy"] = st["sharpe"] > spy_sr
        verdict = ("PASS" if all(clauses.values())
                   else "CANDIDATE" if sum(clauses.values()) >= 4 else "REFUTED")
        gate_out[name] = {
            "clauses": clauses, "clauses_rv_x1.5": clauses_stress,
            "n_passed": int(sum(clauses.values())),
            "n_passed_rv_x1.5": int(sum(clauses_stress.values())),
            "verdict": verdict,
            "verdict_rv_x1.5": ("PASS" if all(clauses_stress.values())
                                else "CANDIDATE" if sum(clauses_stress.values()) >= 4
                                else "REFUTED"),
        }

    # ---- live chain diagnostics
    smile = fetch_chain_smile()
    print(f"chain smile: {smile}")
    vix_now = float(vix.iloc[-1])
    chain = chain_diagnostics(smile, vix_now)

    # ---- prospective ledger ticket
    me_all = month_ends(px[px.index <= OOS_END])
    t0, t1 = me_all[-1], pd.Timestamp("2026-12-31")
    K = float(vix[t0]) / 100.0
    K_eff = K - SPREAD_BASE / 100.0
    vega_notional = 100_000.0
    ticket = {
        "as_of": str(t0.date()), "structure": "short 1-month SPX variance swap (V1)",
        "index": "SPX", "spot": round(float(px[t0]), 2), "vix": round(K * 100, 2),
        "variance_strike": round(K ** 2, 6),
        "dealer_spread_vol_pts": SPREAD_BASE,
        "effective_variance_strike": round(K_eff ** 2, 6),
        "effective_strike_vol_pct": round(K_eff * 100, 2),
        "vega_notional_usd": vega_notional,
        "variance_notional_usd": round(vega_notional / (2 * K_eff), 0),
        "pnl_usd_per_1volpt_of_realised_vol": round(vega_notional * 0.01, 0),
        "capital_usd": round(CAPITAL_MULT * K_eff * vega_notional, 0),
        "capital_rule": f"{CAPITAL_MULT}*K_eff*vega_notional = loss if realised vol doubles",
        "expiry": "2026-12-31", "T_days": (t1 - t0).days,
        "vrp_past": round(float(df.vrp_past.loc[t0]), 2),
        "vrp_pct": round(float(df.vrp_pct.loc[t0]), 3),
        "gated_v2_trade": bool(g_v2.loc[t0] > 0),
        "gated_v3_trade": bool(g_v3.loc[t0] > 0),
        "status": "pending",
        "resolves_on": "2026-12-31 realised variance of SPX, 21 trading days",
    }
    if LEDGER.exists():
        seen = {json.loads(l).get("as_of") for l in LEDGER.read_text().splitlines() if l.strip()}
        if ticket["as_of"] in seen:
            ticket["status"] = "already_logged"
        else:
            with LEDGER.open("a") as fh:
                fh.write(json.dumps(ticket) + "\n")
    else:
        with LEDGER.open("a") as fh:
            fh.write(json.dumps(ticket) + "\n")

    out = {
        "protocol": "research/VAR_SWAP_PREREG_2026-11-30.md",
        "extends": "research/VRP_FORWARD_PREREG_2026-11-30.md",
        "split": {"is_end": IS_END, "oos": [OOS_START, OOS_END]},
        "definitions": {"return_series": "pi = side*(K_eff^2 - RV)/(2*K_eff), per unit vega notional",
                        "capital": f"{CAPITAL_MULT}*K_eff per unit vega notional, additive drawdown",
                        "rv": "close-to-close, 21 trading days",
                        "bias_check": f"RV x {RV_STRESS} (prereg section 10; GK withdrawn)"},
        "costs": {"dealer_spread_vol_pts_base": SPREAD_BASE, "grid": SPREAD_GRID},
        "benchmark": bench, "candidates": res, "gate": gate_out,
        "head_to_head_put_spread": parent, "chain_diagnostics": chain, "ticket": ticket,
    }
    OUT.write_text(json.dumps(out, indent=1, default=float))

    # ---- console
    b = bench["SPY_total_return"]
    print(f"\nSPY TR OOS: ann {b['ann_return_pct']:.2f}%  Sharpe {b['sharpe']:.2f}  "
          f"MDD {b['max_drawdown_pct']:.1f}%  (1.5x = {1.5 * b['max_drawdown_pct']:.1f}%)")
    print(f"{'candidate':34s} {'SR':>6s} {'SR1.5x':>7s} {'ann%':>7s} {'vol%':>6s} "
          f"{'capMDD%':>9s} {'yrs+':>5s} {'t':>6s} {'DSR':>5s}  verdict")
    for name, d in res.items():
        po = d["oos_on_vega_notional"]
        if "sharpe" not in po:
            continue
        mdd = d["capital"]["mdd_additive_pct"]
        print(f"{name:34s} {po['sharpe']:6.2f} "
              f"{d['rv_stress']['x1.5'].get('sharpe', float('nan')):7.2f} "
              f"{po['ann_return_pct']:7.2f} {po['ann_vol_pct']:6.1f} "
              f"{(f'{mdd:9.1f}' if mdd is not None else '      n/a')} "
              f"{d['oos_years_positive_share']:5.2f} "
              f"{d['oos_nw_t']:6.2f} {d['dsr'].get('dsr', float('nan')):5.2f}  "
              f"{gate_out[name]['verdict']}")
    print("\npremium (vol pts/month):")
    for name, d in res.items():
        w = d["worst_months"][0]
        print(f"  {name:34s} mean {d['mean_premium_vol_pts']:+6.2f} median "
              f"{d['median_premium_vol_pts']:+6.2f}  traded {d['n_traded']}/{d['n_months']}  "
              f"worst {w['pi_vol_pts']:+8.2f} ({w['pct_of_capital']:+.0f}% of capital, {w['date']})")
    print("\ndealer spread sensitivity (OOS Sharpe):")
    for name, d in res.items():
        row = " ".join(f"{k}:{v.get('sharpe', float('nan')):+.2f}"
                       for k, v in d["spread_sensitivity"].items())
        be = d.get("breakeven_spread_vol_pts")
        print(f"  {name:34s} {row}" + (f"  breakeven {be:.2f}" if be is not None else ""))
    print("\nRV stress (OOS Sharpe, seller-adverse):")
    for name, d in res.items():
        be = d.get("rv_multiple_at_spy_sharpe")
        print(f"  {name:34s} " + " ".join(f"x{k[1:]}:{v.get('sharpe', float('nan')):+.2f}"
                                          for k, v in d["rv_stress"].items())
              + (f"  | Sharpe=SPY at RV x{be:.3f}" if be else ""))
    print("\nsleeve by vega notional:")
    for name in ("V1_short_varswap_always", "V2_short_varswap_gated"):
        for k, v in res[name]["sleeve_by_vega_notional"].items():
            print(f"  {name:30s} {k:16s} SR {v.get('sharpe', float('nan')):+.2f} "
                  f"ann {v.get('ann_return_pct', float('nan')):+6.1f}% "
                  f"MDD {v.get('max_drawdown_pct', float('nan')):6.1f}%")
    if chain.get("available"):
        st, tax = chain["strip"], chain["put_spread_tax"]
        print(f"\nchain {chain['as_of']} exp {chain['expiry']} ({chain['ticker']}, spot "
              f"{chain['spot']}): VIX {chain['vix']} vs ATM {chain['atm_iv_pct']} "
              f"({chain['vix_minus_atm_vol_pts']:+.2f} vol pts)")
        print(f"  truncated strip implies {st['vol_implied_pts']:.2f} vol "
              f"({chain.get('strip_minus_vix_vol_pts'):+.2f} vs VIX); deep wing = "
              f"{st['deep_wing_var_share'] * 100:.1f}% of strip variance; lowest strike "
              f"{st['lowest_strike']:.0f}")
        print(f"  put spread credit: flat {tax['flat_vol_credit_usd']} / prereg "
              f"{tax['prereg_skew_credit_usd']} / measured {tax['measured_smile_credit_usd']}"
              + (f" / REAL {tax['real_credit_usd']}" if "real_credit_usd" in tax else ""))
        if "wing_share_of_short_receipt_pct" in tax:
            print(f"  wing costs {tax['wing_ask_usd']} = "
                  f"{tax['wing_share_of_short_receipt_pct']:.1f}% of the short leg's receipt; "
                  f"wing IV {tax['wing_iv_pct']:.1f} vs VIX {chain['vix']} "
                  f"({tax['wing_skew_vs_vix_vol_pts']:+.1f} pts)")
        print(f"  retail strip at ask {chain['retail_strip']['buy_at_ask_vol_pts']:.2f} vol vs bid "
              f"{chain['retail_strip']['sell_at_bid_vol_pts']:.2f} vol "
              f"(half-spread {chain['retail_strip']['half_spread_vol_pts']:.2f})")
    for k, v in parent.items():
        oo = v.get("oos", {})
        print(f"  parent {k:34s} SR {oo.get('sharpe', float('nan')):+.2f} ann "
              f"{oo.get('ann_return_pct', float('nan')):+6.1f}% MDD "
              f"{oo.get('max_drawdown_pct', float('nan')):6.1f}% ({v.get('verdict')})")
    print(f"\nticket: {json.dumps(ticket)}")
    print("wrote", OUT.relative_to(REPO), "and", LEDGER.relative_to(REPO))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
