#!/usr/bin/env python
"""MEMECOIN cross-asset regime filter — candidate #4 (MEMECOIN-CROSSASSET-01).

Pre-declared spec (frozen 2026-12-05, see prereg_nextgen_2026-12-05.json):
  Signal (4h bar close t): DOGE 4h return r4h = Close_t/Close_{t-1} - 1.
                           sig_t = 1  if r4h > +0.50% (50 bps), else 0.
  Hypothesis: DOGE 4h returns lead BTC 4h returns (cross-asset lead-lag);
  a >50bps 4h DOGE impulse marks a meme risk-on regime.
  Entry: when flat and sig_t=1 -> enter at OPEN of bar t+1.
         Long EW meme basket (DOGE 1/3, SHIB 1/3, PEPE 1/3),
         short BTC 0.5x (half the long notional).
  Exit:  close of the first bar (from entry bar e, bars e..e+5) with sig=0
         (signal flip), or close of bar e+5 (24h / 6-bar time stop),
         whichever comes first. End-of-data: close at last close.
  Cost:  40 bps RT per leg (hub CRYPTO floor): 20 bps on entry notional at
         entry, 20 bps on exit notional at exit. Per $1: legs 1/3+1/3+1/3
         (long) + 0.5 (short BTC) -> 1.5x notional -> 60 bps RT per trade.
  IS/OOS: hub convention split 2019-01-01. Trade window starts when all 4
  symbols have 4h data (PEPE: 2023-05-05) -> IS empty, all trades OOS.
  Lead-lag validation uses the pre-trade DOGE/BTC overlap (2019-07 -> 2023-05).
  B&H benchmark: equal-weight DOGE/SHIB/PEPE basket, window open -> close.

Deterministic. Reads data/cache/ooshunt/CRYPTO/4h/*.csv (Binance spot 4h).
Writes research/hermes_edge_lab/submissions/memecoin_crossasset_regime_2026-12-05.json
"""
import csv, json, math, os, time

REPO = r"C:\Users\zerou\fte_repo"
F4 = lambda s: os.path.join(REPO, "data", "cache", "ooshunt", "CRYPTO", "4h", f"{s}_4h.csv")
OUT = os.path.join(REPO, "research", "hermes_edge_lab", "submissions",
                   "memecoin_crossasset_regime_2026-12-05.json")

SYMS = ["DOGEUSDT", "SHIBUSDT", "PEPEUSDT", "BTCUSDT"]
MEME = ["DOGEUSDT", "SHIBUSDT", "PEPEUSDT"]
THRESH = 0.0050      # +50 bps DOGE 4h return
MAXHOLD = 6          # 6 x 4h bars = 24h
COST_RT = 0.0040     # 40 bps RT per leg
HEDGE = 0.50         # short BTC 0.5x of long notional

def load(sym):
    o = {}
    with open(F4(sym)) as f:
        for row in csv.DictReader(f):
            ot = int(row["open_time"])
            o[ot] = (float(row["Open"]), float(row["High"]), float(row["Low"]),
                     float(row["Close"]), int(row["open_time"]))
    ts = sorted(o)
    # drop still-open bar (closeTime not yet reached)
    now_ms = time.time() * 1000
    ts = [t for t in ts if t + 6 * 3600 * 1000 <= now_ms]
    return {t: o[t] for t in ts}, ts

def ms2s(ms):
    return time.strftime("%Y-%m-%d %H:%M", time.gmtime(ms / 1000)) + "Z"

def mean(x):
    return sum(x) / len(x)

def tstat(x):
    m = mean(x)
    if len(x) < 2:
        return m, 0.0
    sd = math.sqrt(sum((v - m) ** 2 for v in x) / (len(x) - 1))
    return m, (m / (sd / math.sqrt(len(x)))) if sd > 0 else 0.0

loaded = {s: load(s) for s in SYMS}
data = {s: loaded[s][0] for s in SYMS}
ts = {s: loaded[s][1] for s in SYMS}
for s in SYMS:
    print(s, len(ts[s]), ms2s(ts[s][0]), "->", ms2s(ts[s][-1]))

# ---------- data-quality: frozen (zero-return) 4h closes ----------
frozen = {}
for s in MEME:
    seq = ts[s]
    z = sum(1 for i in range(1, len(seq))
            if data[s][seq[i]][3] == data[s][seq[i-1]][3])
    frozen[s] = z / (len(seq) - 1)
