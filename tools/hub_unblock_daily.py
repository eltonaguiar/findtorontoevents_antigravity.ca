#!/usr/bin/env python3
"""Unblock hub rows that sat at n=0 only because no local data path existed.

Four declared registry rules are measurable on data already in this repo:

  EQ-07 vix_term_structure   literal  VIX/VIX3M hysteresis -> long SPY
  CR-04 weekend_gap_fade     literal  Fri-close -> Sun-open gap > 2 ATR on BTC/ETH
  EQ-06 breadth_thrust       PROXY    advance/decline of the 29-symbol hub panel
  EQ-09 low_vol_anomaly      PROXY    lowest 60d vol of 6 liquid names, monthly

The two proxies are pre-registered (H-287, H-288) before this file was first run,
with the IS/OOS split fixed up front: IS <= 2018-12-31, OOS >= 2019-01-01.

    python3 tools/hub_unblock_daily.py [--json PATH]
"""
import json
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.registry_measure import COST, frame, hold, ind, mk, scan, stats  # noqa: E402

IS_END = "2018-12-31"
OOS_START = "2019-01-01"
PANEL = os.path.join(ROOT, "data", "cache", "hub_scan")


def _split(trades):
    return ([t for t in trades if t["entry_ts"] <= IS_END],
            [t for t in trades if t["entry_ts"] >= OOS_START])


def _metric(tr, key):
    """(mean, t) on the metric the hypothesis is actually about."""
    xs = [t[key] for t in tr if isinstance(t.get(key), (int, float))]
    if len(xs) < 2:
        return (None, None)
    mu = sum(xs) / len(xs)
    var = sum((x - mu) ** 2 for x in xs) / (len(xs) - 1)
    return (mu, (mu / ((var / len(xs)) ** 0.5)) if var > 0 else None)


def _verdict(tr, key, need=30, tmin=2.0):
    """One word per half, from the pre-registered threshold."""
    if not tr or len(tr) < need:
        return "DESCRIPTIVE(n<%d)" % need
    mu, t = _metric(tr, key)
    if mu is None:
        return "NO_DATA"
    if mu > 0 and (t or 0) >= tmin:
        return "PASS"
    return "WEAK(+)" if mu > 0 else "FAIL"


# ------------------------------------------------------------------ rules
def eq07_vix_term_structure():
    """VIX/VIX3M < 0.9 -> long SPY; flat once the curve goes > 1.0 (hysteresis).

    The row's `hold` field says 1w, but the rule text defines the exit as a curve
    state, not a clock. State-based exit is what the text says, so that is what is
    measured; a clock exit would silently be a different rule.
    """
    vix, vix3m, spy = frame("VIX"), frame("VIX3M"), frame("SPY")
    if vix is None or vix3m is None or spy is None:
        return []
    ratio = (vix["close"] / vix3m["close"].reindex(vix.index, method="ffill")).dropna()
    exp, on = [], False
    for r in ratio.values:
        if not on and r < 0.9:
            on = True
        elif on and r > 1.0:
            on = False
        exp.append(on)
    e = pd.Series(exp, index=ratio.index).reindex(spy.index, method="ffill").fillna(False)
    return hold(spy, "SPY", e, COST["ETF"])


def cr04_weekend_gap_fade():
    """Fade a Friday-close -> Sunday-open gap wider than 2 ATR (long gap down)."""
    out = []
    for sym in ("BTC-USD", "ETH-USD"):
        df = frame(sym)
        if df is None:
            continue
        a = ind(df)["atr"] / df["close"]          # ATR as a fraction of price
        dow = df.index.dayofweek
        long_sig = pd.Series(False, index=df.index)
        short_sig = pd.Series(False, index=df.index)
        for k in range(3, len(df)):
            # Sunday(6) <- Saturday(5) <- Friday(4): the gap is only knowable at the
            # Sunday open, so the signal sits on the Saturday bar and `scan` enters at
            # the Sunday open. No lookahead: nothing from Sunday is used early.
            if not (dow[k] == 6 and dow[k - 1] == 5 and dow[k - 2] == 4):
                continue
            fri_close = float(df["close"].iloc[k - 3])
            sun_open = float(df["open"].iloc[k])
            av = float(a.iloc[k - 3])
            if not np.isfinite(av) or av <= 0 or fri_close <= 0:
                continue
            gap = sun_open / fri_close - 1.0
            if gap < -2.0 * av:
                long_sig.iloc[k - 1] = True
            elif gap > 2.0 * av:
                short_sig.iloc[k - 1] = True
        out += scan(df, sym, long_sig, short_sig, COST["CRYPTO"], max_bars=1, warmup=20)
    return out


