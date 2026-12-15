#!/usr/bin/env python3
"""H-MF-01 mutual-fund ranking test. Pre-registered in prereg_mf_ranking_2026-12-14.md.

Reads scratch/mf_bars_<ticker>.json (Yahoo adjusted NAV, daily), builds month-end series,
runs 12-1 momentum top-3 / top-1 monthly rotation with 5 bps per side turnover cost,
prints IS/OOS stats vs EW benchmark and SPY, bootstraps the OOS excess mean.
"""
import json, math, os, random, statistics, time, urllib.request

SC = os.environ.get("MF_BARS_DIR", os.path.join(os.path.dirname(__file__), "..", ".mf_bars"))
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131"
FUNDS = "VFIAX VTSAX VIGAX VIMAX VSMAX VWELX VWINX VGTSX FXAIX FCNTX FBGRX FLPSX FMAGX FSCSX AGTHX AIVSX ANCFX AMCPX AWSHX ABALX PRGFX TRBCX PRNHX DODGX DODFX FAIRX OAKMX YAFFX".split()
COST = 0.0005  # per side


def _ensure_bars(t):
    path = os.path.join(SC, f"mf_bars_{t}.json")
    if os.path.exists(path):
        return path
    os.makedirs(SC, exist_ok=True)
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{t}?range=11y&interval=1d"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    res = json.loads(urllib.request.urlopen(req, timeout=40).read())["chart"]["result"][0]
    ts = res["timestamp"]
    ind = res["indicators"]
    cl = ind["adjclose"][0]["adjclose"] if "adjclose" in ind else ind["quote"][0]["close"]
    pairs = [(int(x), float(y)) for x, y in zip(ts, cl) if y is not None]
    json.dump({"ts": [p[0] for p in pairs], "adj": [p[1] for p in pairs]}, open(path, "w"))
    time.sleep(0.4)
    return path


def month_end_prices(t):
    d = json.load(open(_ensure_bars(t)))
    bym = {}
    for ts, px in zip(d["ts"], d["adj"]):
        ym = time.strftime("%Y-%m", time.gmtime(ts))
        bym[ym] = px  # dates ascending -> last wins = month-end
    return bym


px = {t: month_end_prices(t) for t in FUNDS + ["SPY"]}
months = sorted(set(px[FUNDS[0]]) & set(px["SPY"]))
months = [m for m in months if m <= "2026-11"]  # final partial month excluded
# common months only (defensive)
for t in px:
    months = [m for m in months if m in px[t]]
print("months", len(months), months[0], "->", months[-1])


def ret(t, i):
    return px[t][months[i]] / px[t][months[i - 1]] - 1.0


rows = []
prev_w = {}
for i in range(13, len(months)):
    m = months[i]
    mom = {t: px[t][months[i - 1]] / px[t][months[i - 13]] - 1.0 for t in FUNDS}
    rank = sorted(FUNDS, key=lambda t: -mom[t])
    fwd = {t: ret(t, i) for t in FUNDS}
    ew = sum(fwd.values()) / len(FUNDS)
    spy = ret("SPY", i)
    row = {"month": m, "ew": ew, "spy": spy, "rank": rank, "mom": {t: mom[t] for t in rank[:5]}}
    for k in (3, 1):
        pick = rank[:k]
        w = {t: 1.0 / k for t in pick}
        turn = 0.5 * sum(abs(w.get(t, 0) - prev_w.get(k, {}).get(t, 0)) for t in set(w) | set(prev_w.get(k, {})))
        gross = sum(w[t] * fwd[t] for t in pick)
        row[f"top{k}_gross"] = gross
        row[f"top{k}_net"] = gross - turn * COST
        row[f"top{k}_turn"] = turn
        row.setdefault("_new_w", {})[k] = w
    for k in (3, 1):
        prev_w[k] = row["_new_w"][k]
    rows.append(row)


