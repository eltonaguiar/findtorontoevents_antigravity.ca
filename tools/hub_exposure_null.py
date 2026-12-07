#!/usr/bin/env python3
"""Exposure-matched time-shift null for hub rows, built from their PUBLISHED trades.

Same question as tools/kyt_exposure_bench.py, generalised to any row the hub reports:
Calmar is scale-invariant, so a rule that is in the market a third of the time earns
roughly a third of the return with roughly a third of the drawdown and can beat
buy-and-hold's Calmar with no timing skill at all. The only way to tell skill from
scaling is to ask whether the rule beats ITSELF moved to random dates.

  null = joint circular time shift of every leg of a row by one random offset per draw

which holds per-symbol exposure exactly, keeps each block's length, keeps direction (a
SHORT leg still earns the short return) and keeps the cross-symbol co-movement a real
rule has. Independent per-symbol draws would inflate a 3-leg union's exposure to
~1-(1-e)^3 and make the null trivially weak.

Honesty rails:
  * reads the trades the row already publishes (the hub's evidence contract), not a
    re-implementation of the rule - so a row cannot be flattered by a kinder engine;
  * charges the row's own cost_bps_rt on each entry day;
  * one common window per row (intersection of its symbols' calendars), stated;
  * a symbol with no price panel makes the row NO_PANEL with the symbols named - a
    silently dropped row would read as a pass;
  * PAPER ONLY. A measurement, not a signal.

    python3 tools/hub_exposure_null.py [--class CRYPTO] [--status CANDIDATE]
                                       [--draws 1000] [--json reports/...json]
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import sys

import numpy as np
import pandas as pd

try:  # run as a script or imported as tools.hub_exposure_null
    from cost_gate_validation import MissingCostError, resolve_row_cost
except ImportError:  # pragma: no cover - import layout only
    from tools.cost_gate_validation import MissingCostError, resolve_row_cost

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PANEL = os.path.join(ROOT, "data", "cache", "hub_scan")
SEED = 20261204


def panel_path(sym):
    try:
        from panel_paths import panel_file
    except ImportError:  # imported as tools.hub_exposure_null
        from tools.panel_paths import panel_file
    # Longest history, not the first spelling that happens to exist: the
    # sanitised EURUSD_X_1d.csv (2021+) shadows EURUSD=X_1d.csv (2003+).
    return panel_file(sym, PANEL)


def load_close(sym):
    p = panel_path(sym)
    if not p:
        return None
    d = pd.read_csv(p)
    d.columns = [c.strip().lower() for c in d.columns]
    date_col = "date" if "date" in d.columns else d.columns[0]
    close_col = "close" if "close" in d.columns else None
    if close_col is None:
        return None
    d["date"] = pd.to_datetime(d[date_col], errors="coerce")
    d = d.dropna(subset=["date"]).set_index("date").sort_index()
    d["close"] = pd.to_numeric(d[close_col], errors="coerce")
    d = d.dropna(subset=["close"])
    return d["close"][~d.index.duplicated(keep="last")]


def as_ts(x):
    if x is None:
        return None
    try:
        t = pd.Timestamp(str(x))
    except Exception:
        return None
    if t.tz is not None:
        t = t.tz_convert("UTC").tz_localize(None)
    return t.normalize()


def side_of(trade):
    s = str(trade.get("side") or "").upper()
    if s in ("LONG", "BUY"):
        return 1
    if s in ("SHORT", "SELL"):
        return -1
    try:
        return 1 if int(trade.get("direction")) > 0 else -1
    except Exception:
        return None


def resolve(index, ts):
    """Position of the last bar at or before `ts` (-1 if before the window)."""
    if ts is None:
        return -1
    return int(np.searchsorted(index.values, np.datetime64(ts), side="right")) - 1


def metrics(pos, r, index, cost_hits=(), cost=0.0):
    x = r * pos.astype(float)
    if cost_hits:
        x = x.copy()
        for i, w in cost_hits:
            if 0 <= i < len(x):
                x[i] -= cost * w
    eq = np.cumprod(1.0 + x)
    years = max((index[-1] - index[0]).days / 365.25, 1e-9)
    total = float(eq[-1]) - 1.0 if len(eq) else 0.0
    cagr = (1.0 + total) ** (1.0 / years) - 1.0 if total > -1 else -1.0
    peak = np.maximum.accumulate(eq)
    mdd = float(np.min(eq / peak - 1.0)) if len(eq) else 0.0
    return {"exposure": round(float((pos != 0).mean()), 4),
            "total_pct": round(total * 100.0, 2),
            "cagr_pct": round(cagr * 100.0, 2),
            "maxdd_pct": round(mdd * 100.0, 2),
            "calmar": round(cagr / abs(mdd), 3) if mdd < 0 else None}


def entry_days(grid):
    """Days a signed grid goes from flat to in-market (one cost per entry)."""
    return np.where((grid != 0) & (np.concatenate(([0], grid[:-1])) == 0))[0]


def pct_rank(null, value):
    null = np.asarray([v for v in null if v is not None], float)
    if not len(null) or value is None:
        return None, None
    return round(float((null >= value).mean()), 4), round(float(np.median(null)), 3)


def bench_row(row, draws, rng):
    ev = row.get("evidence") or {}
    trades = [t for t in (ev.get("trades") or []) if t.get("symbol")]
    out = {"id": row.get("id"), "name": row.get("name"), "agent": row.get("agent"),
           "status": row.get("status"), "asset_class": row.get("asset_class"),
           "published_n": ev.get("n"), "published_mean_net_pct": ev.get("mean_net_pct"),
           "published_t": ev.get("t"), "published_pf": ev.get("pf"),
           "n_legs": len(trades)}
    # The measurement charges the row's own cost on every entry. A row with no
    # explicit cost cannot be measured: charging zero would compare a cost-free
    # strategy against a cost-free null and hand it a pass it did not earn, so
    # the row is reported NO_COST instead of being silently repriced at zero.
    try:
        cost, cost_source = resolve_row_cost(row, source="strategies_hub.json")
    except MissingCostError as exc:
        out.update({"cost_bps_rt": None, "cost_source": None,
                    "verdict": "NO_COST", "cost_error": str(exc),
                    "note": "no explicit cost_bps_rt on the row, in evidence, or on "
                            "every trade; not measured rather than measured at zero"})
        return out
    cost_frac = cost / 10000.0  # bps -> per-trade return fraction
    out["cost_bps_rt"] = cost
    out["cost_source"] = cost_source
    if not trades:
        out["verdict"] = "NO_TRADES"
        return out

    syms = sorted({str(t["symbol"]) for t in trades})
    closes = {s: load_close(s) for s in syms}
    missing = [s for s, c in closes.items() if c is None]
    if missing:
        out.update({"verdict": "NO_PANEL", "missing_symbols": missing,
                    "note": "no daily price panel for these symbols, so the row cannot be "
                            "measured against its own timing; not silently skipped"})
        return out

    common = closes[syms[0]].index
    for s in syms[1:]:
        common = common.intersection(closes[s].index)
    if len(common) < 60:
        out.update({"verdict": "WINDOW_TOO_SHORT", "window_bars": len(common)})
        return out
    rets = {s: closes[s].reindex(common).pct_change().fillna(0.0).values for s in syms}
    w = 1.0 / len(syms)

    pos = {s: np.zeros(len(common), dtype=np.int8) for s in syms}
    hits, used, outside = [], 0, 0
    for t in trades:
        d = side_of(t)
        s = str(t["symbol"])
        if d is None or s not in pos:
            continue
        i0 = resolve(common, as_ts(t.get("entry_ts") or t.get("signal_ts")))
        i1 = resolve(common, as_ts(t.get("exit_ts")))
        if i1 < 0:
            outside += 1
            continue
        i0 = max(i0, 0)
        if i1 < i0:
            outside += 1
            continue
        pos[s][i0:i1 + 1] = d
        hits.append((i0, w))
        used += 1

    if used == 0:
        out.update({"verdict": "NO_TRADES_IN_WINDOW", "window": [str(common[0].date()), str(common[-1].date())],
                    "trades_outside_window": outside})
        return out

    port = sum(rets[s] * pos[s] for s in syms) * w
    exposed = np.any([pos[s] != 0 for s in syms], axis=0)
    # metrics() multiplies by a 0/1 presence grid; the signed legs are already inside
    # `port`, so this keeps the sign and only gates the days.
    strat = metrics(np.where(exposed, 1, 0).astype(np.int8),
                    np.where(exposed, port, 0.0), common,
                    [(i, w) for i, w in hits], cost_frac)
    bh = metrics(np.ones(len(common), dtype=np.int8),
                 sum(rets[s] for s in syms) * w, common)

    null_calmar, null_cagr, null_expo = [], [], []
    n = len(common)
    for _ in range(draws):
        k = int(rng.integers(1, n))
        shifted = {s: np.roll(pos[s], k) for s in syms}
        p2 = sum(rets[s] * shifted[s] for s in syms) * w
        exp2 = np.any([shifted[s] != 0 for s in syms], axis=0)
        # The null pays the same per-entry cost as the strategy, so being out of the
        # market more often is not rewarded in the comparison.
        hits2 = [(int(i), w) for s in syms for i in entry_days(shifted[s])]
        m = metrics(np.where(exp2, 1, 0).astype(np.int8),
                    np.where(exp2, p2, 0.0), common, hits2, cost_frac)
        null_calmar.append(m["calmar"])
        null_cagr.append(m["cagr_pct"])
        null_expo.append(m["exposure"])

    p_cal, med_cal = pct_rank(null_calmar, strat["calmar"])
    p_cagr, med_cagr = pct_rank(null_cagr, strat["cagr_pct"])
    if strat["calmar"] is None or p_cal is None:
        verdict = "NO_DATA"
    elif p_cal <= 0.05 and p_cagr is not None and p_cagr <= 0.05:
        verdict = "TIMING"
    elif p_cal >= 0.10:
        verdict = "EXPOSURE"
    else:
        verdict = "WEAK"

    # Beating random timing is not the same as beating the asset: a rule can time better
    # than a coin flip and still lose to simply holding. The label must say which.
    bb_cagr = bh["cagr_pct"] is not None and strat["cagr_pct"] > bh["cagr_pct"]
    bb_cal = (bh["calmar"] is not None and strat["calmar"] is not None
              and strat["calmar"] > bh["calmar"])
    if verdict == "TIMING" and not (bb_cagr or bb_cal):
        verdict = "TIMING_LAGS_BH"

    out.update({
        "window": [str(common[0].date()), str(common[-1].date())],
        "symbols": syms, "legs_used": used, "trades_outside_window": outside,
        "strategy": strat, "buyhold": bh,
        "beats_bh_cagr": bb_cagr, "beats_bh_calmar": bb_cal,
        "null": {"draws": draws, "median_calmar": med_cal, "median_cagr_pct": med_cagr,
                 "median_exposure": round(float(np.median(null_expo)), 4),
                 "p_calmar_ge": p_cal, "p_cagr_ge": p_cagr},
        "verdict": verdict,
    })
    return out


def write_md(out, path):
    L = ["# Exposure-matched time-shift null for hub rows", "",
         "Generated %s. PAPER ONLY." % out["generated_at"], "",
         "Question: does the row beat **itself moved to random dates** at the same exposure? "
         "Calmar is scale-invariant, so a Calmar win over buy-and-hold on its own proves "
         "nothing about timing. Null = joint circular time shift of every leg, 1000 draws.",
         "",
         "| row | agent | n (pub) | window | exposure | CAGR | maxDD | Calmar | null med. Calmar | p(Calmar) | p(CAGR) | BH CAGR | BH Calmar | verdict |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in out["rows"]:
        s, n, bh = r.get("strategy") or {}, r.get("null") or {}, r.get("buyhold") or {}
        L.append("| %s | %s | %s | %s..%s | %s | %s | %s | %s | %s | %s | %s | %s | %s | **%s** |"
                 % (r["id"], r.get("agent"), r.get("published_n"),
                    (r.get("window") or ["?", "?"])[0], (r.get("window") or ["?", "?"])[1],
                    ("%.0f%%" % (s["exposure"] * 100)) if "exposure" in s else "—",
                    s.get("cagr_pct", "—"), s.get("maxdd_pct", "—"), s.get("calmar", "—"),
                    n.get("median_calmar", "—"), n.get("p_calmar_ge", "—"),
                    n.get("p_cagr_ge", "—"), bh.get("cagr_pct", "—"), bh.get("calmar", "—"),
                    r["verdict"]))
    L += ["", "Verdict key: TIMING = beats the shifted null on Calmar **and** CAGR at "
              "p<=0.05 **and** beats buy-and-hold on at least one of the two; "
              "TIMING_LAGS_BH = beats random timing but loses to simply holding the same "
              "symbols on both Calmar and CAGR; EXPOSURE = holding the same days at random "
              "does just as well (p>=0.10); WEAK = neither; NO_PANEL = the row's symbols "
              "have no daily panel here, so it is reported, not silently dropped.", "",
          "Cost: the row's own cost_bps_rt charged on each entry day (weighted 1/symbols), "
          "and the shifted null pays the same per-entry cost on its own entries. The "
          "buy-and-hold comparator pays no cost, which flatters it.", ""]
    with open(path, "w") as f:
        f.write("\n".join(L))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--class", dest="klass", default="CRYPTO")
    ap.add_argument("--status", default="CANDIDATE")
    ap.add_argument("--draws", type=int, default=1000)
    today = pd.Timestamp.now(tz="UTC").date()
    ap.add_argument("--json", default=os.path.join(ROOT, "reports", "hub_exposure_null_%s.json" % today))
    ap.add_argument("--md", default=os.path.join(ROOT, "reports", "hub_exposure_null_%s.md" % today))
    a = ap.parse_args()

    sys.path.insert(0, os.path.join(ROOT, "tools"))
    sys.path.insert(0, ROOT)
    import strategy_hub as hub  # noqa: E402

    rows = hub.ingest()[0]
    sel = [r for r in rows
           if (a.klass == "any" or r.get("asset_class") == a.klass)
           and (a.status == "any" or r.get("status") == a.status)]
    sel.sort(key=lambda r: -((r.get("evidence") or {}).get("n") or 0))
    print("%d %s row(s) with status %s" % (len(sel), a.klass, a.status))

    rng = np.random.default_rng(SEED)
    out = {"generated_at": pd.Timestamp.now(tz="UTC").isoformat(),
           "class": a.klass, "status": a.status, "draws": a.draws, "seed": SEED,
           "note": "PAPER ONLY. Null = joint circular time shift of every leg of the row; "
                   "exposure, block lengths, direction and cross-symbol co-movement preserved.",
           "rows": []}
    for r in sel:
        res = bench_row(r, a.draws, rng)
        out["rows"].append(res)
        if res["verdict"] in ("NO_PANEL", "NO_TRADES", "NO_TRADES_IN_WINDOW", "WINDOW_TOO_SHORT"):
            print("  %-8s %-26s %s %s" % (res["id"], str(res.get("name"))[:26], res["verdict"],
                                          res.get("missing_symbols") or ""))
            continue
        s, n, bh = res["strategy"], res["null"], res["buyhold"]
        print("  %-8s %-26s exp=%5.1f%% CAGR=%7.1f%% DD=%6.1f%% Calmar=%5s | "
              "null med=%5s p_cal=%s p_cagr=%s | BH CAGR=%6.1f%% Calmar=%5s -> %s"
              % (res["id"], str(res.get("name"))[:26], s["exposure"] * 100, s["cagr_pct"],
                 s["maxdd_pct"], s["calmar"], n["median_calmar"], n["p_calmar_ge"],
                 n["p_cagr_ge"], bh["cagr_pct"], bh["calmar"], res["verdict"]))

    counts = collections.Counter(r["verdict"] for r in out["rows"])
    out["summary"] = dict(counts)
    with open(a.json, "w") as f:
        json.dump(out, f, indent=1)
    write_md(out, a.md)
    print("verdicts:", dict(counts))
    print("wrote %s\nwrote %s" % (os.path.relpath(a.json, ROOT), os.path.relpath(a.md, ROOT)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
