#!/usr/bin/env python3
"""Measure the three pre-registered COT / put-call rules: H-295, H-296, H-297.

Implements exactly what reports/hypothesis_registry.json locked before any number
was seen:

  H-295 FX-05 cot_extreme_fade   - non-commercial net % of OI, 156-week percentile,
                                   fade >=90th / <=10th, 4-week hold, 4 bps RT.
  H-296 CM-02 cot_commercial_net_long - commercial net % of OI, same percentile,
                                   FOLLOW >=90th / <=10th, 4-week hold, 12 bps RT.
  H-297 OP-10 put_call_ratio_extreme - CBOE equity P/C, 252-day percentile,
                                   long SPY >=90th / short <=10th, 5-day hold, 8 bps.

Conventions fixed in the registration:
  entry   first price bar strictly after report_date + 3 calendar days
          (COT is measured Tuesday and released Friday 15:30 ET);
  one position at a time per instrument, so n counts independent trades;
  IS <= 2018-12-31, OOS >= 2019-01-01;
  REJECTED if mean net <= 0 or t < 2 at n >= 100, INSUFFICIENT_N if n < 100.

    python3 tools/cot_pc_measure.py
"""
from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PANEL = os.path.join(ROOT, "data", "cache", "hub_scan")
COT = os.path.join(ROOT, "reports", "cftc_cot_snapshot.csv")
PC = os.path.join(ROOT, "reports", "cboe_equity_pc_history.csv")
OUT = os.path.join(ROOT, "reports", "h295_h296_h297_measure_2026-12-04.json")
IS_END = pd.Timestamp("2018-12-31")
LAG_DAYS = 3


def load_prices(sym):
    try:
        from panel_paths import clean_fx_spikes, panel_file
    except ImportError:
        from tools.panel_paths import clean_fx_spikes, panel_file
    # Longest history, not the sanitised spelling: `EURUSD_X_1d.csv` starts in
    # 2021 and silently truncated every FOREX measurement built on this loader.
    p = panel_file(sym) or os.path.join(PANEL, "%s_1d.csv" % sym.replace("=", "_"))  # panel-filename-ok: fallback only when panel_file finds nothing
    if not os.path.exists(p):
        raise FileNotFoundError(p)
    d = pd.read_csv(p)
    d.columns = [c.strip().lower() for c in d.columns]
    d = d.rename(columns={"adj close": "adj_close"})
    d["date"] = pd.to_datetime(d["date"], errors="coerce")
    d = d.dropna(subset=["date"]).set_index("date").sort_index()
    for c in ("open", "close", "high", "low"):
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d = d.dropna(subset=["open", "close"])
    d = d[~d.index.duplicated(keep="last")]
    d, _repairs = clean_fx_spikes(d, sym)
    return d


def pctile(s, win):
    return s.rolling(win).apply(lambda w: float((w <= w[-1]).mean()), raw=True)


def trades_cot(df, signal_col, hi_follow, proxy, sign, hold, cost, win=156):
    """Walk one contract's weekly series and produce non-overlapping trades."""
    px = load_prices(proxy)
    cal = px.index
    sig = df.set_index("date")[signal_col].dropna()
    pct = pctile(sig, win).dropna()
    out = []
    busy_until = None
    for dt, p in pct.items():
        if p >= 0.90:
            direction = 1 if hi_follow else -1
        elif p <= 0.10:
            direction = -1 if hi_follow else 1
        else:
            continue
        direction *= sign
        start = dt + pd.Timedelta(days=LAG_DAYS)
        i = int(np.searchsorted(cal.values, np.datetime64(start), side="right"))
        if i >= len(cal) or i + hold >= len(cal):
            continue
        if busy_until is not None and cal[i] <= busy_until:
            continue
        entry, exit_ = float(px["open"].iloc[i]), float(px["open"].iloc[i + hold])
        if not (entry > 0 and exit_ > 0):
            continue
        gross = direction * (exit_ / entry - 1.0) * 100.0
        out.append({"proxy": proxy, "signal_date": str(dt.date()),
                    "entry_ts": str(cal[i].date()), "exit_ts": str(cal[i + hold].date()),
                    "direction": direction, "pctile": round(float(p), 3),
                    "gross_pct": round(gross, 4),
                    "net_pct": round(gross - cost / 100.0, 4)})
        busy_until = cal[i + hold]
    return out


