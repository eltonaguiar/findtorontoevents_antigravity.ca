#!/usr/bin/env python3
"""Does the Sheet-3 screener score predict forward returns? (out-of-sample test)

Sheet 3 ("EltonsStockspikereplicator etc") contains three dated vintage screens
produced by an RSI/MA-ratio/momentum composite scorer:

    dummy2_april262025backup  2025-04-26
    dummy2june42025           2025-04-28
    dummy2                    2025-06-04

Each row carries Symbol, Date, Verdict (Strong Buy..Strong Sell), a 0-1
Composite Score, and the price on the vintage date. That is exactly the input a
forward test needs: a frozen cross-section plus a later date to mark it at.

Test
  forward return = adjusted close(today) / price_at_vintage - 1
  * Spearman rank correlation between Composite Score and forward return
  * mean forward return by verdict bucket
  * long-short = mean(Buy,Strong Buy) - mean(Sell,Strong Sell)
  * delisted / un-fetchable tickers are counted, not silently dropped, because
    dropping them is how penny-screen backtests lie

This is a single-vintage, small-n test (~100 names, one 19-month window). It can
falsify an edge claim; it cannot establish one. Reported as such.

Usage: python3 tools/sheet3_vintage_forward_test.py [--json out.json]
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import statistics as st

SHEET3 = "/tmp/opencode/sheet3"          # populated by the sheet review dump
VINTAGES = [("dummy2_april262025backup.csv", "2025-04-26"),
            ("dummy2june42025.csv", "2025-04-28"),
            ("dummy2.csv", "2025-06-04")]
VERDICTS = {"Strong Buy", "Buy", "Hold", "Sell", "Strong Sell"}


def load_vintage(fn: str, want_date: str) -> list[dict]:
    path = os.path.join(SHEET3, fn)
    rows = list(csv.reader(open(path)))
    out = []
    for r in rows[1:]:
        if len(r) < 11:
            continue
        sym, date, verdict = r[0].strip(), r[1].strip(), r[2].strip()
        if not sym or date != want_date or verdict not in VERDICTS:
            continue
        try:
            score = float(r[3])
        except Exception:
            continue
        try:
            price = float(r[10].replace("$", "").replace(",", ""))
        except Exception:
            continue
        if price <= 0:
            continue
        out.append({"sym": sym, "date": date, "verdict": verdict,
                    "score": score, "price": price})
    return out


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
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    return num / den if den else 0.0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default="")
    args = ap.parse_args()

    import yfinance as yf

    recs = []
    for fn, d in VINTAGES:
        v = load_vintage(fn, d)
        print(f"{fn} @ {d}: {len(v)} clean rows")
        recs += v
    syms = sorted({r["sym"] for r in recs})
    print(f"total rows {len(recs)}, unique tickers {len(syms)}")

    data = yf.download(tickers=" ".join(syms), start="2025-04-20", progress=False,
                       auto_adjust=True, group_by="ticker", threads=True)
    close = {}
    for s in syms:
        try:
            ser = data[s]["Close"].dropna()
        except Exception:
            continue
        if len(ser):
            close[s] = ser

    rows, missing = [], []
    for r in recs:
        ser = close.get(r["sym"])
        if ser is None or len(ser) == 0:
            missing.append(r["sym"])
            continue
        last = float(ser.iloc[-1])
        rows.append({**r, "last": last, "fwd_ret_pct": round((last / r["price"] - 1) * 100, 2),
                     "last_date": str(ser.index[-1].date())})

    print(f"marked {len(rows)} rows, {len(missing)} un-fetchable "
          f"({len(missing)/max(1,len(recs))*100:.0f}% coverage gap)")

    scores = [r["score"] for r in rows]
    rets = [r["fwd_ret_pct"] for r in rows]
    rho = spearman(scores, rets)
    n = len(rows)
    t = rho * math.sqrt(max(n - 2, 1) / max(1e-9, 1 - rho * rho)) if abs(rho) < 1 else 0.0

    buckets = {}
    for r in rows:
        buckets.setdefault(r["verdict"], []).append(r["fwd_ret_pct"])
    print("\nforward return by verdict bucket:")
    for v, xs in sorted(buckets.items(), key=lambda kv: -len(kv[1])):
        print(f"  {v:<12} n={len(xs):<4} mean {st.mean(xs):>8.2f}%  median {st.median(xs):>8.2f}%")

    buys = buckets.get("Buy", []) + buckets.get("Strong Buy", [])
    sells = buckets.get("Sell", []) + buckets.get("Strong Sell", [])
    ls = (st.mean(buys) - st.mean(sells)) if buys and sells else float("nan")

    print(f"\nSpearman(score, forward return) = {rho:+.3f}  (t={t:+.2f}, n={n})")
    print(f"long-short (Buy+SB) - (Sell+SS) = {ls:+.2f} pp over ~19 months")
    print(f"median forward return all rows  = {st.median(rets):+.2f}%")

    out = {"n_rows": len(rows), "n_missing": len(missing),
           "coverage_pct": round(len(rows) / max(1, len(recs)) * 100, 1),
           "spearman": round(rho, 4), "spearman_t": round(t, 2),
           "long_short_pp": round(ls, 2) if ls == ls else None,
           "buckets": {v: {"n": len(x), "mean_pct": round(st.mean(x), 2),
                           "median_pct": round(st.median(x), 2)}
                       for v, x in buckets.items()},
           "median_fwd_pct": round(st.median(rets), 2),
           "rows": rows, "missing": missing}
    if args.json:
        json.dump(out, open(args.json, "w"), indent=1)
        print("wrote", args.json)


if __name__ == "__main__":
    main()
