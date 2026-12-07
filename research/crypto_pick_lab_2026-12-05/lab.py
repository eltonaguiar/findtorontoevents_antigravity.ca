#!/usr/bin/env python3
"""crypto_pick_lab — variation backtests + live signal snapshot for open markets.

Date: 2026-12-05 (Saturday). Open markets right now: CRYPTO + MEMECOIN only.
Data: tools/crypto_bars.fetch_klines 4h bars, ~166-day window (996 bars/symbol),
      pinned to Binance-primary chain. PEPE listed as PEPEUSDT (1000PEPEUSDT
      is not served by the Binance mirrors).
Paper only. No orders.

Variations tested (all LONG-ONLY where direction allows, cost 15 bps round trip):
  V1 rsi_mr        RSI(14)<30 long; exit RSI>55 or 12-bar max hold; close-stop -4%
  V2 bb_mr         z=(close-SMA20)/std20 <= -2.0 long; exit z>=0 or 10-bar hold; stop -4%
  V3 macd_cross    MACD(12,26,9) bullish cross long; exit bearish cross or 18-bar hold
  V4 donchian_bo   close > 20-bar high long; exit close < 10-bar low or 18-bar hold
  V5 trend_ride    close>SMA50 and SMA20>SMA50 long; exit close<SMA20
Metrics: n, WR, mean net bps, trade-level t, entry-date clustered t, PF,
         bootstrap 95% CI on mean (block=6 trades), max adverse run.
Gate checks in the spirit of audit3: G0 n>=20, G1 one-sided binomial WR>0.5
using the hub's own overflow-safe _binom_sf, G2 bootstrap CI lo>0.
"""
from __future__ import annotations

import json
import math
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from tools.strategy_hub import _binom_sf  # hub's overflow-safe gate function
    HAVE_HUB_BINOM = True
except Exception:  # pragma: no cover
    HAVE_HUB_BINOM = False

    def _binom_sf(wins: int, n: int) -> float:  # naive fallback
        total = 0.0
        for k in range(wins, n + 1):
            total += math.comb(n, k) * 0.5**n
        return total

COST_RT = 0.0015  # 15 bps round trip
UNIVERSE_FILE = Path("/tmp/universe_4h.json")

MEMECOIN = {"DOGEUSDT", "SHIBUSDT", "PEPEUSDT", "WIFUSDT", "BONKUSDT", "FLOKIUSDT"}
MAJORS = {"BTCUSDT", "ETHUSDT", "SOLUSDT", "LINKUSDT", "ADAUSDT", "AVAXUSDT"}


# ---------------------------------------------------------------- indicators
def sma(xs, n):
    out = [None] * len(xs)
    s = 0.0
    for i, x in enumerate(xs):
        s += x
        if i >= n:
            s -= xs[i - n]
        if i >= n - 1:
            out[i] = s / n
    return out


def std(xs, n):
    out = [None] * len(xs)
    for i in range(n - 1, len(xs)):
        w = xs[i - n + 1:i + 1]
        m = sum(w) / n
        out[i] = math.sqrt(sum((x - m) ** 2 for x in w) / n)
    return out


def ema(xs, n):
    out = [None] * len(xs)
    k = 2.0 / (n + 1)
    prev = None
    for i, x in enumerate(xs):
        if i == n - 1:
            prev = sum(xs[:n]) / n
            out[i] = prev
        elif prev is not None:
            prev = x * k + prev * (1 - k)
            out[i] = prev
    return out


def rsi(closes, n=14):
    out = [None] * len(closes)
    ag = al = None
    for i in range(1, len(closes)):
        ch = closes[i] - closes[i - 1]
        g, l = max(ch, 0.0), max(-ch, 0.0)
        if i == n:  # seed
            ag = sum(max(closes[j] - closes[j - 1], 0) for j in range(1, n + 1)) / n
            al = sum(max(closes[j - 1] - closes[j], 0) for j in range(1, n + 1)) / n
        elif ag is not None:
            ag = (ag * (n - 1) + g) / n
            al = (al * (n - 1) + l) / n
        if ag is not None and al is not None:
            out[i] = 100.0 if al == 0 else 100.0 - 100.0 / (1 + ag / al)
    return out