def trades_pc(hold=5, cost=8, win=252):
    pc = pd.read_csv(PC, parse_dates=["date"]).set_index("date")["pc_ratio"].sort_index()
    px = load_prices("SPY")
    cal = px.index
    pct = pctile(pc, win).dropna()
    out, busy_until = [], None
    for dt, p in pct.items():
        if p >= 0.90:
            direction = 1
        elif p <= 0.10:
            direction = -1
        else:
            continue
        i = int(np.searchsorted(cal.values, np.datetime64(dt), side="right"))
        if i >= len(cal) or i + hold >= len(cal):
            continue
        if busy_until is not None and cal[i] <= busy_until:
            continue
        entry, exit_ = float(px["open"].iloc[i]), float(px["open"].iloc[i + hold])
        if not (entry > 0 and exit_ > 0):
            continue
        gross = direction * (exit_ / entry - 1.0) * 100.0
        out.append({"proxy": "SPY", "signal_date": str(dt.date()),
                    "entry_ts": str(cal[i].date()), "exit_ts": str(cal[i + hold].date()),
                    "direction": direction, "pctile": round(float(p), 3),
                    "gross_pct": round(gross, 4), "net_pct": round(gross - cost / 100.0, 4)})
        busy_until = cal[i + hold]
    return out


def stats(tr):
    if not tr:
        return {"n": 0}
    v = np.array([t["net_pct"] for t in tr], float)
    n = len(v)
    mean, sd = float(v.mean()), float(v.std(ddof=1)) if n > 1 else 0.0
    t = mean / (sd / np.sqrt(n)) if n > 1 and sd > 0 else 0.0
    gains, losses = v[v > 0].sum(), abs(v[v <= 0].sum())
    is_, oos = [t for t in tr if pd.Timestamp(t["entry_ts"]) <= IS_END], \
               [t for t in tr if pd.Timestamp(t["entry_ts"]) > IS_END]

    def _h(x):
        if len(x) < 2:
            return {"n": len(x), "mean": round(float(np.mean(x)), 3) if x else None}
        a = np.array(x, float)
        s = a.std(ddof=1)
        return {"n": len(a), "mean": round(float(a.mean()), 3),
                "t": round(float(a.mean() / (s / np.sqrt(len(a)))), 2) if s else None}
    return {"n": n, "mean_net_pct": round(mean, 3), "t": round(t, 2),
            "pf": round(float(gains / losses), 2) if losses else None,
            "wr": round(float((v > 0).mean()), 3),
            "window": "%s..%s" % (tr[0]["entry_ts"], tr[-1]["exit_ts"]),
            "is": _h([t["net_pct"] for t in is_]),
            "oos": _h([t["net_pct"] for t in oos])}


LEDGER = os.path.join(ROOT, "research", "theory_lab", "observe_ledger.json")


