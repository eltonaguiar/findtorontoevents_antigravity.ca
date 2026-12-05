import json, os
import numpy as np
import pandas as pd
from scipy import stats as sstats

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BASE)
DATA = os.path.join(ROOT, "data")
SPLIT_STD = pd.Timestamp("2019-12-31")
COST_RT = 10 / 1e4  # round-trip fraction
NPERM = 2000
RNG = np.random.default_rng(42)
UNIV = ["TLT", "IEF", "SHY", "LQD", "ZB=F", "ZN=F"]

def fname(t):
    return os.path.join(DATA, t.replace("=", "_").replace("^", "_") + ".csv")

def load(t):
    df = pd.read_csv(fname(t), index_col=0, parse_dates=True)
    return df[~df.index.duplicated(keep="first")].sort_index()

def build_decisions(dfs, L):
    cal = pd.DatetimeIndex(sorted(set().union(*[set(df.index) for df in dfs.values()])))
    wk = cal.to_period("W")
    first_of_week = wk != wk.shift(1)
    mon_dates = cal[first_of_week]
    decisions = {}
    for dt in mon_dates:
        mom = {}
        for s, df in dfs.items():
            ok = df.index <= dt
            hist = df["Close"].loc[ok]
            if len(hist) > L:
                mom[s] = hist.iloc[-1] / hist.iloc[-1 - L] - 1
            else:
                mom[s] = np.nan
        valid = {s: m for s, m in mom.items() if m == m}
        if valid:
            best = max(valid, key=valid.get)
            if valid[best] > 0:
                decisions[wk[cal.get_loc(dt)]] = {best: 1.0}
                continue
        decisions[wk[cal.get_loc(dt)]] = {"SHY": 1.0}
    return decisions

def apply_decisions(sym_df, decisions, sym):
    idx = sym_df.index
    wk = idx.to_period("W")
    out = np.zeros(len(idx))
    for i, w in enumerate(wk):
        dw = decisions.get(w)
        out[i] = dw.get(sym, 0.0) if dw else 0.0
    return pd.Series(out, index=idx)

def run_frac(df, pos, cost_rt):
    p = pos.shift(2).fillna(0.0)
    ret = df["Close"].pct_change().fillna(0.0)
    pnl = p * ret
    dpos = p.diff().fillna(p)
    cost_day = dpos.abs() * (cost_rt / 2)
    if abs(p.iloc[-1]) > 1e-12:
        cost_day.iloc[-1] += abs(p.iloc[-1]) * (cost_rt / 2)
        p = p.copy(); p.iloc[-1] = 0.0
    net = pnl - cost_day
    out = pd.DataFrame({"pos": p, "ret": ret, "net": net, "cost": cost_day})
    trades = []
    pv = p.values; rv = ret.values; idx = p.index; n = len(pv)
    i = 0
    while i < n:
        if abs(pv[i]) > 1e-12:
            j = i
            while j + 1 < n and abs(pv[j + 1]) > 1e-12:
                j += 1
            e_i = i - 1 if i > 0 else i
            x_i = j
            direction = np.sign(pv[i])
            seg = pv[i:j + 1]
            avg_size = abs(seg).mean()
            rel = df["Close"].values[x_i] / df["Close"].values[max(e_i, 0)] - 1
            gross = direction * rel * avg_size
            trades.append((idx[e_i], idx[x_i], direction, gross, gross - cost_rt * avg_size, x_i - e_i))
            i = j + 1
        else:
            i += 1
    return out, trades

def trade_stats(tr):
    if not tr:
        return dict(n=0, mean_net=None, t=None, win=None, pf=None)
    nets = np.array([t[4] for t in tr]) * 100
    n = len(nets); m = nets.mean()
    sd = nets.std(ddof=1) if n > 1 else np.nan
    t = m / (sd / np.sqrt(n)) if sd and sd > 0 else np.nan
    wins = nets[nets > 0].sum(); losses = -nets[nets < 0].sum()
    pf = wins / losses if losses > 0 else np.inf
    return dict(n=int(n), mean_net=round(float(m), 4), t=round(float(t), 2) if t == t else None,
                win=round(float((nets > 0).mean() * 100), 1),
                pf=round(float(pf), 2) if np.isfinite(pf) else None)

def ann_cagr(daily):
    if len(daily) < 20:
        return None
    eq = np.prod(1 + daily.values)
    years = len(daily) / 252
    if eq <= 0:
        return -100.0
    return round(float((eq ** (1 / years) - 1) * 100), 2)

