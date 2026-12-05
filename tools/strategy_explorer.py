#!/usr/bin/env python3
"""strategy_explorer.py — systematically search for strategies that beat the hub.

Tests a broad family library (classic TA, candlestick patterns, growth-screener
screens in the spirit of starboi-63/growth-stock-screener, mean reversion,
volatility contraction, seasonality) against every asset class on the cached
daily panel, then gates each (family, class) cell with the audit3 statistics:

  G2  block-bootstrap 95% CI of net expectancy must exclude 0
  G4  Deflated Sharpe Ratio >= threshold, corrected for the FULL search space
      (every variant tested in this run counts as a trial, on top of the
      tribunal's GLOBAL_TRIAL_FLOOR)
  G5  chronological split-half: both halves positive
  G6  concentration: no single symbol > 60% of a cell's trades

The point is not to publish 175 numbers; it is to answer one question honestly:
"does anything here beat the best row already on the hub, after correcting for
how many things were tried?" A family that only looks good because 174 siblings
were also tried will not pass DSR.

Entries fill at the NEXT bar's open (no look-ahead); exits are hold-expiry or
stop/target where the family defines them. Costs are charged per class.

Usage
-----
  python3 tools/strategy_explorer.py                 # full sweep, writes ledger
  python3 tools/strategy_explorer.py --dry-run       # print, write nothing
  python3 tools/strategy_explorer.py --class EQUITY  # one asset class
  python3 tools/strategy_explorer.py --family macd_cross

Output: research/theory_lab/explore_ledger.json
"""
from __future__ import annotations

import argparse
import calendar
import csv
import datetime as dt
import json
import os
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

CACHE = ROOT / "data" / "cache" / "hub_scan"
HUB = ROOT / "docs" / "strategy_hub" / "strategies_hub.json"
OUT = ROOT / "research" / "theory_lab" / "explore_ledger.json"

from alpha_engine.audit3_tribunal import (  # noqa: E402
    bootstrap_mean_ci, deflated_sharpe, split_half_ok, profit_factor,
    GLOBAL_TRIAL_FLOOR, DSR_THRESHOLD, MAX_SYMBOL_SHARE,
)

# Representative baskets: liquid, survivorship-light, mostly already cached.
BASKET = {
    "CRYPTO": ["BTC-USD", "ETH-USD", "SOL-USD"],
    "EQUITY": ["SPY", "QQQ", "AAPL", "MSFT", "NVDA"],
    "ETF": ["SPY", "QQQ", "IWM", "TLT", "GLD"],
    "FOREX": ["EURUSD=X", "GBPUSD=X", "USDJPY=X", "AUDUSD=X"],
    "COMMODITY": ["GC=F", "CL=F", "SI=F", "HG=F", "NG=F"],
    "BOND": ["TLT", "IEF", "HYG", "LQD", "SHY"],
    "FUTURES": ["ES=F", "NQ=F", "CL=F", "GC=F"],
}
# Round-trip cost in bps, aligned with the tribunal's per-class slippage table.
COST_BPS = {"CRYPTO": 15, "EQUITY": 10, "ETF": 8, "FOREX": 5,
            "COMMODITY": 12, "BOND": 8, "FUTURES": 10}


# ------------------------------------------------------------------ indicators
def sma(v, i, n):
    return sum(v[i + 1 - n:i + 1]) / n if i + 1 >= n else None


def ema_series(vals, n):
    out = [None] * len(vals)
    if len(vals) < n:
        return out
    k = 2.0 / (n + 1)
    e = sum(vals[:n]) / n
    out[n - 1] = e
    for i in range(n, len(vals)):
        e = vals[i] * k + e * (1 - k)
        out[i] = e
    return out


def rsi(closes, i, n=14):
    if i < n:
        return None
    gains = losses = 0.0
    for k in range(i - n + 1, i + 1):
        ch = closes[k] - closes[k - 1]
        gains += max(ch, 0.0)
        losses += max(-ch, 0.0)
    if losses == 0:
        return 100.0
    return 100 - 100 / (1 + (gains / n) / (losses / n))