print("frozen-close fractions:", {k: round(v, 4) for k, v in frozen.items()})

# ---------- common window ----------
common = sorted(set(ts["DOGEUSDT"]) & set(ts["SHIBUSDT"]) &
                set(ts["PEPEUSDT"]) & set(ts["BTCUSDT"]))
# first index needs a prior DOGE close for r4h
w = [t for t in common if t in set(ts["DOGEUSDT"])]
w0 = w[1]  # first bar with a preceding DOGE bar
w = [t for t in w if t >= w0]
print("trade window:", ms2s(w[0]), "->", ms2s(w[-1]), "bars:", len(w))

# ---------- IS lead-lag validation (DOGE/BTC pre-trade overlap) ----------
lb = sorted(set(ts["BTCUSDT"]) & set(ts["DOGEUSDT"]))
lb = [t for t in lb if t < w[0]]  # pre-trade overlap only
btc_seq, doge_seq = ts["BTCUSDT"], ts["DOGEUSDT"]
def ret4(s, t_idx_seq, t):
    i = t_idx_seq.index(t)  # O(n) but n small-ish; fine
    a = data[s][t_idx_seq[i-1]][3]
    return data[s][t][3] / a - 1
# use dict index for speed
di = {t: i for i, t in enumerate(doge_seq)}
bi = {t: i for i, t in enumerate(btc_seq)}
pairs = []
for t in lb:
    i, j = di[t], bi[t]
    r_d = data["DOGEUSDT"][t][3] / data["DOGEUSDT"][doge_seq[i-1]][3] - 1
    pairs.append((t, r_d))
def btc_fwd(t, k=1):
    j = bi[t]
    a = data["BTCUSDT"][btc_seq[j]][3]
    b = data["BTCUSDT"][btc_seq[j+k]][3]
    return b / a - 1
ld = [(t, r, btc_fwd(t, 1), btc_fwd(t, 2)) for t, r in pairs if bi[t] + 2 < len(btc_seq)]
# correlation r_d(t) vs r_btc(t+1)
def corr(x, y):
    mx, my = mean(x), mean(y)
    cov = sum((a-mx)*(b-my) for a, b in zip(x, y))
    sx = math.sqrt(sum((a-mx)**2 for a in x))
    sy = math.sqrt(sum((b-my)**2 for b in y))
    return cov / (sx * sy)
x1 = [p[1] for p in ld]; x2 = [p[2] for p in ld]; x3 = [p[3] for p in ld]
c1, c2 = corr(x1, x2), corr(x1, x3)
# forward 24h BTC return (6 bars) by signal state
fwd6 = []
for t, r, _, _ in ld:
    j = bi[t]
    if j + 6 < len(btc_seq):
        f = data["BTCUSDT"][btc_seq[j+6]][3] / data["BTCUSDT"][btc_seq[j]][3] - 1
        fwd6.append((1 if r > THRESH else 0, f))
sig1 = [f for s, f in fwd6 if s == 1]; sig0 = [f for s, f in fwd6 if s == 0]
m1, t1 = tstat(sig1); m0, t0 = tstat(sig0)
n_all = len(fwd6)
m_all = mean([f for _, f in fwd6])
sd_all = math.sqrt(sum((f-m_all)**2 for _, f in fwd6) / (n_all-1))
pval_diff = (m1 - m0) / (sd_all * math.sqrt(1/len(sig1) + 1/len(sig0)))
leadlag = {
    "window": f"{ms2s(lb[0])} to {ms2s(lb[-1])} (pre-trade DOGE/BTC 4h overlap)",
    "n_bars": len(ld),
    "corr_doge4h_vs_btc4h_next1": round(c1, 4),
    "corr_doge4h_vs_btc4h_next2": round(c2, 4),
    "sig_share_pct": round(100 * len(sig1) / n_all, 2),
    "btc_fwd24h_when_sig1": {"n": len(sig1), "mean_pct": round(100*m1, 4)},
    "btc_fwd24h_when_sig0": {"n": len(sig0), "mean_pct": round(100*m0, 4)},
    "diff_t": round(pval_diff, 3),
    "note": "Positive corr/diff supports DOGE leading BTC into a risk-on 4h window.",
}
print(json.dumps(leadlag, indent=1))