def main():
    cache = {t: load(t) for t in UNIV}
    splits = {t: SPLIT_STD for t in UNIV}  # all start before 2015

    # IS variant selection
    variant_is = []
    for L in (63, 126):
        decisions = build_decisions(cache, L)
        sigs = {t: apply_decisions(cache[t], decisions, t) for t in UNIV}
        is_trades = []
        for t in UNIV:
            _, trades = run_frac(cache[t], sigs[t], COST_RT)
            is_trades += [x for x in trades if x[0] <= splits[t]]
        variant_is.append((L, trade_stats(is_trades)))

    ok = [v for v in variant_is if v[1]["n"] and v[1]["n"] >= 30 and v[1]["t"] is not None]
    if not ok:
        print("NO_IS_EVIDENCE")
        return
    best_L, is_st = max(ok, key=lambda v: v[1]["t"])

    # OOS once for selected variant
    decisions = build_decisions(cache, best_L)
    sigs = {t: apply_decisions(cache[t], decisions, t) for t in UNIV}
    oos_trades = []; daily_frames = []; perm_pos = {}
    for t in UNIV:
        out, trades = run_frac(cache[t], sigs[t], COST_RT)
        oos_trades += [x for x in trades if x[0] > splits[t]]
        o = out[out.index > splits[t]]
        daily_frames.append(o["net"].rename(t)); perm_pos[t] = o
    st = trade_stats(oos_trades)

    panel = pd.concat(daily_frames, axis=1, sort=True)
    nsym = panel.shape[1]
    port = panel.sum(axis=1, min_count=1).fillna(0.0) / nsym
    strat_cagr = ann_cagr(port)
    daily_t = round(float(port.mean() / port.std() * np.sqrt(252)), 2) if len(port) > 50 and port.std() > 0 else None

    # benchmark: EW B&H of BOND universe over OOS
    bench_frames = []
    for t in UNIV:
        o = cache[t][cache[t].index > splits[t]]["Close"].pct_change().fillna(0.0)
        if len(o) > 20:
            bench_frames.append(o.rename(t))
    bpanel = pd.concat(bench_frames, axis=1, sort=True)
    bench_cagr = ann_cagr(bpanel.mean(axis=1))

    # permutation control
    obs = float(port.mean()) if len(port) else 0.0
    null_means = np.zeros(NPERM)
    keys = list(perm_pos.keys())
    mats = {t: (perm_pos[t]["pos"].values, perm_pos[t]["ret"].values, perm_pos[t]["cost"].values) for t in keys}
    lens = {t: len(mats[t][0]) for t in keys}
    for b in range(NPERM):
        ssum = np.zeros(max(lens.values())) if lens else np.zeros(1)
        cnt = np.zeros(len(ssum))
        for t in keys:
            p, r, c = mats[t]
            k = RNG.integers(1, len(p)) if len(p) > 2 else 1
            pr = np.roll(p, k)
            day = pr * r - c
            ssum[:len(day)] += day; cnt[:len(day)] += 1
        m = np.where(cnt > 0, ssum / np.maximum(cnt, 1), 0.0)
        null_means[b] = m.mean()
    perm_p = round(float((null_means >= obs).mean()), 4) if lens else None

    t_p = float(sstats.t.sf(st["t"], st["n"] - 1)) if st["n"] and st["n"] >= 5 and st["t"] is not None else None
    bh_q = round(t_p, 4) if t_p is not None else None  # single cell in this batch

    # verdict
    fails = []
    if st["n"] < 30: fails.append("N<30")
    if st["t"] is None or st["t"] < 2: fails.append("T<2")
    if bh_q is not None and bh_q > 0.10: fails.append("BH_Q>0.10")
    if perm_p is not None and perm_p > 0.05: fails.append("PERM>0.05")
    if strat_cagr is not None and bench_cagr is not None and strat_cagr < bench_cagr: fails.append("BENCH_LAG")
    verdict = "PASS_ALL_GATES" if not fails else "FAIL_" + "+".join(fails)

    out = {
        "family": "DUR", "asset_class": "BOND",
        "variant": {"lookback": best_L},
        "oos_n": st["n"], "oos_mean_net_pct": st["mean_net"],
        "oos_t": st["t"], "pf": st["pf"], "win_pct": st["win"],
        "strat_cagr_pct": strat_cagr, "bench_cagr_pct": bench_cagr,
        "perm_p": perm_p, "bh_q": bh_q, "verdict": verdict,
        "oos_daily_t": daily_t, "oos_window": str(port.index[0].date()) + ".." + str(port.index[-1].date()) if len(port) else None,
        "is_stats": dict(is_st)
    }
    with open(os.path.join(ROOT, "results_subagent_DUR.json"), "w", encoding="utf-8") as f:
        json.dump([out], f, indent=1, default=str)
    print(json.dumps(out, indent=1, default=str))

if __name__ == "__main__":
    main()
