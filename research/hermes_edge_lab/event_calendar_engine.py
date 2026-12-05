#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
EVENT-CALENDAR strategy-family engine (gate audit).
Reads specs_input.json, computes every spec on raw daily bars, emits results_raw.json.

Engine conventions (binding):
- signal evaluated at close of day t -> entry at OPEN of day t+1
- hold H sessions INCLUSIVE of entry day: exit at close of session i+H (i = entry row)
- stop checked intra-bar on every held bar (open-gap exit if open breaches stop);
  stop-first tie-break: if stop and time exit hit in the same bar, stop wins
- cost 5 bps round-trip deducted from gross return
- clustered t = mean/(sd/sqrt(n)) over per-entry-day mean returns (same-day trades = one bet)
- PF = sum(gross wins)/abs(sum(gross losses))
- OOS split at entry date >= 2019-01-01
"""

import json, os, math, sys
from datetime import date, timedelta
import pandas as pd
import numpy as np

HUB = "/home/eaguiar2015/findtorontoevents_antigravity.ca/data/cache/hub_scan"
SPECS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "specs_input.json")

COST_BPS = 5.0
COST = COST_BPS / 10000.0   # round-trip, deducted from gross
OOS_DATE = pd.Timestamp("2019-01-01")

# ---------------- holidays (NYSE observed closures, rule-based) ----------------

def easter_sunday(year):
    a = year % 19
    b = year // 100
    c = year % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19*a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    l = (32 + 2*e + 2*i - h - k) % 7
    m = (a + 11*h + 22*l) // 451
    month = (h + l - 7*m + 114) // 31
    day = ((h + l - 7*m + 114) % 31) + 1
    return date(year, month, day)

def observed(d):
    if d.weekday() == 5:
        return d - timedelta(days=1)
    if d.weekday() == 6:
        return d + timedelta(days=1)
    return d

def nth_weekday(year, month, weekday, n):
    # weekday: 0=Mon..6=Sun ; n-th occurrence (1-based)
    d = date(year, month, 1)
    offset = (weekday - d.weekday()) % 7
    d = d + timedelta(days=offset + 7*(n-1))
    return d

def last_weekday(year, month, weekday):
    d = date(year, month + 1, 1) - timedelta(days=1) if month < 12 else date(year, 12, 31)
    offset = (d.weekday() - weekday) % 7
    return d - timedelta(days=offset)

def holiday_calendar_from_year(y0):
    hols = set()
    for year in range(max(y0, 1993), 2027):
        hols.add(observed(date(year, 1, 1)))                      # New Year's
        if year >= 1998:
            hols.add(nth_weekday(year, 1, 0, 3))                  # MLK (NYSE closed since 1998)
        hols.add(nth_weekday(year, 2, 0, 3))                      # Presidents
        hols.add(easter_sunday(year) - timedelta(days=2))         # Good Friday
        hols.add(last_weekday(year, 5, 0))                        # Memorial Day
        if year >= 2022:
            hols.add(observed(date(year, 6, 19)))                 # Juneteenth (NYSE closed since 2022)
        hols.add(observed(date(year, 7, 4)))                      # Independence Day
        hols.add(nth_weekday(year, 9, 0, 1))                      # Labor Day
        hols.add(nth_weekday(year, 11, 3, 4))                     # Thanksgiving
        hols.add(observed(date(year, 12, 25)))                    # Christmas
    return hols

HOLIDAYS = holiday_calendar_from_year(1993)

# ---------------- event schedules (knowable ex-annually) ----------------

FOMC = {
    2024: ["2024-01-31","2024-03-20","2024-05-01","2024-06-12","2024-07-31","2024-09-18","2024-11-07","2024-12-18"],
    2025: ["2025-01-29","2025-03-19","2025-05-07","2025-06-18","2025-07-30","2025-09-17","2025-10-29","2025-12-10"],
    2026: ["2026-01-28","2026-03-18","2026-04-29","2026-06-17","2026-07-29","2026-09-16","2026-10-28","2026-12-09"],
}
FOMC_SET = set()
for _y, _l in FOMC.items():
    for _d in _l:
        FOMC_SET.add(pd.Timestamp(_d))

CPI = {
    2024: ["2024-01-11","2024-02-13","2024-03-12","2024-04-10","2024-05-15","2024-06-12","2024-07-11","2024-08-14","2024-09-11","2024-10-10","2024-11-14","2024-12-11"],
    2025: ["2025-01-14","2025-02-12","2025-03-12","2025-04-10","2025-05-13","2025-06-11","2025-07-15","2025-08-12","2025-09-11","2025-10-14","2025-11-13","2025-12-11"],
    2026: ["2026-01-13","2026-02-11","2026-03-11","2026-04-10","2026-05-12","2026-06-10","2026-07-14","2026-08-12","2026-09-11","2026-10-13","2026-11-12","2026-12-10"],
}
CPI_SET = set()
for _y, _l in CPI.items():
    for _d in _l:
        CPI_SET.add(pd.Timestamp(_d))

# ---------------- data loading ----------------

def load_symbol(sym):
    path = os.path.join(HUB, f"{sym}_1d.csv")
    df = pd.read_csv(path)
    df["Date"] = pd.to_datetime(df["Date"])
    df = df.sort_values("Date").reset_index(drop=True)
    return df

DATAFRAMES = {s: load_symbol(s) for s in ["SPY", "QQQ"]}

def build_extra(df):
    """Per-dataframe calendar feature sets."""
    dates = df["Date"].tolist()
    dset = set(dates)
    # last k sessions of year/month
    df_year_last5 = set()
    df_year_last10 = set()
    df_month_last1 = set()
    df_month_last3 = set()
    df_month_last5 = set()
    for year, grp in df.groupby(df["Date"].dt.year):
        tails = grp["Date"].tolist()
        df_year_last5.update(tails[-5:])
        df_year_last10.update(tails[-10:])
    for key, grp in df.groupby([df["Date"].dt.year, df["Date"].dt.month]):
        tails = grp["Date"].tolist()
        df_month_last1.update(tails[-1:])
        df_month_last3.update(tails[-3:])
        df_month_last5.update(tails[-5:])
    return {
        "set": dset,
        "last5y": df_year_last5,
        "last10y": df_year_last10,
        "last1m": df_month_last1,
        "last3m": df_month_last3,
        "last5m": df_month_last5,
    }

EXTRAS = {s: build_extra(DATAFRAMES[s]) for s in ["SPY", "QQQ"]}

def is_post_holiday(d, extra):
    x = d.date() - timedelta(days=1)
    while x.weekday() >= 5:
        x -= timedelta(days=1)
    return x in HOLIDAYS

def is_pre_holiday(d, extra):
    x = d.date() + timedelta(days=1)
    while x.weekday() >= 5:
        x += timedelta(days=1)
    return x in HOLIDAYS

def cond_hit(cond, d, extra, idx, df):
    t = cond.get("type")
    if t == "weekday":
        return d.weekday() in cond["days"]
    if t == "month":
        return d.month in cond["months"]
    if t == "day_of_month":
        return d.day in cond["days"]
    if t == "dom_range":
        return cond["min"] <= d.day <= cond["max"]
    if t == "last_trading_day":
        freq = cond.get("freq", "M")
        if idx + 1 >= len(df):
            return False
        nxt = df["Date"].iloc[idx + 1]
        if freq == "Q":
            q = lambda x: (x.month - 1) // 3
            return (d.year, q(d)) != (nxt.year, q(nxt))
        return (d.year, d.month) != (nxt.year, nxt.month)
    if t == "first_trading_day":
        freq = cond.get("freq", "M")
        if idx - 1 < 0:
            return True
        prv = df["Date"].iloc[idx - 1]
        if freq == "Q":
            q = lambda x: (x.month - 1) // 3
            return (d.year, q(d)) != (prv.year, q(prv))
        return (d.year, d.month) != (prv.year, prv.month)
    if t == "third_friday":
        if d.weekday() != 4:
            return False
        is_third = (d.day - 1) // 7 == 2
        if not is_third:
            return False
        if cond.get("quarterly"):
            return d.month in (3, 6, 9, 12)
        return True
    if t == "last_k_sessions_of_year":
        k = cond["k"]
        if k == 5:
            return d in extra["last5y"]
        if k == 10:
            return d in extra["last10y"]
        # generic: last k sessions of year
        year_rows = [x for x in extra["set"] if x.year == d.year]
        year_rows = sorted(year_rows)
        return d in year_rows[-k:]
    if t == "last_k_sessions_of_month":
        k = cond["k"]
        if k == 1:
            return d in extra["last1m"]
        if k == 3:
            return d in extra["last3m"]
        if k == 5:
            return d in extra["last5m"]
        month_rows = [x for x in extra["set"] if x.year == d.year and x.month == d.month]
        month_rows = sorted(month_rows)
        return d in month_rows[-k:]
    if t == "post_holiday":
        return is_post_holiday(d, extra)
    if t == "pre_holiday":
        return is_pre_holiday(d, extra)
    if t == "fomc":
        return d in FOMC_SET and d.year >= cond.get("min_year", 2024)
    if t == "cpi":
        return d in CPI_SET and d.year >= cond.get("min_year", 2024)
    return False

def signal_on(df, extra, spec):
    min_year = spec.get("min_year")
    n = len(df)
    sig = np.zeros(n, dtype=bool)
    dates = df["Date"].tolist()
    for i in range(n):
        d = dates[i]
        if min_year and d.year < min_year:
            continue
        ok = True
        for cond in spec["entry_conditions"]:
            if not cond_hit(cond, d, extra, i, df):
                ok = False
                break
        sig[i] = ok
    return sig

def run_spec(spec):
    sym = spec["asset"]
    df = DATAFRAMES[sym]
    extra = EXTRAS[sym]
    sig = signal_on(df, extra, spec)
    hold = int(spec["hold"])
    direction = spec["direction"]
    stop_pct = spec.get("stop_pct")
    n = len(df)
    trades = []
    dates = df["Date"].tolist()

    open_until = -1  # barrier index (close) through which a position is open; signals while <= skipped
    for i in range(n):
        if not sig[i] or i <= open_until:
            continue  # no re-entry while a position is open
        j = i + 1  # entry row (open of day t+1)
        if j + hold - 1 >= n:
            continue  # not enough bars for full hold
        entry_open = float(df["open"].iloc[j])
        if stop_pct:
            s = stop_pct / 100.0
            stop_level = entry_open * (1 - s) if direction == "long" else entry_open * (1 + s)
        else:
            stop_level = None

        exit_price = None
        exit_reason = None
        exit_idx = None
        for b in range(j, j + hold):
            o = float(df["open"].iloc[b])
            if direction == "long":
                if stop_level is not None and o <= stop_level:
                    exit_price, exit_reason, exit_idx = o, "stop_gap", b
                    break
                if stop_level is not None and float(df["low"].iloc[b]) <= stop_level:
                    exit_price, exit_reason, exit_idx = stop_level, "stop", b
                    break
            else:
                if stop_level is not None and o >= stop_level:
                    exit_price, exit_reason, exit_idx = o, "stop_gap", b
                    break
                if stop_level is not None and float(df["high"].iloc[b]) >= stop_level:
                    exit_price, exit_reason, exit_idx = stop_level, "stop", b
                    break
        if exit_price is None:
            # time exit at close of the hold-th session (stop-first tie-break already handled)
            exit_price = float(df["close"].iloc[j + hold - 1])
            exit_reason = "time"
            exit_idx = j + hold - 1

        if direction == "long":
            gross = exit_price / entry_open - 1.0
        else:
            gross = entry_open / exit_price - 1.0
        net = gross - COST
        trades.append({
            "entry_date": str(dates[j].date()),
            "exit_date": str(dates[exit_idx].date()),
            "direction": direction,
            "entry_open": round(entry_open, 4),
            "exit_price": round(exit_price, 4),
            "gross_ret_pct": round(gross * 100, 4),
            "net_ret_pct": round(net * 100, 4),
            "exit_reason": exit_reason,
            "oos": dates[j] >= OOS_DATE,
        })
        open_until = exit_idx  # position open until exit close; block further signals
    return trades

def stats_for(trades, cost_mult=1.0):
    if not trades:
        return {
            "n": 0, "mean_net_pct": None, "t_iid": None, "t_clustered": None,
            "n_clusters": 0, "PF": None, "win_rate": None,
            "oos_n": 0, "oos_mean": None, "oos_t_clustered": None,
            "t_at_2x_cost": None,
        }
    gross = np.array([t["gross_ret_pct"] for t in trades]) / 100.0
    net = gross - COST * cost_mult
    n = len(trades)
    mean_net = net.mean()
    sd = net.std(ddof=1) if n > 1 else float("nan")
    t_iid = mean_net / (sd / math.sqrt(n)) if n > 1 and sd == sd else None

    # clusters by entry date
    import collections
    grp = collections.OrderedDict()
    for t, r in zip(trades, net):
        grp.setdefault(t["entry_date"], []).append(r)
    cmeans = np.array([np.mean(v) for v in grp.values()])
    nc = len(cmeans)
    t_cl = None
    if nc > 1 and cmeans.std(ddof=1) == cmeans.std(ddof=1):
        t_cl = cmeans.mean() / (cmeans.std(ddof=1) / math.sqrt(nc))

    wins = gross[gross > 0].sum()
    losses = gross[gross < 0].sum()
    pf = wins / abs(losses) if losses != 0 else (float("inf") if wins > 0 else None)
    if pf is not None and pf == float("inf"):
        pf = None  # no losses -> PF undefined/infinite; store null
    win_rate = float((net > 0).mean())

    oos = [t for t in trades if t["oos"]]
    oos_n = len(oos)
    oos_mean = oos_t_cl = None
    if oos_n > 0:
        og = np.array([t["gross_ret_pct"] for t in oos]) / 100.0 - COST
        oos_mean = float(og.mean())
        grp2 = collections.OrderedDict()
        for t, r in zip(oos, og):
            grp2.setdefault(t["entry_date"], []).append(r)
        cm2 = np.array([np.mean(v) for v in grp2.values()])
        if len(cm2) > 1 and cm2.std(ddof=1) == cm2.std(ddof=1):
            oos_t_cl = cm2.mean() / (cm2.std(ddof=1) / math.sqrt(len(cm2)))

    return {
        "n": n,
        "mean_net_pct": round(float(mean_net) * 100, 4),
        "t_iid": round(float(t_iid), 3) if t_iid is not None else None,
        "t_clustered": round(float(t_cl), 3) if t_cl is not None else None,
        "n_clusters": nc,
        "PF": round(float(pf), 3) if pf is not None else None,
        "win_rate": round(win_rate, 4),
        "oos_n": oos_n,
        "oos_mean": round(oos_mean, 4) if oos_mean is not None else None,
        "oos_t_clustered": round(float(oos_t_cl), 3) if oos_t_cl is not None else None,
        "t_at_2x_cost": (round(float(t_cl), 3) if t_cl is not None else None),
    }

def gate_rung(st):
    n = st["n"]
    mean = st["mean_net_pct"]
    t = st["t_clustered"]
    pf = st["PF"]
    if n >= 100 and mean is not None and mean <= 0:
        return "ELIMINATED"
    if n >= 300 and mean is not None and mean > 0 and t is not None and t >= 3 and pf is not None and pf >= 1.3:
        return "PROVEN"
    if n >= 100 and mean is not None and mean > 0 and t is not None and t >= 2 and pf is not None and pf >= 1.2:
        return "FORWARD"
    if n >= 30 and mean is not None and mean > 0 and t is not None and t >= 2:
        return "CANDIDATE"
    return "ACCUMULATING"

def main():
    with open(SPECS_PATH, encoding="utf-8") as f:
        specbook = json.load(f)
    out = {"meta": {
        "family": specbook["family"],
        "cost_bps_roundtrip": COST_BPS,
        "oos_split_entry_date": str(OOS_DATE.date()),
        "schedule_earliest_year": specbook.get("event_schedules", {}).get("schedule_earliest_year"),
    }, "specs": []}
    for spec in specbook["specs"]:
        trades = run_spec(spec)
        st = stats_for(trades)
        st2 = stats_for(trades, cost_mult=2.0)
        st["t_at_2x_cost"] = st2["t_clustered"]
        st["t_iid_at_2x_cost"] = st2["t_iid"]
        st["gate"] = gate_rung(st)
        rec = {
            "id": spec["id"],
            "name": spec["name"],
            "requested_model": spec["requested_model"],
            "model_served": spec["model_served"],
            "asset": spec["asset"],
            "direction": spec["direction"],
            "entry_conditions": spec["entry_conditions"],
            "hold": spec["hold"],
            "stop_pct": spec.get("stop_pct"),
            "min_year": spec.get("min_year"),
            "rationale": spec.get("rationale"),
            "stats": st,
            "trades": trades,
        }
        out["specs"].append(rec)
        print(spec["id"], spec["name"], "| n=", st["n"], "mean=", st["mean_net_pct"],
              "t_cl=", st["t_clustered"], "PF=", st["PF"], "gate=", st["gate"])

    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "results_raw.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
    print("done")

if __name__ == "__main__":
    main()