def _panel_returns():
    """Daily returns of every symbol in the local hub panel, aligned on date."""
    cols = {}
    for fn in sorted(os.listdir(PANEL)):
        if not fn.endswith("_1d.csv"):
            continue
        sym = fn[:-7]
        try:
            df = pd.read_csv(os.path.join(PANEL, fn), parse_dates=["Date"]).set_index("Date")
        except Exception:
            continue
        if "close" in df.columns and len(df) > 300:
            cols[sym] = df["close"].pct_change()
    return pd.DataFrame(cols)


def eq06_breadth_thrust():
    """PROXY (H-287): advance/decline of the panel, 10d EMA crossing above 1.5."""
    rets = _panel_returns()
    spy = frame("SPY")
    if rets.empty or spy is None:
        return []
    adv = (rets > 0).sum(axis=1)
    dec = (rets < 0).sum(axis=1).clip(lower=1)
    ratio = (adv / dec)
    ema = ratio.ewm(span=10, adjust=False).mean()
    cross = (ema > 1.5) & (ema.shift(1) <= 1.5)
    sig = cross.reindex(spy.index, method="ffill").fillna(False).astype(bool)
    return scan(spy, "SPY", sig, None, COST["ETF"], max_bars=21, warmup=10)


def eq09_low_vol_anomaly():
    """PROXY (H-288): each month-end the lowest 60d realised vol of 6 names, hold 21 bars.

    Scored as excess over SPY for the identical window: the rule is a relative
    claim, so a long-only number that just rode beta is not evidence for it.
    """
    names = ["AAPL", "MSFT", "NVDA", "QQQ", "IWM", "SPY"]
    dfs = {s: frame(s) for s in names}
    dfs = {k: v for k, v in dfs.items() if v is not None and len(v) > 400}
    spy = dfs.get("SPY")
    if spy is None or len(dfs) < 4:
        return []
    vol = {k: v["close"].pct_change().rolling(60).std() for k, v in dfs.items()}
    out = []
    # registry_measure.month_ends marks the first and last 3 trading days of each
    # month for event windows - not a rebalance calendar. The last trading day of
    # each calendar month is what a monthly rebalance actually means.
    ends = list(spy.groupby(spy.index.to_period("M")).tail(1).index)
    for m in ends:
        cand = [(float(vol[k].get(m, np.nan)), k) for k in dfs if k != "SPY"]
        cand = [(v, k) for v, k in cand if np.isfinite(v)]
        if not cand:
            continue
        _, pick = min(cand)
        df = dfs[pick]
        pos = df.index.get_indexer([m], method="ffill")[0]
        if pos < 0 or pos + 22 >= len(df):
            continue
        i = pos + 1
        entry = float(df["open"].iloc[i])
        j = min(i + 21, len(df) - 1)
        exit_px = float(df["close"].iloc[j])
        t = mk(pick, "LONG", i, entry, j, exit_px, "TIME", df, COST["EQUITY"])
        se = float(spy["open"].reindex([df.index[i]], method="ffill").iloc[0])
        sx = float(spy["close"].reindex([df.index[j]], method="ffill").iloc[0])
        bench = (sx / se - 1.0) * 100.0 - COST["ETF"] / 100.0
        t["bench_net_pct"] = round(bench, 4)
        t["excess_pct"] = round(t["net_pct"] - bench, 4)
        out.append(t)
    return out