def update_ledger(out):
    """Persist these measurements where the hub actually reads them.

    strategy_hub.apply_measured_ledgers() attaches trades from this ledger to hub
    rows that report n=0. Writing only the JSON report left the page showing the
    old sample: after the panel-loader fix produced 933 FX-05 trades, the hub
    still displayed the pre-fix 620 because nothing rewrote this file.
    """
    if not os.path.exists(LEDGER):
        return []
    try:
        doc = json.load(open(LEDGER))
    except Exception as e:  # a corrupt ledger must not fail the measurement
        print("ledger not updated (%s)" % e)
        return []
    rules = doc.setdefault("rules", {})
    written = []
    for key, s in out.items():
        name = key.split()[-1]                      # "H-295 FX-05 cot_extreme_fade" -> cot_extreme_fade
        entry = dict(rules.get(name) or {})
        entry.setdefault("id", key)
        entry["summary"] = {k: s.get(k) for k in ("n", "mean_net_pct", "t", "pf", "wr")}
        entry["window"] = s.get("window")
        entry["trades"] = s.get("trades") or []
        entry["is"], entry["oos"] = s.get("is"), s.get("oos")
        entry["verdict"] = s.get("verdict")
        entry["code_path"] = "tools/cot_pc_measure.py"
        entry["measured_at"] = pd.Timestamp.utcnow().date().isoformat()
        rules[name] = entry
        written.append((name, entry["summary"].get("n")))
    doc["generated_at"] = pd.Timestamp.utcnow().isoformat()
    json.dump(doc, open(LEDGER, "w"), indent=1)
    return written


def verdict(s, min_n=100):
    if s.get("n", 0) < min_n:
        return "INSUFFICIENT_N"
    if s["mean_net_pct"] <= 0 or (s.get("t") or 0) < 2:
        return "REJECTED"
    return "SUPPORTED"


def main():
    cot = pd.read_csv(COT, parse_dates=["date"])
    out = {}

    fx, cm = [], []
    for (code, _), g in cot.groupby(["code", "market"]):
        g = g.sort_values("date").copy()
        oi = g["open_interest_all"].replace(0, np.nan)
        g["spec_pct"] = (g["noncomm_positions_long_all"] - g["noncomm_positions_short_all"]) / oi
        g["comm_pct"] = (g["comm_positions_long_all"] - g["comm_positions_short_all"]) / oi
        proxy, sign = g["proxy"].iloc[0], int(g["sign"].iloc[0])
        fx += trades_cot(g[["date", "spec_pct"]], "spec_pct", False, proxy, sign, 20, 4)
        cm += trades_cot(g[["date", "comm_pct"]], "comm_pct", True, proxy, sign, 20, 12)

    for key, tr, note in (("H-295 FX-05 cot_extreme_fade", fx, "fade speculators, 4 pairs"),
                          ("H-296 CM-02 cot_commercial_net_long", cm, "follow commercials, 5 commodities")):
        s = stats(tr)
        s["verdict"] = verdict(s)
        s["note"] = note
        s["trades"] = tr
        out[key] = s
        print("%-42s n=%-4d mean=%7.3f t=%5.2f pf=%-5s wr=%.1f%%  IS n=%-4s mean=%s  OOS n=%-4s mean=%s  -> %s"
              % (key, s.get("n", 0), s.get("mean_net_pct") or 0, s.get("t") or 0,
                 s.get("pf"), (s.get("wr") or 0) * 100,
                 s.get("is", {}).get("n"), s.get("is", {}).get("mean"),
                 s.get("oos", {}).get("n"), s.get("oos", {}).get("mean"), s["verdict"]))

    tr = trades_pc()
    s = stats(tr)
    s["verdict"] = verdict(s)
    s["note"] = "CBOE equity P/C fade on SPY, 5-day hold"
    s["trades"] = tr
    out["H-297 OP-10 put_call_ratio_extreme"] = s
    print("%-42s n=%-4d mean=%7.3f t=%5.2f pf=%-5s wr=%.1f%%  IS n=%-4s mean=%s  OOS n=%-4s mean=%s  -> %s"
          % ("H-297 OP-10 put_call_ratio_extreme", s.get("n", 0), s.get("mean_net_pct") or 0,
             s.get("t") or 0, s.get("pf"), (s.get("wr") or 0) * 100,
             s.get("is", {}).get("n"), s.get("is", {}).get("mean"),
             s.get("oos", {}).get("n"), s.get("oos", {}).get("mean"), s["verdict"]))

    json.dump(out, open(OUT, "w"), indent=1)
    for name, n in update_ledger(out):
        print("ledger %-28s n=%s" % (name, n))
    print("\nwrote", os.path.relpath(OUT, ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
