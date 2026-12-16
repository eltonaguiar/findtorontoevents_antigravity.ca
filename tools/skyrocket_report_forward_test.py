#!/usr/bin/env python3
"""Forward-test the Sheet-3 "skyrocket" report against its own published universe.

The tab `Copy of skyrocket in 24 hours_AUGMENT` is a prose report generated on
2025-04-26 that names 69 stocks which "passed all screening criteria":
price under $4, RS rating >= 80, liquidity, positive revenue growth,
institutional accumulation. Each name carries its price, RS rating, 1w/1m/3m/
6m/1y performance, RSI, and the analyst target price with upside potential.

That is a published, falsifiable claim list with a date and an entry price, so it
can be marked forward. This tool does exactly that, and then asks the two
questions the report implicitly answers:
    * did the universe beat a broad small-cap benchmark (IWM) and SPY?
    * inside the universe, did the report's own ranking signals (RS rating,
      claimed upside potential) predict the cross-section of returns?

Delisted / un-fetchable names are COUNTED, not dropped: for a sub-$4 screen the
names that vanish are part of the result, and silently removing them is how this
kind of screen looks profitable on paper.

Usage: python3 tools/skyrocket_report_forward_test.py [--json out.json]
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import math
import re
import statistics as st
import time
import urllib.parse
import urllib.request

SHEET_ID = "1bWANjyQeU6srKRZO0fWNFTItd_gR3kbdjsycToaJXKo"
TAB = "Copy of skyrocket in 24 hours_AUGMENT"
BENCH = ["SPY", "IWM"]

HEAD_RE = re.compile(r"^([A-Z][A-Z0-9.\-]{0,6}):\s+(.+)$")
FIELD_RE = re.compile(r"^([A-Za-z0-9 &/().\-]+):\s+(-?\$?[\d,.\-]+%?|\S.*)$")


def fetch_tab(sheet_id: str = SHEET_ID, tab: str = TAB) -> list[str]:
    q = urllib.parse.urlencode({"tqx": "out:csv", "sheet": tab, "_": str(time.time_ns())})
    url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/gviz/tq?{q}"
    txt = urllib.request.urlopen(url, timeout=60).read().decode("utf-8", "replace")
    rows = list(csv.reader(io.StringIO(txt)))
    return [r[0].strip() for r in rows if r]


def num(s: str) -> float | None:
    if not isinstance(s, str):
        return None
    t = s.replace("$", "").replace(",", "").replace("%", "").strip()
    try:
        return float(t)
    except Exception:
        return None


def parse(lines: list[str]) -> tuple[str | None, list[dict]]:
    generated = None
    for s in lines[:12]:
        m = re.search(r"Generated on (\d{4}-\d{2}-\d{2})", s)
        if m:
            generated = m.group(1)
            break
    recs, cur = [], None
    for s in lines:
        h = HEAD_RE.match(s)
        if h and "http" not in s:
            if cur:
                recs.append(cur)
            cur = {"sym": h.group(1), "company": h.group(2).strip(), "raw": {}}
            continue
        if cur is None:
            continue
        # a bare dollar amount right after the header is the price
        if re.fullmatch(r"\$[\d,.]+", s) and "price" not in cur:
            cur["price"] = num(s)
            continue
        f = FIELD_RE.match(s)
        if f:
            cur["raw"][f.group(1).strip()] = f.group(2).strip()
    if cur:
        recs.append(cur)

    for r in recs:
        raw = r["raw"]
        r["rs_rating"] = num(raw.get("RS Rating", ""))
        r["target_price"] = num(raw.get("Target Price", ""))
        r["claimed_upside_pct"] = num(raw.get("Upside Potential", ""))
        r["rsi"] = num(raw.get("RSI (14-day)", ""))
        r["rev_growth_pct"] = num(raw.get("Revenue Growth", ""))
        r["mcap"] = num(raw.get("Market Cap", ""))
        r.setdefault("price", None)
    return generated, recs


def spearman(xs: list[float], ys: list[float]) -> float:
    def rank(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        rk = [0.0] * len(v)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
                j += 1
            avg = (i + j) / 2 + 1
            for k in range(i, j + 1):
                rk[order[k]] = avg
            i = j + 1
        return rk
    rx, ry = rank(xs), rank(ys)
    n = len(xs)
    mx, my = sum(rx) / n, sum(ry) / n
    num_ = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    return num_ / den if den else float("nan")


def tstat(rho: float, n: int) -> float:
    if not n > 2 or rho != rho or abs(rho) >= 1:
        return float("nan")
    return rho * math.sqrt((n - 2) / (1 - rho * rho))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default="")
    args = ap.parse_args()

    lines = fetch_tab()
    generated, recs = parse(lines)
    with_price = [r for r in recs if r.get("price")]
    print(f"report generated {generated}; {len(recs)} named stocks, "
          f"{len(with_price)} with a parseable price")
    assert generated, "could not find the report generation date"

    import yfinance as yf
    syms = sorted({r["sym"] for r in with_price})
    data = yf.download(tickers=" ".join(syms + BENCH), start="2025-04-20",
                       progress=False, auto_adjust=True, group_by="ticker",
                       threads=True)
    closes = {}
    for s in syms + BENCH:
        try:
            ser = data[s]["Close"].dropna()
        except Exception:
            continue
        if len(ser):
            closes[s] = ser

    marked, missing = [], []
    for r in with_price:
        ser = closes.get(r["sym"])
        if ser is None or not len(ser):
            missing.append(r["sym"])
            continue
        last = float(ser.iloc[-1])
        marked.append({**r, "last": last,
                       "fwd_pct": round((last / r["price"] - 1) * 100, 2)})

    last_date = str(next(iter(closes.values())).index[-1].date()) if closes else "?"
    bench = {}
    for b in BENCH:
        ser = closes.get(b)
        if ser is not None and len(ser):
            bench[b] = round((float(ser.iloc[-1]) / float(ser.iloc[0]) - 1) * 100, 2)

    fwd = [m["fwd_pct"] for m in marked]
    n = len(fwd)
    wins = sum(1 for x in fwd if x > 0)
    beats = [x for x in fwd if x > bench.get("IWM", float("inf"))]
    print(f"marked {n} / {len(with_price)} names at {last_date} "
          f"({len(missing)} un-fetchable = {len(missing)/max(1,len(with_price))*100:.0f}%)")
    print(f"benchmarks over the same window: " +
          ", ".join(f"{k} {v:+.1f}%" for k, v in bench.items()))

    summary = {
        "report_generated": generated,
        "n_named": len(recs), "n_with_price": len(with_price),
        "n_marked": n, "n_missing": len(missing), "missing": missing,
        "last_mark_date": last_date, "benchmarks_pct": bench,
        "universe": {
            "mean_fwd_pct": round(st.mean(fwd), 2),
            "median_fwd_pct": round(st.median(fwd), 2),
            "share_positive": round(wins / n, 3),
            "share_beating_IWM": round(len(beats) / n, 3) if "IWM" in bench else None,
            "p10": round(sorted(fwd)[int(0.10 * n)], 2),
            "p90": round(sorted(fwd)[int(0.90 * n)], 2),
            "best": round(max(fwd), 2), "worst": round(min(fwd), 2),
        },
    }

    print(f"\nuniverse forward return ({last_date}):")
    u = summary["universe"]
    print(f"  mean {u['mean_fwd_pct']:+.1f}%  median {u['median_fwd_pct']:+.1f}%  "
          f"share>0 {u['share_positive']*100:.0f}%  "
          f"p10 {u['p10']:+.1f}%  p90 {u['p90']:+.1f}%")
    print(f"  share beating IWM: {(u['share_beating_IWM'] or 0)*100:.0f}%")

    # do the report's own ranking signals work inside its universe?
    sig = {}
    for name, key in (("rs_rating", "rs_rating"),
                      ("claimed_upside_pct", "claimed_upside_pct"),
                      ("rsi", "rsi"),
                      ("rev_growth_pct", "rev_growth_pct")):
        pairs = [(m[key], m["fwd_pct"]) for m in marked
                 if isinstance(m.get(key), (int, float))]
        if len(pairs) >= 8:
            rho = spearman([p[0] for p in pairs], [p[1] for p in pairs])
            sig[name] = {"n": len(pairs), "spearman": round(rho, 3),
                         "t": round(tstat(rho, len(pairs)), 2)}
            print(f"  Spearman({name}, fwd) = {rho:+.3f}  "
                  f"(t={tstat(rho, len(pairs)):+.2f}, n={len(pairs)})")
    summary["signal_tests"] = sig
    summary["rows"] = marked

    if args.json:
        json.dump(summary, open(args.json, "w"), indent=1)
        print("wrote", args.json)


if __name__ == "__main__":
    main()