def macd(closes):
    e12, e26 = ema(closes, 12), ema(closes, 26)
    line = [None if a is None or b is None else a - b for a, b in zip(e12, e26)]
    valid = [x for x in line if x is not None]
    sig_line = ema(valid, 9)
    sig = [None] * (len(line) - len(valid)) + sig_line
    hist = [None if l is None or s is None else l - s for l, s in zip(line, sig)]
    return line, sig, hist


# ---------------------------------------------------------------- backtest
def replay(closes, highs, lows, entry_idx, exit_idx, entry_px, exit_px, stop_px=None):
    """One trade. Returns net bps. stop_px honoured if breached intrabar (conservative:
    assume stop hit at stop price, no gap credit)."""
    pnl = exit_px / entry_px - 1.0
    if stop_px is not None:
        lo = min(lows[entry_idx:exit_idx + 1])
        if lo <= stop_px:
            pnl = stop_px / entry_px - 1.0
    return (pnl - COST_RT) * 10000.0


def run_variant(closes, highs, lows, variant):
    """Signal definitions operate on bar i's close; entry at bar i close;
    exit evaluated from bar i+1. Returns list of (entry_i, exit_i, net_bps)."""
    n = len(closes)
    trades = []

    if variant == "rsi_mr":
        r = rsi(closes, 14)
        i = 20
        while i < n - 1:
            if r[i] is not None and r[i] < 30:
                entry = closes[i]
                stop = entry * 0.96
                j = i + 1
                exit_i = None
                while j < min(i + 13, n):
                    if lows[j] <= stop:
                        exit_i = j
                        break
                    if r[j] is not None and r[j] > 55:
                        exit_i = j
                        break
                    j += 1
                if exit_i is None:
                    exit_i = min(i + 12, n - 1)
                trades.append((i, exit_i, replay(closes, highs, lows, i, exit_i,
                                                  entry, closes[exit_i], stop)))
                i = exit_i + 1
            else:
                i += 1

    elif variant == "bb_mr":
        m, s = sma(closes, 20), std(closes, 20)
        i = 20
        while i < n - 1:
            if m[i] is not None and s[i] and s[i] > 0:
                z = (closes[i] - m[i]) / s[i]
                if z <= -2.0:
                    entry = closes[i]
                    stop = entry * 0.96
                    j = i + 1
                    exit_i = None
                    while j < min(i + 11, n):
                        if lows[j] <= stop:
                            exit_i = j
                            break
                        if m[j] is not None and s[j] and s[j] > 0:
                            zj = (closes[j] - m[j]) / s[j]
                            if zj >= 0:
                                exit_i = j
                                break
                        j += 1
                    if exit_i is None:
                        exit_i = min(i + 10, n - 1)
                    trades.append((i, exit_i, replay(closes, highs, lows, i, exit_i,
                                                     entry, closes[exit_i], stop)))
                    i = exit_i + 1
            i += 1

    elif variant == "macd_cross":
        line, sig, hist = macd(closes)
        i = 30
        while i < n - 1:
            if hist[i] is not None and hist[i - 1] is not None and \
               hist[i - 1] <= 0 < hist[i]:
                entry = closes[i]
                j = i + 1
                exit_i = None
                while j < min(i + 19, n):
                    if hist[j] is not None and hist[j] < 0:
                        exit_i = j
                        break
                    j += 1
                if exit_i is None:
                    exit_i = min(i + 18, n - 1)
                trades.append((i, exit_i, replay(closes, highs, lows, i, exit_i,
                                                 entry, closes[exit_i])))
                i = exit_i + 1
            else:
                i += 1

    elif variant == "donchian_bo":
        i = 55
        while i < n - 1:
            hh = max(highs[i - 20:i])
            if closes[i] > hh:
                entry = closes[i]
                j = i + 1
                exit_i = None
                while j < min(i + 19, n):
                    ll = min(lows[max(0, j - 10):j])
                    if closes[j] < ll:
                        exit_i = j
                        break
                    j += 1
                if exit_i is None:
                    exit_i = min(i + 18, n - 1)
                trades.append((i, exit_i, replay(closes, highs, lows, i, exit_i,
                                                 entry, closes[exit_i])))
                i = exit_i + 1
            else:
                i += 1

    elif variant == "trend_ride":
        m20, m50 = sma(closes, 20), sma(closes, 50)
        i = 51
        while i < n - 1:
            if m20[i] is not None and m50[i] is not None and \
               closes[i] > m50[i] and m20[i] > m50[i]:
                entry = closes[i]
                j = i + 1
                exit_i = None
                while j < n:
                    if m20[j] is not None and closes[j] < m20[j]:
                        exit_i = j
                        break
                    j += 1
                if exit_i is None:
                    exit_i = n - 1
                trades.append((i, exit_i, replay(closes, highs, lows, i, exit_i,
                                                 entry, closes[exit_i])))
                i = exit_i + 1
            else:
                i += 1
    return trades