def rsi2(closes, i):
    return rsi(closes, i, 2)


def atr(bars, i, n=14):
    if i < n:
        return None
    trs = []
    for k in range(i - n + 1, i + 1):
        h, l, pc = bars[k]["h"], bars[k]["l"], bars[k - 1]["c"]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    return sum(trs) / n


def stdev(v, i, n):
    if i + 1 < n:
        return None
    w = v[i + 1 - n:i + 1]
    return statistics.pstdev(w) if len(w) > 1 else None


def macd(closes, i, fast=12, slow=26, sig=9):
    """(macd, signal) at bar i using EMAs computed to i only."""
    if i + 1 < slow + sig:
        return None, None
    ef = ema_series(closes[:i + 1], fast)
    es = ema_series(closes[:i + 1], slow)
    line = [a - b for a, b in zip(ef, es) if a is not None and b is not None]
    if len(line) < sig:
        return None, None
    sg = ema_series(line, sig)
    return line[-1], sg[-1]


def adx(bars, i, n=14):
    if i < n + 1:
        return None
    plus = minus = tr = 0.0
    for k in range(i - n + 1, i + 1):
        up = bars[k]["h"] - bars[k - 1]["h"]
        dn = bars[k - 1]["l"] - bars[k]["l"]
        plus += max(up, 0.0) if up > dn else 0.0
        minus += max(dn, 0.0) if dn > up else 0.0
        tr += max(bars[k]["h"] - bars[k]["l"],
                  abs(bars[k]["h"] - bars[k - 1]["c"]),
                  abs(bars[k]["l"] - bars[k - 1]["c"]))
    if tr <= 0:
        return None
    pdi, mdi = 100 * plus / tr, 100 * minus / tr
    return 100 * abs(pdi - mdi) / (pdi + mdi) if (pdi + mdi) > 0 else None


def williams_r(bars, i, n=14):
    if i < n:
        return None
    hh = max(b["h"] for b in bars[i + 1 - n:i + 1])
    ll = min(b["l"] for b in bars[i + 1 - n:i + 1])
    return -100 * (hh - bars[i]["c"]) / (hh - ll) if hh > ll else None


def cci(bars, i, n=20):
    if i < n:
        return None
    tp = [(b["h"] + b["l"] + b["c"]) / 3 for b in bars[i + 1 - n:i + 1]]
    m = sum(tp) / n
    md = sum(abs(x - m) for x in tp) / n
    return (tp[-1] - m) / (0.015 * md) if md > 0 else None


