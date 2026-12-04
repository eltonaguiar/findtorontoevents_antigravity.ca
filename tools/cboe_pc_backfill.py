#!/usr/bin/env python3
"""Extend the CBOE equity put/call ratio past the frozen bulk file.

The published CSVs (equitypc.csv and friends) all stop at 2019-10-04, but the
daily market-statistics page still embeds the day's ratios as JSON when asked for
a specific date. This walks business days from an start date, caches each answer,
and merges everything into reports/cboe_equity_pc_history.csv.

Resume-safe: data/cache/cboe_pc_daily.json is the cache, and a date already in it
is never fetched again.

    python3 tools/cboe_pc_backfill.py --from 2019-10-07
"""
from __future__ import annotations

import argparse
import json
import os
import re
import time
import urllib.request
from datetime import date, timedelta

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, "data", "cache", "cboe_pc_daily.json")
SNAP = os.path.join(ROOT, "reports", "cboe_equity_pc_history.csv")
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/120 Safari/537.36")
URL = "https://www.cboe.com/us/options/market_statistics/daily/?dt=%s"
PAT = re.compile(r'EQUITY PUT/CALL RATIO[^0-9]*([0-9]+\.[0-9]+)', re.I)


def fetch_day(d):
    req = urllib.request.Request(URL % d.isoformat(), headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        html = r.read().decode("utf-8", "ignore")
    # The page escapes the JSON, so the name and value are separated by \":\".
    m = re.search(r'EQUITY PUT/CALL RATIO\\+"?,\\+"value\\+"?:\\+"?([0-9.]+)', html)
    if not m:
        m = PAT.search(html)
    return float(m.group(1)) if m else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="start", default="2019-10-07")
    ap.add_argument("--until", default=None, help="stop date (inclusive), for chunked runs")
    ap.add_argument("--sleep", type=float, default=0.25)
    ap.add_argument("--workers", type=int, default=1,
                    help="parallel requests; each day's page takes ~2.5s serially")
    a = ap.parse_args()

    cache = {}
    if os.path.exists(CACHE):
        try:
            cache = json.load(open(CACHE))
        except Exception:
            cache = {}
    d = date.fromisoformat(a.start)
    end = date.fromisoformat(a.until) if a.until else date.today()
    todo = []
    while d <= end:
        key = d.isoformat()
        if key not in cache and d.weekday() < 5:
            todo.append(d)
        d += timedelta(days=1)
    print("to fetch: %d day(s); %d already cached" % (len(todo), len(cache)), flush=True)
    n_new = fails = 0

    def one(day):
        try:
            return day.isoformat(), fetch_day(day)
        except Exception:
            return day.isoformat(), None

    if a.workers > 1:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=a.workers) as ex:
            for key, v in ex.map(one, todo):
                if v is None:
                    fails += 1
                else:
                    cache[key] = v; n_new += 1
                if n_new and n_new % 100 == 0:
                    print("  %d fetched, at %s" % (n_new, key), flush=True)
                    json.dump(cache, open(CACHE, "w"))
    else:
        for day in todo:
            key, v = one(day)
            if v is None:
                fails += 1
            else:
                cache[key] = v; n_new += 1
            time.sleep(a.sleep)
    json.dump(cache, open(CACHE, "w"))
    print("fetched %d new day(s), %d miss(es), cache %d" % (n_new, fails, len(cache)))

    frames = [pd.DataFrame([{"date": pd.Timestamp(k), "pc_ratio": v}
                            for k, v in cache.items()])]
    if os.path.exists(SNAP):
        frames.append(pd.read_csv(SNAP, parse_dates=["date"]))
    out = (pd.concat(frames).dropna(subset=["pc_ratio"])
           .drop_duplicates("date").sort_values("date"))
    out.to_csv(SNAP, index=False)
    print("wrote %s: %d rows %s..%s" % (os.path.relpath(SNAP, ROOT), len(out),
          out["date"].min().date(), out["date"].max().date()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
