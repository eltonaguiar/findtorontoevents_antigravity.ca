#!/usr/bin/env python3
"""Fetch the two feeds that blocked FX-05, CM-02 and OP-10.

- CFTC Commitments of Traders, legacy futures-only (Socrata `6dca-aqww`), free,
  no key, weekly Tuesday positions published Friday.
- CBOE equity put/call ratio history (`equitypc.csv` + `equitypcarchive.csv`),
  free, daily.

Cache goes to data/cache/ (gitignored); the snapshot that backs the measurement
is written to reports/ so the numbers stay reproducible after the cache is gone.

    python3 tools/cot_pc_fetch.py
"""
from __future__ import annotations

import io
import os
import urllib.parse
import urllib.request

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, "data", "cache")
REPORTS = os.path.join(ROOT, "reports")
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/120 Safari/537.36")

# Contract codes are stable across the market renames CFTC applies (crude became
# "WTI-PHYSICAL" in 2022, natural gas "NAT GAS NYME"); the market *name* is not,
# and querying by name truncated five of these series at the rename.
COT_MARKETS = {
    "099741": ("EURO FX", "EURUSD=X", 1),
    "096742": ("BRITISH POUND", "GBPUSD=X", 1),
    "097741": ("JAPANESE YEN", "USDJPY=X", -1),   # long JPY == short USDJPY
    "232741": ("AUSTRALIAN DOLLAR", "AUDUSD=X", 1),
    "088691": ("GOLD", "GC=F", 1),
    "084691": ("SILVER", "SI=F", 1),
    "067651": ("WTI CRUDE", "CL=F", 1),
    "023651": ("NATURAL GAS", "NG=F", 1),
    "085692": ("COPPER", "HG=F", 1),
}
FIELDS = ("report_date_as_yyyy_mm_dd,noncomm_positions_long_all,"
          "noncomm_positions_short_all,comm_positions_long_all,"
          "comm_positions_short_all,open_interest_all")


def get(url, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def fetch_cot():
    rows = []
    for code, (label, proxy, sign) in COT_MARKETS.items():
        where = urllib.parse.quote("cftc_contract_market_code='%s'" % code)
        url = ("https://publicreporting.cftc.gov/resource/6dca-aqww.json"
               "?$select=%s&$where=%s&$limit=5000&$order=report_date_as_yyyy_mm_dd"
               % (urllib.parse.quote(FIELDS, safe=","), where))
        try:
            d = pd.read_json(io.BytesIO(get(url)))
        except Exception as e:
<<<<<<< HEAD
<<<<<<< HEAD
            print("  CFTC %-52s ERROR %s" % (label[:52], e))
=======
            print("  CFTC %-52s ERROR %s" % (market[:52], e))
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
            print("  CFTC %-52s ERROR %s" % (label[:52], e))
>>>>>>> origin/main
            continue
        if d.empty:
            print("  CFTC %-52s EMPTY" % label); continue
        d = d.rename(columns={"report_date_as_yyyy_mm_dd": "date"})
        for c in ("noncomm_positions_long_all", "noncomm_positions_short_all",
                  "comm_positions_long_all", "comm_positions_short_all",
                  "open_interest_all"):
            d[c] = pd.to_numeric(d[c], errors="coerce")
        d["date"] = pd.to_datetime(d["date"]).dt.normalize()
        d["market"] = label
        d["code"] = code
        d["proxy"] = proxy
        d["sign"] = sign
        rows.append(d[["date", "market", "code", "proxy", "sign",
                       "noncomm_positions_long_all", "noncomm_positions_short_all",
                       "comm_positions_long_all", "comm_positions_short_all",
                       "open_interest_all"]])
        print("  CFTC %-16s %-11s %5d rows %s..%s" % (label[:16], proxy, len(d),
              d["date"].min().date(), d["date"].max().date()))
    if not rows:
        return None
    out = pd.concat(rows).sort_values(["market", "date"])
    p = os.path.join(REPORTS, "cftc_cot_snapshot.csv")
    out.to_csv(p, index=False)
    print("wrote", os.path.relpath(p, ROOT), len(out), "rows")
    return out


def fetch_pc():
    frames = []
    for name in ("equitypcarchive.csv", "equitypc.csv"):
        url = "https://cdn.cboe.com/resources/options/volume_and_call_put_ratios/" + name
        try:
            raw = get(url).decode("utf-8", "ignore")
        except Exception as e:
            print("  CBOE %-22s ERROR %s" % (name, e)); continue
        # Both vintages carry a 2-3 line legal preamble before the real header
        # (archive: "Date,Equity Call Volume,..."; current: "DATE,CALL,PUT,...").
        lines = raw.splitlines()
        start = next((i for i, ln in enumerate(lines)
                      if ln.strip().upper().startswith("DATE")), None)
        if start is None:
            print("  CBOE %-22s no DATE header" % name); continue
        d = pd.read_csv(io.StringIO("\n".join(lines[start:])))
        cols = {c.lower().strip(): c for c in d.columns}
        d = d.rename(columns={cols["date"]: "date"})
        pc = next((cols[c] for c in cols if "ratio" in c or "p/c" in c or "pcr" in c), None)
        if pc is None:
            print("  CBOE %-22s no ratio column: %s" % (name, list(d.columns)[:6])); continue
        d["date"] = pd.to_datetime(d["date"], errors="coerce")
        d["pc_ratio"] = pd.to_numeric(d[pc], errors="coerce")
        d = d.dropna(subset=["date", "pc_ratio"])[["date", "pc_ratio"]]
        frames.append(d)
        print("  CBOE %-22s %5d rows %s..%s" % (name, len(d),
              d["date"].min().date(), d["date"].max().date()))
    if not frames:
        return None
    out = (pd.concat(frames).drop_duplicates("date").sort_values("date"))
    p = os.path.join(REPORTS, "cboe_equity_pc_history.csv")
    out.to_csv(p, index=False)
    print("wrote", os.path.relpath(p, ROOT), len(out), "rows")
    return out


def main():
    os.makedirs(CACHE, exist_ok=True)
    print("CFTC Commitments of Traders (legacy, futures only)")
    fetch_cot()
    print("CBOE equity put/call ratio")
    fetch_pc()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