def _stablecoin_supply():
    """Total stablecoin circulating supply (peggedUSD) from DefiLlama, cached.

    CR-05 was blocked as "no data" only because nothing had ever fetched it.
    DefiLlama serves the whole history as one JSON array with no key required.
    """
    # A committed copy first: data/cache is gitignored, so a claim that reads only
    # from the cache cannot be reproduced on a fresh clone. The committed snapshot
    # makes the CR-05 measurement auditable; the network fetch is the fallback.
    committed = os.path.join(ROOT, "reports", "stablecoin_supply_history.csv")
    if os.path.exists(committed):
        df = pd.read_csv(committed, parse_dates=["date"]).set_index("date").sort_index()
        return df["total_usd"]
    cache = os.path.join(ROOT, "data", "cache", "stablecoins", "total_supply.csv")
    if not os.path.exists(cache):
        import urllib.request
        os.makedirs(os.path.dirname(cache), exist_ok=True)
        with urllib.request.urlopen("https://stablecoins.llama.fi/stablecoincharts/all",
                                    timeout=90) as fh:
            raw = json.load(fh)
        rows = []
        for r in raw:
            v = (r.get("totalCirculating") or {}).get("peggedUSD")
            if v is None:
                continue
            rows.append((pd.to_datetime(int(r["date"]), unit="s").date().isoformat(), v))
        pd.DataFrame(rows, columns=["date", "total_usd"]).drop_duplicates("date") \
            .to_csv(cache, index=False)
        print("  CR-05: cached %d days of stablecoin supply -> %s" % (len(rows), cache))
    df = pd.read_csv(cache, parse_dates=["date"]).set_index("date").sort_index()
    return df["total_usd"]


def cr05_stablecoin_supply():
    """Total stablecoin supply +1% w/w -> long BTC and ETH for 5 bars."""
    try:
        sup = _stablecoin_supply()
    except Exception as e:  # network or schema change: report, never fake
        print("  CR-05: stablecoin supply unavailable:", e)
        return []
    fire = sup.pct_change(7) > 0.01
    out = []
    for sym in ("BTC-USD", "ETH-USD"):
        df = frame(sym)
        if df is None:
            continue
        sig = fire.reindex(df.index, method="ffill").fillna(False)
        sig = sig.infer_objects(copy=False).astype(bool)
        out += scan(df, sym, sig, None, COST["CRYPTO"], max_bars=5, warmup=30)
    return out


RULES = [
    ("EQ-07", "vix_term_structure", "literal", eq07_vix_term_structure, "net_pct"),
    ("CR-05", "stablecoin_supply", "literal (DefiLlama)", cr05_stablecoin_supply, "net_pct"),
    ("CR-04", "weekend_gap_fade", "literal", cr04_weekend_gap_fade, "net_pct"),
    ("EQ-06", "breadth_thrust", "PROXY H-287", eq06_breadth_thrust, "net_pct"),
    ("EQ-09", "low_vol_anomaly", "PROXY H-288", eq09_low_vol_anomaly, "excess_pct"),
]


def main():
    rows, payload = [], {}
    for rid, name, kind, fn, key in RULES:
        trades = fn()
        is_, oos = _split(trades)
        def st(tr):
            s = stats(tr)
            if key != "net_pct":
                mu, tv = _metric(tr, key)
                s["mean_" + key] = round(mu, 4) if mu is not None else None
                s["t_" + key] = round(tv, 2) if tv is not None else None
            return s
        rows.append((rid, name, kind, st(is_), st(oos), st(trades),
                     _verdict(is_, key), _verdict(oos, key)))
        payload[rid] = {"name": name, "kind": kind, "is": st(is_), "oos": st(oos),
                        "all": st(trades), "trades": trades,
                        "trades_is": is_, "trades_oos": oos}

    print(f"{'id':<7}{'rule':<22}{'kind':<12}{'n_all':>6}{'n_oos':>6}"
          f"{'mean_all':>10}{'t_all':>8}{'oos_mean':>10}{'oos_t':>8}  IS / OOS")
    for rid, name, kind, si, so, sa, vi, vo in rows:
        _k = "excess_pct" if rid == "EQ-09" else "net_pct"
        m, t = _metric(payload[rid]["trades"], _k)
        mo, to = _metric(payload[rid]["trades_oos"], _k)
        print(f"{rid:<7}{name:<22}{kind:<12}{sa['n']:>6}{so['n']:>6}"
              f"{(m if m is not None else float('nan')):>10.3f}"
              f"{(t if t is not None else float('nan')):>8.2f}"
              f"{(mo if mo is not None else float('nan')):>10.3f}"
              f"{(to if to is not None else float('nan')):>8.2f}  {vi} / {vo}")

    out = sys.argv[sys.argv.index("--json") + 1] if "--json" in sys.argv else None
    if out:
        with open(out, "w") as fh:
            json.dump(payload, fh, indent=1, default=str)
        print("wrote", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