# ------------------------------------------------------------------- families
# Each family returns (side, hold, stop_mult, target_mult) or None at bar i.
# stop/target are ATR multiples; 0 means hold-only.
def fam_signal(fname, bars, i, closes):
    b = bars[i]
    if fname == "macd_cross":
        m, s = macd(closes, i)
        m1, s1 = macd(closes, i - 1)
        if None in (m, s, m1, s1):
            return None
        if m1 <= s1 and m > s:
            return ("LONG", 10, 0, 0)
    elif fname == "bb_squeeze_breakout":
        m20, sd20 = sma(closes, i, 20), stdev(closes, i, 20)
        if not m20 or not sd20:
            return None
        width = 4 * sd20 / m20
        widths = []
        for k in range(max(20, i - 100), i):
            mm, ss = sma(closes, k, 20), stdev(closes, k, 20)
            if mm and ss:
                widths.append(4 * ss / mm)
        if widths and width < sorted(widths)[len(widths) // 5] and b["c"] > m20 + 2 * sd20:
            return ("LONG", 15, 1.5, 4.0)
    elif fname == "keltner_breakout":
        at = atr(bars, i, 10)
        e20 = ema_series(closes[:i + 1], 20)[-1]
        if at and e20 and b["c"] > e20 + 2 * at:
            return ("LONG", 10, 2.0, 5.0)
    elif fname == "supertrend":
        at = atr(bars, i, 10)
        if not at or i < 11:
            return None
        mid = (b["h"] + b["l"]) / 2
        lower = mid - 3 * at
        prev = bars[i - 1]
        if prev["c"] <= lower and b["c"] > lower:
            return ("LONG", 12, 2.0, 5.0)
    elif fname == "adx_trend":
        a = adx(bars, i)
        s50 = sma(closes, i, 50)
        if a and s50 and a > 25 and b["c"] > s50:
            return ("LONG", 15, 2.0, 6.0)
    elif fname == "williams_r":
        w = williams_r(bars, i)
        w1 = williams_r(bars, i - 1)
        if w is None or w1 is None:
            return None
        if w < -80 and w > w1:
            return ("LONG", 8, 0, 0)
    elif fname == "cci_extreme":
        c = cci(bars, i)
        s200 = sma(closes, i, 200)
        if c is not None and s200 and c < -100 and b["c"] > s200:
            return ("LONG", 10, 0, 0)
    elif fname == "roc_momentum":
        s200 = sma(closes, i, 200)
        if i >= 60 and closes[i] > closes[i - 60] and s200 and b["c"] > s200:
            return ("LONG", 20, 0, 0)
    elif fname == "engulfing_bull":
        p = bars[i - 1]
        s200 = sma(closes, i, 200)
        if (s200 and b["c"] > s200 and p["c"] < p["o"] and b["c"] > b["o"]
                and b["o"] <= p["c"] and b["c"] >= p["o"]):
            return ("LONG", 8, 1.5, 4.0)
    elif fname == "hammer":
        body = abs(b["c"] - b["o"])
        lower = min(b["c"], b["o"]) - b["l"]
        upper = b["h"] - max(b["c"], b["o"])
        s200 = sma(closes, i, 200)
        if body > 0 and lower > 2 * body and upper < body and s200 and b["c"] > s200:
            return ("LONG", 8, 1.5, 4.0)
    elif fname == "inside_bar_break":
        p = bars[i - 1]
        if b["h"] < p["h"] and b["l"] > p["l"] and closes[i] > p["h"]:
            return ("LONG", 6, 1.0, 3.0)
    elif fname == "nr7_breakout":
        if i < 8:
            return None
        rng = [bars[k]["h"] - bars[k]["l"] for k in range(i - 6, i + 1)]
        if rng[-1] == min(rng) and closes[i] > bars[i - 1]["h"]:
            return ("LONG", 8, 1.5, 4.0)
    elif fname == "three_white_soldiers":
        if i < 21:
            return None
        ok = all(bars[k]["c"] > bars[k]["o"] and bars[k]["c"] > bars[k - 1]["c"]
                 for k in range(i - 2, i + 1))
        v20 = statistics.mean([x["v"] for x in bars[i - 20:i]]) or 1
        if ok and bars[i]["v"] > v20:
            return ("LONG", 6, 1.5, 4.0)
    elif fname == "connors_rsi2_uptrend":
        r = rsi2(closes, i)
        s200 = sma(closes, i, 200)
        if r is not None and s200 and r < 10 and b["c"] > s200:
            return ("LONG", 5, 0, 0)
    elif fname == "bb_lower_touch_uptrend":
        m20, sd20 = sma(closes, i, 20), stdev(closes, i, 20)
        s200 = sma(closes, i, 200)
        if m20 and sd20 and s200 and b["c"] < m20 - 2 * sd20 and b["c"] > s200:
            return ("LONG", 8, 0, 0)
    elif fname == "dual_momentum_12_1":
        if i < 252:
            return None
        r12 = closes[i - 22] / closes[i - 252] - 1
        if r12 > 0:
            return ("LONG", 21, 0, 0)
    elif fname == "minervini_trend_template":
        s50, s150, s200 = sma(closes, i, 50), sma(closes, i, 150), sma(closes, i, 200)
        s200p = sma(closes, i - 20, 200)
        if not (s50 and s150 and s200 and s200p):
            return None
        hi52 = max(x["h"] for x in bars[max(0, i - 252):i + 1])
        if (b["c"] > s150 > s200 and s50 > s150 and s200 > s200p
                and b["c"] > 0.75 * hi52):
            return ("LONG", 21, 2.0, 6.0)
    elif fname == "vcp_contraction":
        if i < 60:
            return None
        r20 = max(x["h"] for x in bars[i - 19:i + 1]) - min(x["l"] for x in bars[i - 19:i + 1])
        r40 = max(x["h"] for x in bars[i - 39:i - 19]) - min(x["l"] for x in bars[i - 39:i - 19])
        r60 = max(x["h"] for x in bars[i - 59:i - 39]) - min(x["l"] for x in bars[i - 59:i - 39])
        if r20 < r40 < r60 and b["c"] > max(x["h"] for x in bars[i - 5:i]):
            return ("LONG", 15, 1.5, 5.0)
    elif fname == "volume_dryup_breakout":
        if i < 25:
            return None
        v20 = statistics.mean([x["v"] for x in bars[i - 20:i]]) or 1
        if bars[i - 1]["v"] < 0.6 * v20 and b["c"] > max(x["h"] for x in bars[i - 21:i - 1]):
            return ("LONG", 10, 1.5, 4.0)
    elif fname == "gap_and_go":
        if i < 21:
            return None
        gap = b["o"] / bars[i - 1]["c"] - 1
        v20 = statistics.mean([x["v"] for x in bars[i - 20:i]]) or 1
        if gap > 0.01 and b["v"] > 1.5 * v20 and b["c"] > b["o"]:
            return ("LONG", 5, 1.0, 3.0)
    elif fname == "atr_compression_breakout":
        a10, a50 = atr(bars, i, 10), atr(bars, i, 50)
        if not a10 or not a50:
            return None
        if a10 / a50 < 0.7 and b["c"] > max(x["h"] for x in bars[i - 20:i]):
            return ("LONG", 12, 2.0, 5.0)
    elif fname == "turn_of_month":
        try:
            d = dt.date.fromisoformat(b["d"])
        except ValueError:
            return None
        last = calendar.monthrange(d.year, d.month)[1]
        if d.day >= last - 1:
            return ("LONG", 4, 0, 0)
    elif fname == "growth_stage2_trend":
        # Iteration 3 of starboi-63/growth-stock-screener (Minervini/Kell stage-2):
        # price >= 50d & 200d SMA, 10d >= 20d >= 50d SMA, within 50% of 52w high.
        s10, s20, s50, s200 = (sma(closes, i, k) for k in (10, 20, 50, 200))
        if not (s10 and s20 and s50 and s200):
            return None
        hi52 = max(x["h"] for x in bars[max(0, i - 252):i + 1])
        if (b["c"] >= s50 and b["c"] >= s200 and s10 >= s20 >= s50
                and b["c"] >= 0.5 * hi52):
            return ("LONG", 21, 2.0, 6.0)
    elif fname == "growth_rs_weighted":
        # Iteration 1: RS = 0.2(Q1)+0.2(Q2)+0.2(Q3)+0.4(Q4) pct change; enter when
        # the 12m weighted return is positive AND the last quarter is the strongest.
        if i < 252:
            return None
        q = [closes[i - 63 * (k + 1)] for k in range(4)]
        base = closes[i - 252]
        deltas = [q[0] / base - 1, q[1] / q[0] - 1, q[2] / q[1] - 1, q[3] / q[2] - 1]
        rs = 0.2 * deltas[0] + 0.2 * deltas[1] + 0.2 * deltas[2] + 0.4 * deltas[3]
        s200 = sma(closes, i, 200)
        if rs > 0 and deltas[3] == max(deltas) and s200 and b["c"] > s200:
            return ("LONG", 21, 2.0, 6.0)
    elif fname == "short_breakdown_200d":
        s200 = sma(closes, i, 200)
        lo20 = min(x["l"] for x in bars[i - 20:i]) if i >= 20 else None
        if s200 and lo20 and b["c"] < s200 and b["c"] < lo20:
            return ("SHORT", 10, 2.0, 5.0)
    elif fname == "short_rally_fade":
        r = rsi2(closes, i)
        s200 = sma(closes, i, 200)
        if r is not None and s200 and r > 90 and b["c"] < s200:
            return ("SHORT", 5, 1.5, 3.0)
    elif fname == "short_bb_upper":
        m20, sd20 = sma(closes, i, 20), stdev(closes, i, 20)
        s200 = sma(closes, i, 200)
        if m20 and sd20 and s200 and b["c"] > m20 + 2 * sd20 and b["c"] < s200:
            return ("SHORT", 8, 0, 0)
    return None


FAMILIES = [
    "macd_cross", "bb_squeeze_breakout", "keltner_breakout", "supertrend",
    "adx_trend", "williams_r", "cci_extreme", "roc_momentum", "engulfing_bull",
    "hammer", "inside_bar_break", "nr7_breakout", "three_white_soldiers",
    "connors_rsi2_uptrend", "bb_lower_touch_uptrend", "dual_momentum_12_1",
    "minervini_trend_template", "vcp_contraction", "volume_dryup_breakout",
    "gap_and_go", "atr_compression_breakout", "turn_of_month",
    "growth_stage2_trend", "growth_rs_weighted",
    "short_breakdown_200d", "short_rally_fade", "short_bb_upper",
]


# ----------------------------------------------------------------------- data
def bars(sym):
    from panel_paths import panel_file
    p = panel_file(sym)
    if p is None:
        raise FileNotFoundError(sym)
    path = __import__("pathlib").Path(p)
    if not path.exists():
        raise FileNotFoundError(sym)
    out = []
    with open(path) as fh:
        for r in csv.DictReader(fh):
            try:
                out.append({"d": r["Date"][:10], "o": float(r["open"]),
                            "h": float(r["high"]), "l": float(r["low"]),
                            "c": float(r["close"]), "v": float(r.get("volume") or 0)})
            except (KeyError, ValueError):
                continue
    return out


def trades_for(fname, sym, bars_, cost_bps):
    closes = [b["c"] for b in bars_]
    trs = []
    i = 201  # every family needs at most 252 bars of warmup; skip earlier bars
    n = len(bars_)
    while i < n - 1:
        sig = fam_signal(fname, bars_, i, closes)
        if not sig:
            i += 1
            continue
        side, hold, stop_mult, target_mult = sig
        entry = bars_[i + 1]["o"]
        if not entry:
            i += 1
            continue
        at = atr(bars_, i, 14) or 0
        if side == "LONG":
            stop = entry - stop_mult * at if stop_mult and at else None
            target = entry + target_mult * at if target_mult and at else None
        else:
            stop = entry + stop_mult * at if stop_mult and at else None
            target = entry - target_mult * at if target_mult and at else None
        exit_px, exit_i, reason = None, min(i + hold, n - 1), "HOLD_EXPIRY"
        for j in range(i + 1, min(i + hold, n - 1) + 1):
            low, high = bars_[j]["l"], bars_[j]["h"]
            if stop is not None and ((side == "LONG" and low <= stop)
                                     or (side == "SHORT" and high >= stop)):
                exit_px, exit_i, reason = stop, j, "STOP"
                break
            if target is not None and ((side == "LONG" and high >= target)
                                       or (side == "SHORT" and low <= target)):
                exit_px, exit_i, reason = target, j, "TARGET"
                break
        if exit_px is None:
            exit_px = bars_[exit_i]["c"]
        gross = (exit_px / entry - 1.0) * 100.0
        if side == "SHORT":
            gross = -gross
            bench_pct = 0.0  # a short's alternative is cash, not holding the asset
        else:
            bench_pct = (bars_[exit_i]["c"] / entry - 1.0) * 100.0
        trs.append({
            "symbol": sym, "side": side,
            "signal_ts": bars_[i]["d"], "entry_ts": bars_[i + 1]["d"],
            "entry_px": round(entry, 6), "exit_ts": bars_[exit_i]["d"],
            "exit_px": round(exit_px, 6), "exit_reason": reason,
            "cost_bps_rt": cost_bps, "gross_pct": round(gross, 4),
            "benchmark_leg_ret": round(bench_pct / 100.0, 8),
            "net_pct": round(gross - cost_bps / 100.0, 4), "tier": "BACKTEST",
        })
        i = exit_i + 1
    return trs


def summary(trs):
    vals = [t["net_pct"] for t in trs]
    n = len(vals)
    if n < 2:
        return {"n": n, "mean_net_pct": round(statistics.mean(vals), 4) if vals else None,
                "t": None, "pf": None}
    m, sd = statistics.mean(vals), statistics.stdev(vals)
    pf = profit_factor(vals)
    return {"n": n, "mean_net_pct": round(m, 4),
            "t": round(m / (sd / n ** 0.5), 2) if sd else None,
            "pf": round(pf, 2) if pf else None}


def gate_cell(trs, n_trials):
    """Apply the audit3 gates to one (family, class) cell.

    Includes G8 (selection alpha): a long-only equity rule in a bull market must
    beat holding the same symbol over the same window, not just make money.
    Also reports the H-301 pre-registered IS/OOS split (IS end 2018-12-31).
    """
    nets = [t["net_pct"] for t in trs]
    n = len(nets)
    if n < 20:
        return {"verdict": "INSUFFICIENT_N", "n": n}
    boot = bootstrap_mean_ci(nets, n_boot=2000, seed=42, block=True)
    dsr = deflated_sharpe(nets, n_trials)
    split_ok, split_info = split_half_ok(nets)
    syms = [t["symbol"] for t in trs]
    max_sym = max(syms.count(s) for s in set(syms)) / n
    # G8: excess over buy-and-hold of the same symbol over the same window.
    excess = [t["net_pct"] - (t.get("benchmark_leg_ret") or 0.0) * 100.0 for t in trs]
    ex_boot = bootstrap_mean_ci(excess, n_boot=2000, seed=42, block=True)
    ex_lo = ex_boot["ci_lo"]
    ci_lo = boot["ci_lo"]
    dsr_val = dsr["dsr"] if dsr else None
    verdict = "WEAK"
    if n >= 100 and ci_lo and ci_lo > 0 and dsr_val and dsr_val >= DSR_THRESHOLD \
            and split_ok and max_sym <= MAX_SYMBOL_SHARE and ex_lo and ex_lo > 0:
        verdict = "PROVEN_T2"
    elif n >= 30 and ci_lo and ci_lo > 0 and dsr_val and dsr_val >= 0.5 and ex_lo and ex_lo > 0:
        verdict = "CANDIDATE"
    elif n >= 30 and ci_lo and ci_lo > 0 and dsr_val and dsr_val >= 0.5:
        verdict = "BETA_DOMINANT"
    # H-301 pre-registered IS/OOS survivor rule (IS end 2018-12-31).
    is_net = [t["net_pct"] for t in trs if t["entry_ts"] <= "2018-12-31"]
    oos_net = [t["net_pct"] for t in trs if t["entry_ts"] > "2018-12-31"]
    def _t(vals):
        if len(vals) < 2:
            return None
        m, sd = statistics.mean(vals), statistics.stdev(vals)
        return round(m / (sd / len(vals) ** 0.5), 2) if sd else None
    is_t, oos_t = _t(is_net), _t(oos_net)
    survivor = bool(is_t is not None and oos_t is not None and is_t >= 2
                    and oos_t >= 2 and len(oos_net) >= 20 and n >= 40)
    return {"verdict": verdict, "n": n, "ci_lo": ci_lo, "ci_hi": boot["ci_hi"],
            "mean": boot["mean"], "excess_ci_lo": ex_lo, "excess_mean": ex_boot["mean"],
            "dsr": round(dsr_val, 3) if dsr_val is not None else None,
            "sharpe": round(dsr["sharpe"], 3) if dsr else None,
            "split_ok": split_ok, "max_symbol_share": round(max_sym, 3),
            "n_trials": n_trials, "h301": {"is_n": len(is_net), "is_t": is_t,
                                          "oos_n": len(oos_net), "oos_t": oos_t,
                                          "survivor": survivor},
            **split_info}


def hub_best_by_class():
    """Best row per class already on the hub, for the 'does it beat the hub' question."""
    best = {}
    if not HUB.exists():
        return best
    hub = json.loads(HUB.read_text())
    a3 = hub.get("audit3_summary") or {}
    for s in hub.get("strategies", []):
        info = a3.get(s.get("id"))
        if not info:
            continue
        cls = s.get("asset_class")
        prev = best.get(cls)
        if prev is None or info.get("gates_passed", 0) > prev["gates_passed"]:
            best[cls] = {"id": s["id"], "name": s["name"],
                         "verdict": info.get("verdict"),
                         "gates_passed": info.get("gates_passed", 0)}
    return best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--class", dest="cls", default=None)
    ap.add_argument("--family", default=None)
    args = ap.parse_args()

    classes = [args.cls] if args.cls else list(BASKET)
    fams = [args.family] if args.family else FAMILIES
    n_variants = len(classes) * len(fams)
    n_trials = max(GLOBAL_TRIAL_FLOOR, n_variants)

    cache = {}
    results = {}
    for cls in classes:
        for fam in fams:
            trs = []
            for sym in BASKET[cls]:
                try:
                    if sym not in cache:
                        cache[sym] = bars(sym)
                    trs.extend(trades_for(fam, sym, cache[sym], COST_BPS[cls]))
                except FileNotFoundError:
                    continue
            if not trs:
                continue
            s = summary(trs)
            if s["n"] < 20:
                continue
            cell = gate_cell(trs, n_trials)
            cell.update({"family": fam, "asset_class": cls, "summary": s,
                         "universe": BASKET[cls]})
            results["%s|%s" % (fam, cls)] = cell

    ranked = sorted(results.values(), key=lambda c: -(c.get("dsr") or 0))
    hub = hub_best_by_class()

    print("\n%-26s %-10s %5s %8s %8s %8s %7s %6s %-12s"
          % ("family", "class", "n", "mean%", "ci_lo", "excess_lo", "dsr", "split", "verdict"))
    for c in ranked[:40]:
        print("%-26s %-10s %5d %+8.3f %+8.3f %+8.3f %7s %6s %-12s"
              % (c["family"], c["asset_class"], c["n"], c.get("mean") or 0,
                 c.get("ci_lo") or 0, c.get("excess_ci_lo") or 0,
                 c.get("dsr"), c.get("split_ok"), c["verdict"]))

    print("\nBest hub row per class (gates passed):")
    for cls, b in sorted(hub.items()):
        print("  %-10s %-10s %-24s gates=%d"
              % (cls, b["id"], b["name"][:24], b["gates_passed"]))

    winners = [c for c in ranked if c["verdict"] in ("PROVEN_T2", "CANDIDATE")]
    print("\n%d cell(s) reached CANDIDATE or better out of %d tested (n_trials=%d)"
          % (len(winners), len(results), n_trials))

    if args.dry_run:
        print("dry run: ledger not written")
        return 0

    ledger = {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "note": ("Exploratory sweep of %d families across %d classes. Entries at "
                 "next-bar open; per-class costs; DSR corrected for n_trials=%d. "
                 "BACKTEST tier only - nothing here is forward evidence."
                 % (len(fams), len(classes), n_trials)),
        "n_variants": len(results), "n_trials": n_trials,
        "families": fams, "classes": classes,
        "cells": results,
        "ranked_top": [c["family"] + "|" + c["asset_class"] for c in ranked[:50]],
        "winners": [c["family"] + "|" + c["asset_class"] for c in winners],
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = str(OUT) + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(ledger, fh, indent=1)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, OUT)
    print("wrote", OUT.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
