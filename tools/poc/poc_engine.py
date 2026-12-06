"""
poc_engine.py — shared backtest engine for the strategy PoCs.

Mirrors the fleet's scoring conventions (dual net convention, moving-block
bootstrap, MIN_N=30, alpha=0.025, KILL when both 97.5% CIs < 0, cost from
COST_BP) but recomputes signals from raw price data instead of reading the
at_local_picks ledger.

Trade simulation (lookahead-safe):
  - signal computed on bar close t
  - position effective from NEXT bar open
  - exit when signal flips or series ends
  - per-trade gross return = (exit - entry)/entry * direction, minus cost bp
"""
import json, math, random, statistics as st, datetime as dt

random.seed(2026)

COST_BP = {"FOREX": 3, "EQUITY": 10, "STOCKS": 12, "ETF": 6, "FUTURES": 5,
           "COMMODITY": 10, "BOND": 12, "CRYPTO": 25}
DEFAULT_COST_BP = 20
ALPHA = 0.025
MIN_N = 30


def bb_means(v, iters=2500):
    n = len(v)
    if n < 2:
        return [0.0]
    b = min(max(2, int(round(n ** (1.0 / 3.0))) * 2), max(2, n // 3))
    out = []
    for _ in range(iters):
        cur = []
        while len(cur) < n:
            s = random.randrange(n)
            cur.extend(v[s:s + b])
        out.append(st.mean(cur[:n]))
    return sorted(out)


def dual(exec_nets, n_flat, cost):
    if len(exec_nets) < 2:
        return None
    mA = st.mean(exec_nets); sA = bb_means(exec_nets)
    pA = sum(1 for x in sA if x <= 0) / len(sA)
    allv = exec_nets + [-cost] * n_flat
    mB = st.mean(allv); sB = bb_means(allv)
    pB = sum(1 for x in sB if x <= 0) / len(sB)
    if pA <= ALPHA and mA > 0 and pB <= ALPHA and mB > 0:
        v = "EDGE"
    elif (pA <= ALPHA and mA > 0) or (pB <= ALPHA and mB > 0):
        v = "CONTESTED"
    else:
        v = "no-edge"
    if sA[int(0.975 * len(sA))] < 0 and sB[int(0.975 * len(sB))] < 0:
        v = "KILL"
    return dict(n_exec=len(exec_nets), n_flat=n_flat,
                flat_pct=100.0 * n_flat / max(1, len(exec_nets) + n_flat),
                net_A=mA, p_A=pA, net_B=mB, p_B=pB, verdict=v,
                median_A=st.median(exec_nets), worst_A=min(exec_nets), best_A=max(exec_nets))


def backtest(close, signal, cost_bp, open_=None, ts=None):
    """
    close: 1-D array (float), bar closes.
    signal: 1-D array of +1 / -1 / 0, same length (target position computed
           from data available at that bar's close).
    ts: optional parallel array of ISO timestamps per bar.
    Returns (trades, flats, records) where records is a list of per-trade
    dicts for hub evidence.trades[].

    Causality: a signal decided at close[i] is executed at the NEXT bar's
    open (open[i+1]). No lookahead.
    """
    cost = cost_bp / 10000.0   # bp -> decimal fraction
    if open_ is None:
        open_ = close
    trades = []
    flats = 0
    pos = 0
    entry = None
    entry_i = None
    entry_ts = None
    records = []
    for i in range(1, len(close)):
        tgt = signal[i - 1]      # decision from previous close
        if tgt == pos:
            continue
        if pos != 0:
            exit_p = open_[i]
            gross = (exit_p - entry) / entry * pos
            net = gross - cost
            trades.append(net)
            records.append({
                "symbol": None, "side": "LONG" if pos > 0 else "SHORT",
                "entry_ts": entry_ts, "entry_px": round(float(entry), 6),
                "exit_ts": (ts[i] if ts is not None else None),
                "exit_px": round(float(exit_p), 6),
                "exit_reason": "signal_flip",
                "cost_bps_rt": cost_bp,
                "gross_pct": round(gross * 100.0, 4),
                "net_pct": round(net * 100.0, 4),
                "tier": "closed",
            })
            pos = 0; entry = None; entry_i = None; entry_ts = None
        if tgt != 0:
            pos = tgt
            entry = open_[i]
            entry_i = i
            entry_ts = (ts[i] if ts is not None else None)
    if pos != 0:
        gross = (close[-1] - entry) / entry * pos
        net = gross - cost
        trades.append(net)
        records.append({
            "symbol": None, "side": "LONG" if pos > 0 else "SHORT",
            "entry_ts": entry_ts, "entry_px": round(float(entry), 6),
            "exit_ts": (ts[-1] if ts is not None else None),
            "exit_px": round(float(close[-1]), 6),
            "exit_reason": "window_end",
            "cost_bps_rt": cost_bp,
            "gross_pct": round(gross * 100.0, 4),
            "net_pct": round(net * 100.0, 4),
            "tier": "open",
        })
    return trades, flats, records


def report(name, asset, trades, flats, cost_bp, meta=None):
    d = dual(trades, flats, cost_bp / 10000.0) or {}
    if len(trades) < MIN_N:
        d = dict(d); d["verdict_raw"] = d.get("verdict"); d["verdict"] = "too-thin"
    for k in ("net_A", "net_B", "median_A", "worst_A", "best_A"):
        if k in d and isinstance(d[k], (int, float)):
            d[k] = round(d[k] * 100.0, 4)   # decimal -> percent for reporting
    print(f"[{name}] {asset}: n={d.get('n_exec',0)} flats={d.get('n_flat',0)} "
          f"cost={cost_bp}bp A={d.get('net_A',0):+.3f}% "
          f"B={d.get('net_B',0):+.3f}% -> {d.get('verdict')}")
    print(f"        median={d.get('median_A',0):+.3f} worst={d.get('worst_A',0):+.2f} "
          f"best={d.get('best_A',0):+.2f} winrate={100.0*sum(1 for x in trades if x>0)/max(1,len(trades)):.1f}%")
    return {"strategy": name, "asset": asset, "rows": len(trades), **d,
            "meta": meta or {}}