def clustered_t(trades_by_day):
    """t-statistic on daily-mean net bps (entry-date clustered)."""
    days = sorted(trades_by_day)
    means = [sum(trades_by_day[d]) / len(trades_by_day[d]) for d in days]
    if len(means) < 3:
        return None
    m = sum(means) / len(means)
    var = sum((x - m) ** 2 for x in means) / (len(means) - 1)
    if var <= 0:
        return None
    return m / math.sqrt(var / len(means))


def bootstrap_ci(vals, block=6, iters=2000, seed=42):
    rnd = random.Random(seed)
    n = len(vals)
    if n < block * 2:
        return None, None
    means = []
    for _ in range(iters):
        samp = []
        while len(samp) < n:
            st = rnd.randrange(0, n - block + 1)
            samp.extend(vals[st:st + block])
        means.append(sum(samp) / len(samp))
    means.sort()
    return means[int(0.025 * iters)], means[int(0.975 * iters)]


def day_key(entry_i, bars):
    ts = bars[entry_i]["timestamp"]
    return ts // (6 * 3600 * 1000)  # 6h buckets ~ daily-ish clustering


# ---------------------------------------------------------------- snapshot
def live_snapshot(bars):
    """Current signal state for the last closed bar."""
    closes = [b["close"] for b in bars]
    highs = [b["high"] for b in bars]
    lows = [b["low"] for b in bars]
    out = {}
    r = rsi(closes, 14)
    m, s = sma(closes, 20), std(closes, 20)
    line, sig, hist = macd(closes)
    m50 = sma(closes, 50)
    i = len(closes) - 1
    out["close"] = closes[-1]
    out["rsi"] = r[i]
    out["bb_z"] = (closes[i] - m[i]) / s[i] if m[i] and s[i] else None
    out["macd_hist"] = hist[i]
    out["macd_cross_up_recent"] = any(
        hist[j] is not None and hist[j - 1] is not None and hist[j - 1] <= 0 < hist[j]
        for j in range(max(1, i - 5), i + 1))
    out["donch20_hi"] = max(highs[i - 20:i])
    out["above_donch20"] = closes[i] > out["donch20_hi"]
    out["trend_up"] = bool(closes[i] > m50[i] and m[i] > m50[i]) if m50[i] and m[i] else False
    out["ret_30d_pct"] = (closes[-1] / closes[min(len(closes) - 181, len(closes) - 1)] - 1) * 100 if len(closes) > 181 else None
    out["ret_7d_pct"] = (closes[-1] / closes[max(0, i - 42)] - 1) * 100
    return out


