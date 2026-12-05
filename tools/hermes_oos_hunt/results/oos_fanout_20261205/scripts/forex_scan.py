import os, json, math
import pandas as pd
import numpy as np
import sys
sys.path.insert(0, r"C:/Users/zerou/fte_repo/tools/hermes_oos_hunt")
from engine import summarize, Trade, get_series, sma
import candidates as C

# ---------- accept_candidate battery (oos-hunt-gates.md) ----------
FOREX_FLOOR_BPS = 25
NET_EDGE_THRESH = 1.5 * FOREX_FLOOR_BPS / 100.0  # 0.375 %

def accept_candidate(stats, cls="FOREX"):
    reason = []
    if stats is None:
        return False, ["no trades"]
    mn = stats.get("mean_net")
    if mn is None or mn < NET_EDGE_THRESH:
        reason.append(f"net_edge mean_net={mn if mn is not None else 'NA'} < 0.375")
    # tail: mean net after dropping top-5% trades > 0
    tail = stats.get("tail")
    if tail is None or tail <= 0:
        reason.append(f"tail {tail} <= 0")
    is_ = stats.get("is_")
    if is_ is None or is_.get("n", 0) < 30:
        reason.append(f"is_coverage IS n={is_.get('n') if is_ else 0} < 30")
    oos = stats.get("oos")
    if oos is None or oos.get("n", 0) < 30:
        reason.append(f"oos_n OOS n={oos.get('n') if oos else 0} < 30")
    # wr_skew
    wr = stats.get("wr", 0)
    skew = stats.get("skew")
    if not (wr >= 50.0 or (skew is not None and abs(skew) < 2.0)):
        reason.append(f"wr_skew WR={wr:.2f} skew={skew} fails (WR>=50 or |skew|<2)")
    return (len(reason) == 0), reason

def enrich(stats, trades):
    nets = np.array([t.net_pct for t in trades])
    gross = np.array([t.gross_pct for t in trades])
    n = len(nets)
    tail = 0.0
    if n > 0:
        k = int(math.ceil(0.05 * n))
        rest = np.sort(nets)[: n - k] if n - k > 0 else nets
        tail = float(rest.mean())
    skew = float(pd.Series(nets).skew()) if n > 2 else 0.0
    stats = dict(stats)
    stats["tail"] = tail
    stats["skew"] = skew
    if stats.get("is_"):
        stats["is_"] = dict(stats["is_"])
    if stats.get("oos"):
        stats["oos"] = dict(stats["oos"])
    return stats

# ---------- cache freshness ----------
fresh = {}
for s in ["AUDUSD=X","EURUSD=X","GBPUSD=X","USDJPY=X","USDCAD=X","NZDUSD=X","USDCHF=X","EURGBP=X","EURCHF=X","EURJPY=X","GBPJPY=X"]:
    df = get_series("FOREX", s)
    fresh[s] = str(df.index[-1].date())

base = get_series("FOREX", "EURUSD=X")
last_bar = base.index[-1]
print("LAST_FULL_BAR", last_bar.date(), "idx", base.index.get_loc(last_bar))

# ---------- Evaluate each candidate ----------
results = {}

# R7 month-end reversal
t7 = C.r7_fx_month_end_rev()
s7 = enrich(summarize(t7), t7)
# signal state at last bar: is last bar one of the last-3 trading days of its month and r20 < -0.01?
def r7_state():
    out = []
    for sym in ["EURUSD=X","GBPUSD=X","USDJPY=X","AUDUSD=X"]:
        df = get_series("FOREX", sym)
        idx = df.index
        y, m = last_bar.year, last_bar.month
        sub = idx[(idx.year == y) & (idx.month == m)]
        if len(sub) < 10:
            continue
        last3 = set(sub[-3:])
        if last_bar not in last3:
            continue
        i0 = idx.get_loc(last_bar)
        if i0 < 21:
            continue
        c = df["Close"]
        r20 = c.iloc[i0] / c.iloc[i0 - 20] - 1
        if r20 < -0.01:
            out.append((sym, "LONG", r20))
    return out
