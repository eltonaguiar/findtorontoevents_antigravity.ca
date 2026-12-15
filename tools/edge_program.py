#!/usr/bin/env python3
"""edge_program.py - frozen per-asset-class edge tests for the audit4 program.

Reads pre-registered specs (research/edge_program/specs.json), resolves daily
OHLCV from a data root, runs the frozen protocol and writes a machine-readable
artifact consumed by tools/audit4_build.py (audit4 section 15).

Protocol (frozen; a parameter edit voids the run because the spec hash moves):
  - signal at close t, entry at open t+1, time exit at close after hold sessions
  - costs charged once per round trip at 2x measured cost per class
  - every trade judged on EXCESS over its stated benchmark
  - G1 n>=100, G2 day-cluster bootstrap 95% CI-LB>0 (B=10000),
    G3 DSR(excess)>=0.95 at fleet N=218, G4 top symbol <=35% of |PnL|,
    G5 both halves positive
  - PROVEN only when all gates pass; KILLED when the bootstrap upper bound < 0

Daily bars cannot order TP/SL first touch honestly, so this run has no stops;
the artifact records that limitation.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import random
import statistics as st
import sys
from datetime import datetime, timezone

CLASSES = ["CRYPTO", "EQUITY", "FUTURES", "COMMODITY", "FOREX", "ETF", "BOND",
           "MEMECOIN", "PENNY_STOCK", "MUTUAL_FUND"]
NO_DATA = {
    "MEMECOIN": "picks exist but resolved outcomes are thin; labels not trustworthy yet",
    "PENNY_STOCK": "at_signal_outcomes not wired (0 outcome rows for 567 picks)",
    "MUTUAL_FUND": "no real NAV history; mf2 series is synthetic",
    "OPTIONS": "0 historical contract bars",
}
EULER = 0.5772156649015329


# ------------------------------------------------------------------ data
def load_series(data_root, sym):
    """Return dict of parallel lists (dates, open, close) or None."""
    cands = [f"{sym}_1d.csv", f"{sym.replace('=', '_')}_1d.csv"]
    path = next((os.path.join(data_root, c) for c in cands
                 if os.path.exists(os.path.join(data_root, c))), None)
    if path is None:
        return None
    dates, opens, closes = [], [], []
    with open(path, newline="", encoding="utf-8") as f:
        rd = csv.DictReader(f)
        cols = {c.strip().lower(): c for c in (rd.fieldnames or [])}
        if "date" not in cols or "close" not in cols:
            return None
        dcol, ccol = cols["date"], cols["close"]
        ocol = cols.get("open", ccol)
        for row in rd:
            try:
                dt = row[dcol].strip()[:10]
                cl = float(row[ccol])
                op = float(row[ocol])
            except (TypeError, ValueError):
                continue
            if not dt or math.isnan(cl) or math.isnan(op):
                continue
            dates.append(dt)
            opens.append(op)
            closes.append(cl)
    if len(dates) < 60:
        return None
    order = sorted(range(len(dates)), key=lambda i: dates[i])
    return {"dates": [dates[i] for i in order],
            "open": [opens[i] for i in order],
            "close": [closes[i] for i in order]}


def align(data_root, syms):
    """Common-date alignment across symbols. Returns dict sym -> {date: (o,c)}."""
    per = {}
    for s in syms:
        ser = load_series(data_root, s)
        if ser is None:
            per[s] = None
            continue
        per[s] = {d: (o, c) for d, o, c in zip(ser["dates"], ser["open"], ser["close"])}
    ok = [s for s in syms if per[s]]
    if not ok:
        return [], {}
    common = set(per[ok[0]])
    for s in ok[1:]:
        common &= set(per[s])
    dates = sorted(common)
    return dates, {s: per[s] for s in ok}


# ------------------------------------------------------------------ engines
def trade(dates, series, sym, i_entry, i_exit, direction, cost):
    o = series[sym][dates[i_entry]][0]
    c = series[sym][dates[i_exit]][1]
    if not o or not c:
        return None
    gross = direction * (c / o - 1.0)
    return {"symbol": sym, "entry_date": dates[i_entry], "exit_date": dates[i_exit],
            "dir": direction, "gross": gross, "ret": gross - cost, "bars": i_exit - i_entry}


def run_tsmom(dates, series, spec):
    p, cost = spec["params"], spec["cost_bps_rt"] / 10000.0
    lb, hold = int(p["lookback"]), int(p["hold"])
    trades = []
    for sym in series:
        px = [series[sym][d] for d in dates]
        i = lb
        while i < len(dates) - 1:
            mom = px[i][1] / px[i - lb][1] - 1.0 if px[i - lb][1] else 0.0
            direction = 1 if mom > 0 else -1
            i_entry = i + 1
            i_exit = min(i_entry + hold - 1, len(dates) - 1)
            tr = trade(dates, series, sym, i_entry, i_exit, direction, cost)
            if tr:
                trades.append(tr)
            i = i_exit + 1
    return trades


def run_xsec(dates, series, spec):
    p, cost = spec["params"], spec["cost_bps_rt"] / 10000.0
    lb, skip = int(p["lookback"]), int(p.get("skip", 0))
    hold, top_k = int(p["hold"]), int(p["top_k"])
    ls = bool(p.get("long_short"))
    syms = list(series)
    trades = []
    i = lb + skip
    while i < len(dates) - 1:
        score = {}
        for s in syms:
            a = series[s][dates[i - skip]][1]
            b = series[s][dates[i - skip - lb]][1]
            if a and b:
                score[s] = a / b - 1.0
        if len(score) >= max(4, 2 * top_k):
            ranked = sorted(score, key=score.get)
            picks = [(s, 1) for s in ranked[-top_k:]]
            if ls:
                picks += [(s, -1) for s in ranked[:top_k]]
            i_entry = i + 1
            i_exit = min(i_entry + hold - 1, len(dates) - 1)
            for s, direction in picks:
                tr = trade(dates, series, s, i_entry, i_exit, direction, cost)
                if tr:
                    trades.append(tr)
        i += hold
    return trades


def run_sma(dates, series, spec):
    p, cost = spec["params"], spec["cost_bps_rt"] / 10000.0
    lb, hold = int(p["lookback"]), int(p["hold"])
    sym = list(series)[0]
    px = [series[sym][d] for d in dates]
    trades, i = [], lb
    while i < len(dates) - 1:
        sma = sum(x[1] for x in px[i - lb + 1:i + 1]) / lb
        if px[i][1] > sma:
            i_entry = i + 1
            i_exit = min(i_entry + hold - 1, len(dates) - 1)
            tr = trade(dates, series, sym, i_entry, i_exit, 1, cost)
            if tr:
                trades.append(tr)
            i = i_exit + 1
        else:
            i += 1
    return trades


def run_core(dates, series, spec, data_root):
    """Monthly risk-parity + trend sleeve; returns monthly portfolio returns and 60/40."""
    p, cost = spec["params"], spec["cost_bps_rt"] / 10000.0
    vol_lb, trend_lb, reb = int(p["vol_lookback"]), int(p["trend_lookback"]), int(p["rebalance"])
    syms = list(series)
    port, bench = [], []
    sp = load_series(data_root, "SPY")
    ag = load_series(data_root, "AGG")
    spm = {d: c for d, c in zip(sp["dates"], sp["close"])} if sp else {}
    agm = {d: c for d, c in zip(ag["dates"], ag["close"])} if ag else {}
    i = max(vol_lb, trend_lb)
    while i + reb < len(dates):
        vols, above = {}, {}
        for s in syms:
            px = [series[s][d][1] for d in dates[i - vol_lb:i + 1]]
            rets = [px[k] / px[k - 1] - 1 for k in range(1, len(px)) if px[k - 1]]
            v = st.stdev(rets) if len(rets) > 2 else None
            if v and v > 0:
                vols[s] = v
            above[s] = series[s][dates[i]][1] > series[s][dates[i - trend_lb]][1] if dates[i - trend_lb] in series[s] else False
        active = [s for s in vols if above.get(s)]
        if active:
            inv = {s: 1.0 / vols[s] for s in active}
            tot = sum(inv.values())
            w = {s: inv[s] / tot for s in active}
        else:
            w = {}
        r = 0.0
        for s, wi in w.items():
            a = series[s][dates[i]][1]
            b = series[s][dates[i + reb]][1]
            if a:
                r += wi * (b / a - 1.0)
        r -= cost * (sum(abs(v) for v in w.values()) or 1.0) if w else 0.0
        d0, d1 = dates[i], dates[i + reb]
        br = 0.0
        if d0 in spm and d1 in spm and d0 in agm and d1 in agm:
            br = 0.6 * (spm[d1] / spm[d0] - 1.0) + 0.4 * (agm[d1] / agm[d0] - 1.0)
        port.append(r)
        bench.append(br)
        i += reb
    return port, bench


# ------------------------------------------------------------------ stats
def norm_cdf(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def norm_ppf(q):
    lo, hi = -8.0, 8.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if norm_cdf(mid) < q:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def dsr(excess, n_trials):
    n = len(excess)
    if n < 10:
        return None
    m, sd = st.mean(excess), st.stdev(excess)
    if sd == 0:
        return None
    sr = m / sd
    m2 = sum((x - m) ** 2 for x in excess) / n
    m3 = sum((x - m) ** 3 for x in excess) / n
    m4 = sum((x - m) ** 4 for x in excess) / n
    skew = m3 / m2 ** 1.5 if m2 else 0.0
    kurt = m4 / m2 ** 2 if m2 else 3.0
    sr0 = math.sqrt(1.0 / (n - 1)) * (
        (1 - EULER) * norm_ppf(1 - 1.0 / n_trials) +
        EULER * norm_ppf(1 - 1.0 / (n_trials * math.e)))
    denom = 1 - skew * sr + (kurt - 1) / 4.0 * sr * sr
    if denom <= 0:
        return None
    return norm_cdf((sr - sr0) * math.sqrt(n - 1) / math.sqrt(denom))


def cluster_bootstrap(excess, clusters, B=10000, seed=42):
    """Resample exit-date clusters with replacement; return (lb, ub) of the mean."""
    if len(clusters) < 5:
        return None, None
    keys = sorted(clusters)
    rng = random.Random(seed)
    means = []
    for _ in range(B):
        tot, cnt = 0.0, 0
        for _ in range(len(keys)):
            k = keys[rng.randrange(len(keys))]
            vals = clusters[k]
            tot += sum(vals)
            cnt += len(vals)
        means.append(tot / cnt if cnt else 0.0)
    means.sort()
    lo = means[int(0.025 * (len(means) - 1))]
    hi = means[int(0.975 * (len(means) - 1))]
    return lo, hi


def monthly_excess(dates, series, trades, bench_mode, data_root, cost_total):
    """Daily strategy vs benchmark equity, aggregated to calendar months.

    Strategy daily return = sum over open trades of (1/k) * dir * asset daily
    return, where k = concurrent open trades; round-trip cost charged on the
    exit day. Benchmark daily return = the stated passive alternative held for
    the whole window. This is the honest unit for a timing test: per-trade
    excess over the same holding window is identically -cost by construction.
    """
    idx = {d: i for i, d in enumerate(dates)}
    syms = list(series)
    rets = {s: {d: (series[s][dates[i]][1] / series[s][dates[i - 1]][1] - 1.0)
                for i, d in enumerate(dates) if i > 0 and series[s][dates[i - 1]][1]}
            for s in syms}
    open_trades = {}
    for t in trades:
        open_trades.setdefault(t["entry_date"], []).append(t)
    exits_by_day = {}
    for t in trades:
        exits_by_day[t["exit_date"]] = exits_by_day.get(t["exit_date"], 0) + 1
    cost_rate = cost_total  # passed as the round-trip cost RATE (fraction)
    strat, bench = {}, {}
    active = []
    if bench_mode.startswith("asset:"):
        b = load_series(data_root, bench_mode.split(":", 1)[1])
        bmap = {d: c for d, c in zip(b["dates"], b["close"])} if b else {}
    for i, d in enumerate(dates):
        if i > 0:
            active = [t for t in active if idx.get(t["exit_date"], -1) >= i]
            k = len(active)
            sr = 0.0
            if k:
                sr = sum((1.0 / k) * t["dir"] * rets.get(t["symbol"], {}).get(d, 0.0) for t in active)
            sr -= exits_by_day.get(d, 0) * cost_rate / max(k, 1)
            if bench_mode == "cash":
                br = 0.0
            elif bench_mode == "universe_ew":
                br = st.mean([rets[s].get(d, 0.0) for s in syms]) if syms else 0.0
            elif bench_mode.startswith("asset:"):
                prev = dates[i - 1]
                br = (bmap.get(d, 0) / bmap.get(prev, 0) - 1.0) if bmap.get(prev) else 0.0
            else:  # same_symbol: equal-weight buy-and-hold of the traded symbols
                held = {t["symbol"] for t in trades}
                br = st.mean([rets[s].get(d, 0.0) for s in held]) if held else 0.0
            month = d[:7]
            strat[month] = (1 + strat.get(month, 0.0)) * (1 + sr) - 1
            bench[month] = (1 + bench.get(month, 0.0)) * (1 + br) - 1
        active += [t for t in open_trades.get(d, []) if idx.get(t["exit_date"], -1) >= i]
    months = sorted(set(strat) & set(bench))
    return [strat[m] - bench[m] for m in months], months, [strat[m] for m in months], [bench[m] for m in months]


def summarise(trades, spec, n_trials, B, monthly=None, monthly_dates=None, strat_m=None, bench_m=None):
    if not trades:
        return {"n": 0, "verdict": "INSUFFICIENT_DATA", "reasons": ["no trades generated"]}
    net = [t["ret"] for t in trades]
    if monthly:
        ex = monthly
    else:
        ex = [t["excess"] for t in trades]
    n = len(ex)
    mean_ex = st.mean(ex)
    clusters = {m: [x] for m, x in zip(monthly_dates or [], ex)} if monthly else {}
    if not monthly:
        for t in trades:
            clusters.setdefault(t["exit_date"], []).append(t["excess"])
    lb, ub = cluster_bootstrap(ex, clusters, B=B)
    d = dsr(ex, n_trials)
    by_sym = {}
    for t in trades:
        by_sym[t["symbol"]] = by_sym.get(t["symbol"], 0.0) + abs(t["excess"])
    tot = sum(by_sym.values()) or 1.0
    top_sym, top_share = max(by_sym.items(), key=lambda kv: kv[1])[0], max(by_sym.values()) / tot
    if monthly:
        mid = monthly_dates[len(monthly_dates) // 2]
        h1 = [x for m, x in zip(monthly_dates, ex) if m <= mid]
        h2 = [x for m, x in zip(monthly_dates, ex) if m > mid]
    else:
        entries = sorted(t["entry_date"] for t in trades)
        mid = entries[len(entries) // 2]
        h1 = [t["excess"] for t in trades if t["entry_date"] <= mid]
        h2 = [t["excess"] for t in trades if t["entry_date"] > mid]
    h1m = st.mean(h1) if h1 else None
    h2m = st.mean(h2) if h2 else None
    gates = {
        "G1_n": n >= (36 if monthly else 100),
        "G2_bootstrap_ci_lb_gt_0": lb is not None and lb > 0,
        "G3_dsr_ge_0.95": d is not None and d >= 0.95,
        "G4_symbol_share_le_35pct": top_share <= 0.35,
        "G5_halves_positive": (h1m is not None and h2m is not None and h1m > 0 and h2m > 0),
    }
    reasons = []
    if n < (36 if monthly else 100):
        reasons.append(f"n={n} below G1 ({36 if monthly else 100})")
    if lb is not None and lb <= 0:
        reasons.append(f"bootstrap CI-LB {lb:.4f}% <= 0 at 2x cost")
    if ub is not None and ub < 0:
        reasons.append(f"bootstrap CI-UB {ub:.4f}% < 0 (no positive edge in interval)")
    if d is not None and d < 0.95:
        reasons.append(f"DSR {d:.3f} < 0.95 at N={n_trials}")
    if top_share > 0.35:
        reasons.append(f"top symbol {top_sym} = {top_share:.0%} of |PnL| > 35%")
    if not (h1m and h2m and h1m > 0 and h2m > 0):
        reasons.append("not positive in both halves")
    if n < (36 if monthly else 100):
        verdict = "INSUFFICIENT_DATA"
    elif all(gates.values()):
        verdict = "PROVEN"
    elif ub is not None and ub < 0:
        verdict = "KILLED"
    else:
        verdict = "NOT_PROVEN"
    return {
        "spec_id": spec["id"], "hypothesis": spec["hypothesis"], "payer": spec.get("payer", ""),
        "n": n, "n_clusters": len(clusters), "unit": "monthly_marks" if monthly else "trades",
        "mean_net_pct": 100 * st.mean(net), "mean_excess_pct": 100 * mean_ex,
        "ann_excess_pct": 100 * ((1 + mean_ex) ** 12 - 1) if monthly else None,
        "strategy_total_pct": 100 * math.prod([1 + r for r in strat_m]) - 100 if monthly else None,
        "benchmark_total_pct": 100 * math.prod([1 + r for r in bench_m]) - 100 if monthly else None,
        "ci95_lb_excess_pct": 100 * lb if lb is not None else None,
        "ci95_ub_excess_pct": 100 * ub if ub is not None else None,
        "dsr_excess": d, "fleet_trials": n_trials,
        "top_symbol": top_sym, "top_symbol_share": top_share,
        "halves_excess_pct": [100 * h1m if h1m is not None else None,
                              100 * h2m if h2m is not None else None],
        "gates": gates, "verdict": verdict, "reasons": reasons,
        "params": spec["params"], "cost_bps_rt": spec["cost_bps_rt"],
        "benchmark": spec.get("benchmark"),
    }


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-root", default="data/cache/hub_scan")
    ap.add_argument("--specs", default="research/edge_program/specs.json")
    ap.add_argument("--out", default="audit_dashboard/data/audit4_edge_program.json")
    ap.add_argument("--bootstrap-B", type=int, default=10000)
    ap.add_argument("--check", action="store_true", help="verify only, no writes")
    args = ap.parse_args()

    raw = open(args.specs, encoding="utf-8").read()
    specs = json.loads(raw)
    spec_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    proto = specs["protocol"]
    n_trials = int(proto["gates"]["G3_fleet_trials"])

    rows = []
    for spec in specs["specs"]:
        dates, series = align(args.data_root, spec["symbols"])
        missing = [s for s in spec["symbols"] if s not in series]
        data_status = ("ok" if not missing else
                       f"partial: {len(series)}/{len(spec['symbols'])} symbols found; missing {','.join(missing)}")
        if not series:
            rows.append({"asset_class": spec["asset_class"], "spec_id": spec["id"],
                         "hypothesis": spec["hypothesis"], "payer": spec.get("payer", ""),
                         "data_status": "missing: no cached series", "verdict": "INSUFFICIENT_DATA",
                         "reasons": ["no OHLCV cache for any listed symbol"]})
            continue
        kind = spec["kind"]
        if kind == "tsmom":
            trades = run_tsmom(dates, series, spec)
        elif kind == "xsec_mom":
            trades = run_xsec(dates, series, spec)
        elif kind == "sma_filter":
            trades = run_sma(dates, series, spec)
        elif kind == "core_sleeve":
            port, bench = run_core(dates, series, spec, args.data_root)
            if len(port) < 12:
                rows.append({"asset_class": spec["asset_class"], "spec_id": spec["id"],
                             "hypothesis": spec["hypothesis"], "payer": spec.get("payer", ""),
                             "data_status": data_status, "verdict": "INSUFFICIENT_DATA",
                             "reasons": [f"only {len(port)} monthly marks"]})
                continue
            def shp(x):
                return st.mean(x) / st.stdev(x) * math.sqrt(12) if len(x) > 2 and st.stdev(x) else None
            def mdd(x):
                eq = peak = 1.0
                dd = 0.0
                for r in x:
                    eq *= 1 + r
                    peak = max(peak, eq)
                    dd = min(dd, eq / peak - 1)
                return dd
            rows.append({
                "asset_class": spec["asset_class"], "spec_id": spec["id"],
                "hypothesis": spec["hypothesis"], "payer": spec.get("payer", ""),
                "data_status": data_status, "n": len(port), "verdict": "NOT_PROVEN",
                "reasons": ["core sleeve: drawdown-control claim only; alpha gates do not apply"],
                "core_metrics": {
                    "months": len(port),
                    "sleeve_sharpe_ann": shp(port), "sixty_forty_sharpe_ann": shp(bench),
                    "sleeve_max_dd": mdd(port), "sixty_forty_max_dd": mdd(bench),
                    "sleeve_cagr": (math.prod([1 + r for r in port]) ** (12 / len(port)) - 1) * 100,
                    "sixty_forty_cagr": (math.prod([1 + r for r in bench]) ** (12 / len(bench)) - 1) * 100,
                },
            })
            continue
        else:
            rows.append({"asset_class": spec["asset_class"], "spec_id": spec["id"],
                         "hypothesis": spec["hypothesis"], "verdict": "INSUFFICIENT_DATA",
                         "reasons": [f"unknown kind {kind}"]})
            continue
        # attach benchmark excess per trade
        for t in trades:
            bench_mode = spec.get("benchmark", "same_symbol")
            if bench_mode.startswith("asset:"):
                b = load_series(args.data_root, bench_mode.split(":", 1)[1])
                bmap = {d: c for d, c in zip(b["dates"], b["close"])} if b else {}
                a, z = bmap.get(t["entry_date"]), bmap.get(t["exit_date"])
                br = (z / a - 1.0) if a and z else 0.0
                t["excess"] = t["ret"] - t["dir"] * br
            elif bench_mode == "cash":
                t["excess"] = t["ret"]
            elif bench_mode == "universe_ew":
                rets = []
                for s in series:
                    o, c = series[s][t["entry_date"]][0], series[s][t["exit_date"]][1]
                    if o:
                        rets.append(c / o - 1)
                br = st.mean(rets) if rets else 0.0
                t["excess"] = t["ret"] - br
            else:  # same_symbol
                t["excess"] = t["ret"] - t["dir"] * t["gross"]
        monthly, months, sm, bm = monthly_excess(
            dates, series, trades, spec.get("benchmark", "same_symbol"), args.data_root,
            spec["cost_bps_rt"] / 10000.0)
        s = summarise(trades, spec, n_trials, args.bootstrap_B, monthly=monthly,
                      monthly_dates=months, strat_m=sm, bench_m=bm)
        s["asset_class"] = spec["asset_class"]
        s["data_status"] = data_status
        s["excess_unit_note"] = ("monthly marks: strategy equity (equal-weight concurrent positions, "
                                 "cost on exit) minus passive benchmark")
        rows.append(s)
        print(f"{spec['asset_class']:12s} {spec['id']:18s} n={s['n']:5d} "
              f"excess/mo={s.get('mean_excess_pct', 0):8.4f}% CI-LB={s.get('ci95_lb_excess_pct')} "
              f"DSR={s.get('dsr_excess')} -> {s['verdict']}", flush=True)

    covered = {r["asset_class"] for r in rows}
    for cls in CLASSES:
        if cls not in covered:
            rows.append({"asset_class": cls, "spec_id": None, "hypothesis": None, "payer": None,
                         "data_status": NO_DATA.get(cls, "no data layer"),
                         "verdict": "INSUFFICIENT_DATA", "reasons": [NO_DATA.get(cls, "no data layer")]})
    order = {c: i for i, c in enumerate(CLASSES)}
    rows.sort(key=lambda r: order.get(r["asset_class"], 99))

    payload = {
        "schema": "audit4_edge_program.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "spec_hash": spec_hash,
        "specs_file": args.specs,
        "plan_doc": "docs/edge_program/EDGE_PROGRAM.md",
        "protocol": proto,
        "limitations": ["daily bars: no TP/SL first-touch ordering, time exits only",
                        "front-month futures proxies are not roll-adjusted",
                        "bond data is price-only (no coupons)",
                        "no survivorship-free PIT equity universe"],
        "classes": rows,
    }
    if args.check:
        print(json.dumps({r["asset_class"]: r["verdict"] for r in rows}, indent=2))
        return 0
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print(f"wrote {args.out} ({len(rows)} class rows, spec {spec_hash[:12]})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