def main():
    snap = json.load(open(UNIVERSE_FILE))
    results = {}
    for variant in ("rsi_mr", "bb_mr", "macd_cross", "donchian_bo", "trend_ride"):
        all_trades = []          # (symbol, entry_day, net_bps)
        per_sym = {}
        for sym, bars in snap.items():
            closes = [b["close"] for b in bars]
            highs = [b["high"] for b in bars]
            lows = [b["low"] for b in bars]
            ts = run_variant(closes, highs, lows, variant)
            recs = []
            for entry_i, exit_i, bps in ts:
                recs.append((day_key(entry_i, bars), bps))
                all_trades.append((sym, recs[-1][0], bps))
            per_sym[sym] = recs
        if not all_trades:
            results[variant] = {"n": 0}
            continue
        vals = [x[2] for x in all_trades]
        wins = sum(1 for v in vals if v > 0)
        n = len(vals)
        mean = sum(vals) / n
        # trade-level t
        var = sum((v - mean) ** 2 for v in vals) / (n - 1) if n > 1 else 0
        t_tr = mean / math.sqrt(var / n) if var > 0 else None
        # clustered t on 6h entry buckets
        by_day = {}
        for sym, d, bps in all_trades:
            by_day.setdefault(d, []).append(bps)
        t_cl = clustered_t(by_day)
        gross_win = sum(v for v in vals if v > 0)
        gross_loss = -sum(v for v in vals if v < 0)
        pf = gross_win / gross_loss if gross_loss > 0 else float("inf")
        ci_lo, ci_hi = bootstrap_ci(vals)
        p_g1 = _binom_sf(wins, n) if HAVE_HUB_BINOM else None
        # max drawdown of cumulative curve
        cum = peak = mdd = 0.0
        for v in vals:
            cum += v
            peak = max(peak, cum)
            mdd = min(mdd, cum - peak)
        results[variant] = {
            "n": n, "wr": wins / n, "mean_bps": mean, "t_trade": t_tr,
            "t_clustered": t_cl, "pf": pf, "ci_lo": ci_lo, "ci_hi": ci_hi,
            "p_g1": p_g1, "mdd_bps": mdd,
            "g0": n >= 20, "g1": p_g1 is not None and p_g1 <= 0.05,
            "g2": ci_lo is not None and ci_lo > 0,
            "per_sym_n": {s: len(r) for s, r in per_sym.items()},
        }
        print(f"{variant:12s} n={n:4d} wr={wins/n:5.1%} mean={mean:+7.1f}bps "
              f"t_tr={t_tr:+.2f} t_cl={(t_cl if t_cl is not None else float('nan')):+.2f} "
              f"pf={pf:.2f} ci=[{ci_lo if ci_lo is None else round(ci_lo,1)},"
              f"{ci_hi if ci_hi is None else round(ci_hi,1)}] mdd={mdd:.0f}bps "
              f"G1p={p_g1 if p_g1 is None else round(p_g1,4)}")

    print("\n--- live snapshot (last closed 4h bar) ---")
    live = {}
    for sym, bars in snap.items():
        live[sym] = live_snapshot(bars)
        l = live[sym]
        cls = "MEME" if sym in MEMECOIN else "MAJOR"
        print(f"{cls} {sym:10s} px={l['close']:<12.6g} rsi={l['rsi']:.1f} "
              f"bb_z={l['bb_z']:+.2f} hist={l['macd_hist']:+.5g} "
              f"cross_up={l['macd_cross_up_recent']} bo={l['above_donch20']} "
              f"trend={l['trend_up']} 7d={l['ret_7d_pct']:+.1f}%")

    json.dump({"variants": results, "live": live},
              open("/tmp/pick_lab_results.json", "w"), indent=1, default=str)
    print("\nsaved /tmp/pick_lab_results.json")


if __name__ == "__main__":
    main()