# ---------- trade simulation ----------
wset = set(w)
sig_state = {}
for i, t in enumerate(w):
    if i == 0:
        sig_state[t] = 0
        continue
    tp = w[i-1]
    r = data["DOGEUSDT"][t][3] / data["DOGEUSDT"][tp][3] - 1
    sig_state[t] = 1 if r > THRESH else 0

trades = []
flat = True
e_idx = None  # entry bar index in w
for i, t in enumerate(w):
    if flat:
        if sig_state[t] == 1 and i + 1 < len(w):
            e = i + 1
            e_idx = e
            flat = False
            trades.append({"entry_bar": w[e], "entry_i": e, "exit": None})
    else:
        tr = trades[-1]
        bars_held = i - tr["entry_i"] + 1
        flip = sig_state[t] == 0
        stop = bars_held >= MAXHOLD
        last = i == len(w) - 1
        if flip or stop or last:
            # exit at close of bar t
            e = tr["entry_i"]
            op = {s: data[s][tr["entry_bar"]][0] for s in SYMS}
            cl = {s: data[s][t][3] for s in SYMS}
            long_ret = sum(cl[s]/op[s] - 1 for s in MEME) / 3.0
            short_ret = HEDGE * (op["BTCUSDT"]/cl["BTCUSDT"] - 1)
            cost = COST_RT * (1.0 + HEDGE)   # 1.5x notional, 40bps RT
            net = long_ret + short_ret - cost
            reason = "END_OF_DATA" if last else ("TIME_STOP_24H" if (stop and not flip) else "SIGNAL_FLIP")
            tr["exit"] = {
                "exit_bar": t, "long_pct": 100*long_ret, "hedge_pct": 100*short_ret,
                "cost_pct": 100*cost, "net_pct": 100*net, "reason": reason,
                "hold_bars": bars_held,
                "op": op, "cl": cl,
            }
            flat = True

# build trade records
recs = []
for tr in trades:
    ex = tr["exit"]
    op, cl = ex["op"], ex["cl"]
    recs.append({
        "symbol": "MEME_BASKET(DOGE+SHIB+PEPE)",
        "side": "LONG+BTC_SHORT(0.5x)",
        "signal_ts": ms2s(w[tr["entry_i"]-1]),
        "entry_ts": ms2s(tr["entry_bar"]),
        "entry_px": {s: op[s] for s in SYMS},
        "exit_ts": ms2s(ex["exit_bar"]),
        "exit_px": {s: cl[s] for s in SYMS},
        "exit_reason": ex["reason"],
        "cost_bps_rt": 40.0,
        "gross_long_pct": round(ex["long_pct"], 4),
        "hedge_pct": round(ex["hedge_pct"], 4),
        "cost_pct": round(ex["cost_pct"], 4),
        "net_pct": round(ex["net_pct"], 4),
        "hold_bars": ex["hold_bars"],
        "hold_hours": ex["hold_bars"] * 4,
        "rule": "MEMECOIN-CROSSASSET-01",
        "tier": "BACKTEST",
    })

nets = [r["net_pct"] for r in recs]
n = len(nets)
m, t_ = tstat(nets)
wins = sum(1 for x in nets if x > 0)
pos = sum(x for x in nets if x > 0); neg = -sum(x for x in nets if x < 0)
pf = pos / neg if neg > 0 else float("inf")
eq = 1.0; peak = 1.0; mdd = 0.0
curve = []
for x in nets:
    eq *= (1 + x/100)
    peak = max(peak, eq)
    mdd = min(mdd, eq/peak - 1)
    curve.append(eq)
cum_net = (eq - 1) * 100
avg_hold = mean([r["hold_bars"] for r in recs])
reasons = {}
for r in recs:
    reasons[r["exit_reason"]] = reasons.get(r["exit_reason"], 0) + 1
# leg attribution (gross)
long_tot = sum(r["gross_long_pct"] for r in recs)
hedge_tot = sum(r["hedge_pct"] for r in recs)
cost_tot = sum(r["cost_pct"] for r in recs)

# exposure / in-market share
bars_in = sum(r["hold_bars"] for r in recs)
print("trades:", n, "in-market bars:", bars_in, "of", len(w),
      f"({100*bars_in/len(w):.1f}%)")

# ---------- B&H benchmark: EW meme basket over trade window ----------
w0, w1 = w[0], w[-1]
bh_ret = 0.0
for s in MEME:
    bh_ret += (data[s][w1][3] / data[s][w0][0] - 1) / 3.0