r7_state = r7_state()
results["R7_fx_month_end_rev"] = dict(trades=len(t7), stats=s7, state=r7_state)

# R8 SMA200
t8 = C.r8_fx_sma200()
s8 = enrich(summarize(t8), t8)
def r8_state():
    out = []
    for sym in ["EURUSD=X","GBPUSD=X","USDJPY=X","AUDUSD=X"]:
        df = get_series("FOREX", sym)
        c = df["Close"]
        pos = (c > sma(c, 200)).astype(float)
        pos = pos.fillna(0.0)
        vals = pos.values
        last_i = len(vals) - 1
        # find last flip
        flip = None
        for i in range(1, last_i + 1):
            if vals[i] != vals[i - 1]:
                flip = i
        state = "LONG" if vals[last_i] > 0 else ("SHORT" if vals[last_i] < 0 else "FLAT")
        out.append(dict(sym=sym, state=state, last_flip_idx=flip,
                        last_flip_date=str(df.index[flip].date()) if flip is not None else None,
                        flip_at_last=(flip == last_i),
                        ref_close=float(df["Close"].iloc[last_i]),
                        sma200=float(sma(c,200).iloc[last_i])))
    return out
r8_state = r8_state()
results["R8_fx_sma200"] = dict(trades=len(t8), stats=s8, state=r8_state)

# R14 monthly momentum
t14 = C.r14_fx_monthly_momentum()
s14 = enrich(summarize(t14), t14)
def r14_state():
    # latest month-end signal bar in base universe
    months = sorted(set((d.year, d.month) for d in base.index))
    last_sig = None
    for (y, m) in months:
        sub = base.index[(base.index.year == y) & (base.index.month == m)]
        if len(sub) < 5:
            continue
        f = sub[-1]
        last_sig = f
    # new entry only if the most recent signal bar is the last closed bar
    is_new = (last_sig == last_bar)
    after = base.index[base.index > last_sig]
    mon_in = after[0] if len(after) else None
    return dict(last_signal_bar=str(last_sig.date()), signal_at_last=is_new,
                entry_next_open=str(mon_in.date()) if mon_in is not None else None)
r14_state = r14_state()
results["R14_fx_monthly_momentum"] = dict(trades=len(t14), stats=s14, state=r14_state)

# R23 dual momentum
t23 = C.r23_fx_dual_momentum()
s23 = enrich(summarize(t23), t23)
r23_state = dict(r14_state)  # same cadence
results["R23_fx_dual_momentum"] = dict(trades=len(t23), stats=s23, state=r23_state)

# ---------- gate verdicts ----------
verdicts = {}
for k, v in results.items():
    ok, why = accept_candidate(v["stats"], "FOREX")
    verdicts[k] = dict(pass_gates=ok, reasons=why)

for k in ["R7_fx_month_end_rev","R8_fx_sma200","R14_fx_monthly_momentum","R23_fx_dual_momentum"]:
    v = results[k]
    st = v["stats"]
    print("=" * 70)
    print(k, "trades", v["trades"], "| gate pass:", verdicts[k]["pass_gates"], verdicts[k]["reasons"])
    print("  mean_net %.4f t %.2f pf %.2f wr %.1f tail %.4f skew %.2f" % (st["mean_net"], st["t"], st["pf"], st["wr"], st["tail"], st["skew"]))
    if st.get("is_"):
        print("  IS n%d mean %.4f t %.2f wr %.1f" % (st["is_"]["n"], st["is_"]["mean"], st["is_"]["t"], st["is_"]["wr"]))
    if st.get("oos"):
        print("  OOS n%d mean %.4f t %.2f wr %.1f pf %.2f" % (st["oos"]["n"], st["oos"]["mean"], st["oos"]["t"], st["oos"]["wr"], st["oos"]["pf"]))
    print("  state:", v["state"])

print("FRESH", json.dumps(fresh))
print("DUMP", json.dumps({k: verdicts[k] for k in verdicts}))