def stats(xs):
    n = len(xs)
    mu = sum(xs) / n
    sd = statistics.stdev(xs) if n > 1 else 0.0
    curve = 1.0
    peak = 1.0
    mdd = 0.0
    for x in xs:
        curve *= 1 + x
        peak = max(peak, curve)
        mdd = min(mdd, curve / peak - 1)
    return {"n": n, "mean_m": mu, "sd_m": sd, "sharpe": (mu / sd * math.sqrt(12)) if sd else None,
            "cum": curve - 1, "mdd": mdd, "t": (mu / (sd / math.sqrt(n))) if sd else None}


def boot_ci(xs, B=10000, seed=7):
    rnd = random.Random(seed)
    n = len(xs)
    means = sorted(sum(rnd.choice(xs) for _ in range(n)) / n for _ in range(B))
    return means[int(0.025 * B)], means[int(0.975 * B)]


IS_END = "2024-12"
res = {}
for label, fn in [("top3", lambda r: r["top3_net"]), ("top1", lambda r: r["top1_net"]), ("ew", lambda r: r["ew"]), ("spy", lambda r: r["spy"])]:
    for part, sel in (("IS", lambda r: r["month"] <= IS_END), ("OOS", lambda r: r["month"] > IS_END)):
        rs = [r for r in rows if sel(r)]
        res[f"{label}_{part}"] = stats([fn(r) for r in rs])

for k in ("top3", "top1"):
    for part, sel in (("IS", lambda r: r["month"] <= IS_END), ("OOS", lambda r: r["month"] > IS_END)):
        ex = [r[f"{k}_net"] - r["ew"] for r in rows if sel(r)]
        s = stats(ex)
        lo, hi = boot_ci([r[f"{k}_net"] - r["ew"] for r in rows if sel(r)])
        s["ci"] = [lo, hi]
        s["hit"] = sum(1 for x in ex if x > 0) / len(ex)
        res[f"{k}_excess_{part}"] = s

print("\n== summary (monthly, net 5bps/side) ==")
for key in ("top3_IS", "top3_OOS", "top1_IS", "top1_OOS", "ew_IS", "ew_OOS", "spy_IS", "spy_OOS",
            "top3_excess_IS", "top3_excess_OOS", "top1_excess_IS", "top1_excess_OOS"):
    s = res[key]
    print(f"{key:16} n={s['n']:3} mean={s['mean_m']*100:+.2f}%/m sharpe={(s['sharpe'] or 0):+.2f} cum={s['cum']*100:+.1f}% "
          f"mdd={s['mdd']*100:.1f}% t={(s['t'] or 0):+.2f}" + (f" CI=[{s['ci'][0]*100:+.2f},{s['ci'][1]*100:+.2f}]% hit={s['hit']*100:.0f}%" if "ci" in s else ""))

oos = res["top3_excess_OOS"]
proven = (oos["ci"][0] > 0) and (res["top3_IS"]["mean_m"] > 0) and (oos["hit"] >= 0.6)
print("\nverdict:", "PROVEN" if proven else "NOT_PROVEN", "(gates: OOS CI excludes 0, IS sign matches, hit>=60%)")
print("OOS months:", [r["month"] for r in rows if r["month"] > IS_END][:3], "...", [r["month"] for r in rows if r["month"] > IS_END][-1])
print("last OOS picks:", rows[-1]["month"], rows[-1]["rank"][:3])
OUT = os.environ.get("MF_RESULT", "mf_ranking_result.json")
out = {"generated": time.strftime("%Y-%m-%d %H:%M ET"), "universe": FUNDS, "cost_per_side_bps": 5,
       "split": {"IS": f"2017-01..{IS_END}", "OOS": f"2025-01..{months[-1]}"},
       "results": {k: {kk: (round(vv, 6) if isinstance(vv, float) else vv) for kk, vv in v.items()} for k, v in res.items()},
       "verdict": "PROVEN" if proven else "NOT_PROVEN"}
json.dump(out, open(OUT, "w"), indent=1)
print("wrote mf_ranking_result.json")