bh_cum = bh_ret * 100
years = (w1 - w0) / (365.25 * 24 * 3600 * 1000)
bh_ann = ((1 + bh_ret) ** (1/years) - 1) * 100 if bh_ret > -1 else None
excess = cum_net - bh_cum

# bar-level Sharpe of strategy (4h, flat bars = 0)
bar_ret = {}
for tr in trades:
    e_i = tr["entry_i"]; x_i = w.index(tr["exit"]["exit_bar"])
    # prorate net across bars held (approx: equal per bar)
    per = (tr["exit"]["net_pct"]) / tr["exit"]["hold_bars"]
    for k in range(e_i, x_i + 1):
        bar_ret[w[k]] = per
sret = [bar_ret.get(t, 0.0) for t in w]
ms_ = mean(sret)
ssd = math.sqrt(sum((v-ms_)**2 for v in sret) / (len(sret)-1))
sharpe4h = ms_ / ssd * math.sqrt(6*365) if ssd > 0 else 0.0
# B&H bar-level Sharpe
bh_bar = [(data["DOGEUSDT"][t][3]/data["DOGEUSDT"][w[i-1]][3] if i > 0 else 0) for i, t in enumerate(w)]
# simpler: EW basket per-bar return
pb = []
for i, t in enumerate(w):
    if i == 0:
        pb.append(0.0); continue
    tp = w[i-1]
    pb.append(sum(data[s][t][3]/data[s][tp][3] - 1 for s in MEME) / 3.0)
mb = mean(pb); sbd = math.sqrt(sum((v-mb)**2 for v in pb)/(len(pb)-1))
sharpe_bh = mb / sbd * math.sqrt(6*365) if sbd > 0 else 0.0
eqb = 1.0; pkb = 1.0; mdb = 0.0
for v in pb:
    eqb *= (1+v); pkb = max(pkb, eqb); mdb = min(mdb, eqb/pkb - 1)

stats = {
    "n": n,
    "win_rate_pct": round(100*wins/n, 2),
    "mean_net_pct": round(m, 4),
    "t": round(t_, 4),
    "pf": round(pf, 4),
    "total_net_pct": round(cum_net, 2),
    "max_dd_pct": round(100*mdd, 2),
    "sharpe_4h_ann": round(sharpe4h, 3),
    "mean_hold_hours": round(4*avg_hold, 1),
    "in_market_pct": round(100*bars_in/len(w), 2),
    "exit_reasons": reasons,
    "leg_attribution_gross_pct": {
        "long_meme_basket": round(long_tot, 2),
        "short_btc_hedge": round(hedge_tot, 2),
        "costs": round(-cost_tot, 2),
    },
}
bh = {
    "window": f"{ms2s(w0)} to {ms2s(w1)}",
    "total_pct": round(bh_cum, 2),
    "annualized_pct": round(bh_ann, 2) if bh_ann is not None else None,
    "sharpe_4h_ann": round(sharpe_bh, 3),
    "max_dd_pct": round(100*mdb, 2),
}
print(json.dumps({"oos": stats, "bh": bh, "excess_pp": round(excess, 2)}, indent=1))

