#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
OOS-hunt FIX PASS — commodity/bond/futures/options cluster.
Leaf subagent, 2026-12-05. PAPER-ONLY. Writes ONLY to this output dir.

Reproducible evidence for structural-fix attempts:
  FU-08 event_drift  -> FOMC-window drift decomposition (hike-pricing leg dropped:
                         not free data). FUTURES floor 30 bps RT.
  FU-01 overnight_intraday_split -> overnight-only leg decomposition on ES=F.
  BD-02 curve_steepener -> faithful 2s10s<50bp + Fed-cutting rule on FRED
                         DGS2/DGS10/DFF with TLT duration leg. BOND floor 30 bps.

Data: cached ooshunt bars (read-only) + freshly fetched FRED series cached under
cache_fix/ (new dir in this output dir, never in the repo).
"""
import os, sys, csv, io, json, math, urllib.request, datetime
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE_FIX = os.path.join(HERE, "cache_fix")
os.makedirs(CACHE_FIX, exist_ok=True)

REPO = r"C:/Users/zerou/fte_repo"
ENGINE = os.path.join(REPO, "tools", "hermes_oos_hunt")
sys.path.insert(0, ENGINE)
from engine import load, Trade, summarize  # noqa: E402

OOS_START = pd.Timestamp("2019-01-01")
COST_BPS = {"FUTURES": 30, "BOND": 30, "COMMODITY": 30}
NET_EDGE_MIN = 0.45  # 1.5x 30bps floor

# ---------------------------------------------------------------- FRED fetch
def fred_csv(series_id, start="1995-01-01", end="2026-12-05"):
    """Public fredgraph.csv endpoint (no key). Caches under cache_fix."""
    out = os.path.join(CACHE_FIX, f"{series_id}.csv")
    if os.path.exists(out):
        return out
    url = (f"https://fred.stlouisfed.org/graph/fredgraph.csv"
           f"?id={series_id}&cosd={start}&coed={end}")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        text = r.read().decode("utf-8", "replace")
    rows = list(csv.reader(io.StringIO(text)))
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerows(rows)
    return out

def load_fred(series_id):
    p = fred_csv(series_id)
    df = pd.read_csv(p)
    df.columns = [str(c).strip().lower() for c in df.columns]
    datecol = [c for c in df.columns if c in ("date", "observation_date")][0]
    valcol = [c for c in df.columns if c not in (datecol,)][0]
    df = df.rename(columns={datecol: "Date", valcol: "value"})
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df = df.dropna(subset=["Date", "value"]).set_index("Date").sort_index()
    return df["value"]

# ---------------------------------------------------------------- FOMC calendar
# Statement dates (2nd day of each scheduled FOMC meeting), Federal Reserve
# published calendar (federalreserve.gov/monetarypolicy/fomccalendars.htm).
FOMC_STATEMENTS = [
    "2015-01-28","2015-03-18","2015-04-29","2015-06-17","2015-07-29","2015-09-17",
    "2015-10-28","2015-12-16",
    "2016-01-27","2016-03-16","2016-04-27","2016-06-15","2016-07-27","2016-09-21",
    "2016-11-02","2016-12-14",
    "2017-02-01","2017-03-15","2017-05-03","2017-06-14","2017-07-26","2017-09-20",
    "2017-11-01","2017-12-13",
    "2018-01-31","2018-03-21","2018-05-02","2018-06-13","2018-08-01","2018-09-26",
    "2018-11-08","2018-12-19",
    "2019-01-30","2019-03-20","2019-05-01","2019-06-19","2019-07-31","2019-09-18",
    "2019-10-30","2019-12-11",
    "2020-01-29","2020-03-03","2020-03-15","2020-04-29","2020-06-10","2020-07-29",
    "2020-09-16","2020-11-05","2020-12-16",
    "2021-01-27","2021-03-17","2021-04-28","2021-06-16","2021-07-28","2021-09-22",
    "2021-11-03","2021-12-15",
    "2022-01-26","2022-03-16","2022-05-04","2022-06-15","2022-07-27","2022-09-21",
    "2022-11-02","2022-12-14",
    "2023-02-01","2023-03-22","2023-05-03","2023-06-14","2023-07-26","2023-09-20",
    "2023-11-01","2023-12-13",
    "2024-01-31","2024-03-20","2024-05-01","2024-06-12","2024-07-31","2024-09-18",
    "2024-11-07","2024-12-18",
    "2025-01-29","2025-03-19","2025-05-07","2025-06-18","2025-07-30","2025-09-17",
    "2025-10-29","2025-12-10",
    "2026-01-28","2026-03-18","2026-04-29","2026-06-17","2026-07-29","2026-09-16",
    "2026-10-28",
]
FOMC_STATEMENTS = [pd.Timestamp(d) for d in FOMC_STATEMENTS]

# ---------------------------------------------------------------- gate battery
def battery(trades, cls):
    """Return dict of gate results + stats per the output schema."""
    s = summarize(trades)
    if s is None:
        return None
    nets = np.array([t.net_pct for t in trades])
    gross = np.array([t.gross_pct for t in trades])
    n = len(nets)
    k = max(1, round(n * 0.05))
    tail = float(np.sort(nets)[: n - k].mean()) if n - k > 0 else float(nets.mean())
    is_t = [t for t in trades if t.entry_dt < OOS_START]
    oos_t = [t for t in trades if t.entry_dt >= OOS_START]
    mean_net = float(nets.mean())
    std = float(nets.std(ddof=1)) if n > 1 else 0.0
    tstat = mean_net / (std / math.sqrt(n)) if std > 0 else 0.0
    wins = gross[gross > 0].sum(); losses = -gross[gross < 0].sum()
    pf = float(wins / losses) if losses > 0 else float("inf")
    wr = float((gross > 0).mean() * 100)
    m3 = float(((nets - mean_net) ** 3).mean())
    m2 = float(((nets - mean_net) ** 2).mean())
    skew = m3 / (m2 ** 1.5) if m2 > 0 else 0.0
    oos_n = len(oos_t)
    if oos_t:
        onn = np.array([t.net_pct for t in oos_t])
        om = onn.mean(); os_ = onn.std(ddof=1) if len(onn) > 1 else 0.0
        oos_tstat = om / (os_ / math.sqrt(len(onn))) if os_ > 0 else 0.0
        og = np.array([t.gross_pct for t in oos_t])
        ow = og[og > 0].sum(); ol = -og[og < 0].sum()
        oos_pf = float(ow / ol) if ol > 0 else float("inf")
    else:
        oos_tstat = oos_pf = 0.0
    gates = {
        "net_edge": mean_net >= NET_EDGE_MIN,
        "tail": tail > 0,
        "is_coverage": len(is_t) >= 30,
        "wr_skew": wr >= 50 or abs(skew) < 2,
        "oos_n": oos_n >= 30,
    }
    return {
        "n": n, "mean_net": round(mean_net, 4), "t": round(tstat, 3),
        "pf": round(pf, 3), "wr": round(wr, 1), "skew": round(skew, 2),
        "tail_after_drop_top5": round(tail, 4),
        "is_n": len(is_t), "oos_n": oos_n, "oos_t": round(oos_tstat, 3),
        "oos_pf": round(oos_pf, 3),
        "gates": gates, "all_pass": all(gates.values()),
    }

def save_evidence(rid, trades):
    out = os.path.join(HERE, f"evidence_{rid}.jsonl")
    with open(out, "w", encoding="utf-8") as f:
        for t in trades:
            f.write(json.dumps({
                "rule": rid, "symbol": t.symbol, "side": t.side,
                "entry_bar_date": str(t.entry_dt.date()),
                "exit_bar_date": str(t.exit_dt.date()),
                "entry_px": round(t.entry_px, 4), "exit_px": round(t.exit_px, 4),
                "gross_pct": round(t.gross_pct, 4), "net_pct": round(t.net_pct, 4),
                "cost_bps_rt": 30, "hold_days": t.hold_days,
            }) + "\n")
    return out

# ---------------------------------------------------------------- FU-08 FOMC drift
def fu08_fomc_drift(df, stmts, exit_after=3, name="FU-08"):
    """Long ES from open of first trading day before statement to close of the
    exit_after-th trading day after the statement. One position at a time.
    Hike-pricing leg dropped (not free) -> structural decomposition."""
    idx = df.index
    trades = []
    for st in stmts:
        before = idx[idx < st]
        if len(before) == 0:
            continue
        entry_dt = before[-1]
        after = idx[idx > st]
        if len(after) < exit_after:
            continue
        exit_dt = after[exit_after - 1]
        e = df.loc[entry_dt, "Open"]
        x = df.loc[exit_dt, "Close"]
        trades.append(Trade("ES=F", "LONG", entry_dt, exit_dt, e, x, COST_BPS["FUTURES"], name))
    return trades

# ---------------------------------------------------------------- FU-01 overnight leg
def fu01_overnight_leg(df):
    """Long ES=F from close to next open (overnight leg only)."""
    trades = []
    dates = df.index
    for i in range(1, len(df)):
        e = df.iloc[i - 1]["Close"]; x = df.iloc[i]["Open"]
        trades.append(Trade("ES=F", "LONG", dates[i - 1], dates[i], e, x,
                            COST_BPS["FUTURES"], "FU-01-overnight"))
    return trades

# ---------------------------------------------------------------- BD-02 faithful steepener
def bd02_steepener(tlt, dgs2, dgs10, dff):
    """Steepener when 2s10s < 50bp AND Fed cutting (DFF 3m change < 0); long TLT
    next open; exit when 2s10s > 100bp or after 60 trading days."""
    spread = dgs10 - dgs2          # 2s10s in bp where positive = steep
    dff3 = dff.pct_change(63)      # 3-month change
    sig = (spread < 0.50) & (dff3 < 0)
    # align on TLT index
    sig = sig.reindex(tlt.index).fillna(False)
    trades = []; open_pos = False
    dates = tlt.index
    for i in range(1, len(tlt)):
        if not open_pos and bool(sig.iloc[i - 1]):
            entry_dt = dates[i]; e = tlt.iloc[i]["Open"]; open_pos = True
            entry_i = i
        elif open_pos:
            exit_cond = bool(spread.reindex(tlt.index).iloc[i] > 1.00) if i < len(tlt) else False
            if exit_cond or (i - entry_i) >= 60:
                exit_dt = dates[i]; x = tlt.iloc[i]["Open"]
                trades.append(Trade("TLT", "LONG", entry_dt, exit_dt, e, x,
                                    COST_BPS["BOND"], "BD-02-faithful"))
                open_pos = False
    return trades

# ---------------------------------------------------------------- main
if __name__ == "__main__":
    results = {}
    # FU-08
    es = load("FUTURES", "ES=F")
    for n_after in (3, 1):
        tr = fu08_fomc_drift(es, FOMC_STATEMENTS, exit_after=n_after)
        b = battery(tr, "FUTURES")
        ev = save_evidence(f"FU-08_fomc_drift_T{'-1'}T+{n_after}", tr)
        results[f"FU-08_fomc_drift_T-1_T+{n_after}"] = {"battery": b, "evidence": ev,
                                                        "variants": 2}
    # FU-01 overnight leg
    tr = fu01_overnight_leg(es)
    b = battery(tr, "FUTURES")
    ev = save_evidence("FU-01_overnight_leg", tr)
    results["FU-01_overnight_leg"] = {"battery": b, "evidence": ev, "variants": 1}
    # BD-02 faithful
    tlt = load("BOND", "TLT")
    dgs2 = load_fred("DGS2"); dgs10 = load_fred("DGS10"); dff = load_fred("DFF")
    tr = bd02_steepener(tlt, dgs2, dgs10, dff)
    b = battery(tr, "BOND")
    ev = save_evidence("BD-02_faithful_steepener", tr)
    results["BD-02_faithful_steepener"] = {"battery": b, "evidence": ev, "variants": 1}
    with open(os.path.join(HERE, "fix_attempts_results.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, default=str)
    for k, v in results.items():
        bb = v["battery"]
        print(k, "| all_pass=", bb["all_pass"], "| n=", bb["n"], "mean=", bb["mean_net"],
              "t=", bb["t"], "pf=", bb["pf"], "oos_n=", bb["oos_n"], "oos_t=", bb["oos_t"],
              "is_n=", bb["is_n"], "| gates=", bb["gates"])
