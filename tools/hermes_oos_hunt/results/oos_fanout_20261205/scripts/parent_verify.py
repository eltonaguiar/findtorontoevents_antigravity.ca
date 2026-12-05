#!/usr/bin/env python3
"""PARENT VERIFICATION — independently recompute gate battery from raw evidence
JSONLs for the 5 claimed FIXED strategies; compare vs child-reported stats.
Also: check for open positions at last bar (live-pick candidates)."""
import json, math, os

S = "C:/Users/zerou/AppData/Local/hermes/cache/scratch/oos_fanout_20261205"

CLAIMS = {
    "R3-MIMO_v3_univ_ext":            dict(cls="CRYPTO", n=329, mean=11.2302, t=4.879,  pf=3.523, oos_n=274, oos_t=4.079),
    "CRYPTO_BB_BREAKOUT_v3_univ_ext": dict(cls="CRYPTO", n=375, mean=11.7394, t=4.120,  pf=3.791, oos_n=308, oos_t=3.654),
    "HERMES-ETF-MOM63-T3_fixed":      dict(cls="ETF",    n=294, mean=1.5369,  t=3.943,  pf=2.080, oos_n=141, oos_t=2.473),
    "PC-11_fixed":                    dict(cls="PENNY",  n=293, mean=4.4701,  t=3.321,  pf=2.204, oos_n=234, oos_t=3.144),
    "PC-09_january_fixed":            dict(cls="PENNY",  n=154, mean=11.2656, t=4.266,  pf=3.602, oos_n=105, oos_t=2.457),
}

def stats(rows):
    nets = [r["net_pct"] for r in rows]
    n = len(nets)
    mean = sum(nets)/n
    var = sum((x-mean)**2 for x in nets)/(n-1) if n > 1 else 0.0
    t = mean/math.sqrt(var/n) if var > 0 else 0.0
    gains = sum(x for x in nets if x > 0)
    losses = -sum(x for x in nets if x < 0)
    pf = gains/losses if losses > 0 else float("inf")
    return n, mean, t, pf

def battery(rows, cost):
    nets = [r["net_pct"] for r in rows]
    n = len(nets); mean = sum(nets)/n
    isr = [r for r in rows if r["entry_utc"] < "2019-01-01"]
    oos = [r for r in rows if r["entry_utc"] >= "2019-01-01"]
    k = max(1, round(n*0.05))
    trimmed = sorted(nets)[:n-k]
    t_mean = sum(trimmed)/len(trimmed)
    m2 = sum((x-mean)**2 for x in nets)/n
    m3 = sum((x-mean)**3 for x in nets)/n
    skew = m3/(m2**1.5) if m2 > 0 else 0
    wr = sum(1 for r in rows if r["gross_pct"] > 0)/n*100
    return dict(n=n, mean=mean, is_n=len(isr), oos_n=len(oos),
                tail_mean=t_mean, tail_pos=t_mean > 0,
                skew=round(skew, 2), wr=round(wr, 1),
                wr_or_skew_guard=(wr >= 35 or abs(skew) < 2),
                is_cov=(len(isr) >= 30 or len(isr) >= max(1, n//3)),
                net_edge=(mean >= 1.5*cost/100.0),
                cost_floor=1.5*cost/100.0)

report = {}
for name, claim in CLAIMS.items():
    path = os.path.join(S, f"evidence_{name}.jsonl")
    rows = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
    rows.sort(key=lambda r: r["entry_utc"])
    costs = {r["cost_bps_rt"] for r in rows}
    cost = max(costs)  # conservative: highest cost seen
    n, mean, t, pf = stats(rows)
    oos_rows = [r for r in rows if r["entry_utc"] >= "2019-01-01"]
    on, omean, ot, opf = stats(oos_rows) if oos_rows else (0, 0, 0, 0)
    bat = battery(rows, cost)
    bat_pass = (bat["tail_pos"] and bat["wr_or_skew_guard"] and bat["is_cov"] and bat["net_edge"])
    # open positions at last bar
    last_exit = max(r["exit_utc"] for r in rows)
    open_now = [r for r in rows if r["exit_utc"] >= last_exit[:10]]
    match = dict(
        n=(n == claim["n"]), mean=abs(mean - claim["mean"]) < 0.02,
        t=abs(t - claim["t"]) < 0.15, pf=abs(pf - claim["pf"]) < 0.05,
        oos_n=(on == claim["oos_n"]), oos_t=abs(ot - claim["oos_t"]) < 0.15)
    report[name] = dict(cls=claim["cls"], costs_bps=sorted(costs),
        recomputed=dict(n=n, mean=round(mean, 4), t=round(t, 3), pf=round(pf, 3),
                        oos_n=on, oos_mean=round(omean, 4), oos_t=round(ot, 3), oos_pf=round(opf, 3)),
        claimed=claim, matches_claim=all(match.values()), match_detail={k: bool(v) for k, v in match.items()},
        battery=bat, battery_pass=bool(bat_pass),
        last_exit=last_exit, open_at_last_bar=[dict(sym=r["symbol"], side=r["side"], entry=r["entry_utc"][:10], net=r["net_pct"]) for r in open_now])
    r = report[name]
    print(f"\n=== {name} ({claim['cls']}) costs={sorted(costs)}bps ===")
    print(f"  recomputed: n={n} mean={mean:+.4f}% t={t:.3f} PF={pf:.3f} | OOS n={on} mean={omean:+.4f}% t={ot:.3f}")
    print(f"  claimed   : n={claim['n']} mean={claim['mean']:+.4f}% t={claim['t']} PF={claim['pf']} | OOS n={claim['oos_n']} t={claim['oos_t']}")
    print(f"  matches_claim={r['matches_claim']} detail={r['match_detail']}")
    print(f"  battery: tail {bat['tail_mean']:+.3f}% pos={bat['tail_pos']} | WR {bat['wr']}% skew {bat['skew']} guard={bat['wr_or_skew_guard']} | IS n={bat['is_n']} cov={bat['is_cov']} | edge {bat['mean']:.3f}%>= {bat['cost_floor']:.3f}% {bat['net_edge']} => ALL_PASS={bat_pass}")
    print(f"  last_exit={last_exit} open_at_last_bar={len(open_now)} {r['open_at_last_bar'][:6]}")

json.dump(report, open(os.path.join(S, "parent_verify_5fixes.json"), "w"), indent=2)
print("\nwrote parent_verify_5fixes.json")