# ---------- submission JSON ----------
sub = {
    "protocol": "strategy-submission/v1",
    "generated_at": "2026-12-05",
    "agent": "hermes",
    "id": "MEMECOIN-CROSSASSET-01",
    "candidate": 4,
    "name": "MEMECOIN cross-asset regime filter (DOGE 4h lead-lag vs BTC)",
    "asset_class": "MEMECOIN",
    "side": "BOTH",
    "status": "SUBMITTED",
    "prereg_id": "MEMECOIN-CROSSASSET-01",
    "prereg_file": "research/hermes_edge_lab/prereg_nextgen_2026-12-05.json",
    "spec_source": "strategy directions 2026-12-05 (candidate #4): R13 universe, DOGE lead-lag vs BTC",
    "rule": ("4h bar close: sig = 1 if DOGE 4h return > +50bps else 0 (DOGE 4h returns "
             "lead BTC 4h returns). Flat->sig: enter at next 4h open, long EW meme basket "
             "(DOGE/SHIB/PEPE, 1/3 each) + short BTC 0.5x. Exit at close of first bar "
             "with sig=0 (signal flip) or after 24h (6 bars), whichever first. 40 bps RT "
             "per leg (hub CRYPTO floor)."),
    "data_source": "binance spot 4h klines (fetched 2026-12-05, cached data/cache/ooshunt/CRYPTO/4h/)",
    "data_window": {
        "start": {
            "BTCUSDT": ms2s(ts["BTCUSDT"][0]),
            "DOGEUSDT": ms2s(ts["DOGEUSDT"][0]),
            "SHIBUSDT": ms2s(ts["SHIBUSDT"][0]),
            "PEPEUSDT": ms2s(ts["PEPEUSDT"][0]),
        },
        "end": ms2s(w[-1]),
        "common_window_start": ms2s(w[0]),
        "common_window_end": ms2s(w[-1]),
        "note": "Trade window requires all 4 symbols (PEPE listed 2023-05-05). "
                "Pre-trade DOGE/BTC 4h overlap used for lead-lag validation.",
    },
    "universe": ["DOGEUSDT", "SHIBUSDT", "PEPEUSDT", "BTCUSDT"],
    "cost_bps_rt": 40.0,
    "cost_note": "Per leg, 20 bps at entry + 20 bps at exit on each leg's notional. "
                 "Per trade notional = 1.0 long + 0.5 short = 1.5x -> 60 bps RT total.",
    "hold": "<= 24h (6 x 4h bars) or signal flip",
    "required_n": 30,
    "falsifier": ("Mean net <= 0 at n>=30, OR DOGE 4h return does not predict BTC 4h "
                  "forward return in the pre-trade overlap (corr ~ 0 and "
                  "btc_fwd24h(sig1) - btc_fwd24h(sig0) not positive)."),
    "engine": {
        "signal": "sig_t = 1 if DOGE Close_t/Close_{t-1} - 1 > +0.50% (4h bars), else 0",
        "entry": "open of bar t+1 when flat and sig_t=1 (no re-entry while in position)",
        "exit": "close of first bar in e..e+5 with sig=0 (SIGNAL_FLIP) or close of bar e+5 (TIME_STOP_24H); END_OF_DATA at last close",
        "portfolio": "1/3 DOGE + 1/3 SHIB + 1/3 PEPE long (1x notional) + 0.5x short BTC",
        "cost": "40 bps RT per leg on notional (1.5x total notional per trade -> 60 bps RT charged against trade P&L)",
        "is_oos_split": "2019-01-01 (hub convention); trade window starts 2023-05-05 (PEPE) -> IS empty, all trades OOS",
        "lead_lag_validation": "pre-trade DOGE/BTC 4h overlap (2019-07 to 2023-05): corr of DOGE 4h ret vs BTC 4h ret at t+1 and t+2; BTC 24h forward return by sig state",
        "deterministic": True,
    },
    "evidence": {
        "tier": "BACKTEST",
        "window": f"{ms2s(w[0])} to {ms2s(w[-1])}",
        "universe": ["DOGEUSDT", "SHIBUSDT", "PEPEUSDT", "BTCUSDT"],
        "data_quality": {
            "frozen_4h_close_fraction": {k: round(v, 4) for k, v in frozen.items()},
            "note": "Fraction of consecutive 4h closes identical (R13 artifact check).",
        },
        "lead_lag_is": leadlag,
        "is": {"n": 0, "note": "No IS trades: 4-symbol common window starts 2023-05 (PEPE listing); hub IS/OOS split 2019-01-01 leaves all trades OOS. Lead-lag IS evidence in lead_lag_is."},
        "oos": stats,
        "b_and_h_benchmark": bh,
        "b_and_h_excess": {
            "strategy_total_net_pct": round(cum_net, 2),
            "bh_ew_meme_basket_total_pct": round(bh_cum, 2),
            "excess_pp": round(excess, 2),
            "passes_bh_bar_gt_0": bool(excess > 0),
        },
        "falsifier_check": {
            "mean_net": round(m, 4),
            "n": n,
            "n_ge_30": n >= 30,
            "mean_net_gt_0": m > 0,
            "lead_lag_corr_next1": round(c1, 4),
            "btc_fwd24h_diff_pct": round(100*(m1 - m0), 4),
        },
        "trades": recs,
    },
}
os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w") as f:
    json.dump(sub, f, indent=1)
print("wrote", OUT, os.path.getsize(OUT), "bytes")
