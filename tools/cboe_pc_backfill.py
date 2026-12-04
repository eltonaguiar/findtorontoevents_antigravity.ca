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
    ap.add_argument("--sleep", type=float, default=0.25)
    a = ap.parse_args()

    cache = {}
    if os.path.exists(CACHE):
        try:
            cache = json.load(open(CACHE))
        except Exception:
            cache = {}
    d = date.fromisoformat(a.start)
    end = date.today()
    n_new = fails = 0
    while d <= end:
        key = d.isoformat()
        if key in cache:
            d += timedelta(days=1); continue
        if d.weekday() < 5:                      # weekends have no report
            try:
                v = fetch_day(d)
            except Exception:
                v = None
            if v is None:
                fails += 1
                if fails % 50 == 0:
                    print("  %d misses so far (last %s)" % (fails, key), flush=True)
            else:
                cache[key] = v
                n_new += 1
                if n_new % 100 == 0:
                    print("  %d days fetched, at %s" % (n_new, key), flush=True)
                    json.dump(cache, open(CACHE, "w"))
        d += timedelta(days=1)
        time.sleep(a.sleep)
    json.dump(cache, open(CACHE, "w"))
    print("fetched %d new day(s), %d miss(es), cache %d" % (n_new, fails, len(cache)))

    rows = [{"date": pd.Timestamp(k), "pc_ratio": v} for k, v in cache.items()]
    if os.path.exists(SNAP):
        have = pd.read_csv(SNAP, parse_dates=["date"])
        rows.append(have)
    out = (pd.concat([pd.DataFrame(rows)]).drop_duplicates("date")
           .sort_values("date"))
    out.to_csv(SNAP, index=False)
    print("wrote %s: %d rows %s..%s" % (os.path.relpath(SNAP, ROOT), len(out),
          out["date"].min().date(), out["date"].max().date()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
