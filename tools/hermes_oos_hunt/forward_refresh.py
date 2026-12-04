#!/usr/bin/env python3
"""Daily forward-book refresh for R2 (Equity) open positions.

Fetches the latest daily closes for SPY/QQQ/DIA/IWM/EFA/EEM via Yahoo chart API,
recomputes unrealized marks vs the recorded 2026-11-02 entries, appends a snapshot
to forward_book.json marks_log, prints a one-line summary. Does not fabricate data;
on fetch failure it exits 2 without changing the book.
"""
import json, os, sys, datetime
import urllib.request, requests

HERE = os.path.dirname(os.path.abspath(__file__))
BOOK = os.path.join(HERE, "forward_book.json")
SYMS = ["SPY","QQQ","DIA","IWM","EFA","EEM"]
ENTRY_DATE = "2026-11-02"
HDR = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}

def latest_close(sym):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{requests.utils.quote(sym)}"
    r = requests.get(url, params={"range": "5d", "interval": "1d"}, timeout=30, headers=HDR)
    r.raise_for_status()
    j = r.json()
    res = j.get("chart", {}).get("result")
    if not res:
        return None, None
    res = res[0]
    ts = res.get("timestamp") or []
    q = res["indicators"]["quote"][0]
    closes = q.get("close") or []
    if not ts or not closes:
        return None, None
    d = datetime.datetime.utcfromtimestamp(ts[-1]).strftime("%Y-%m-%d")
    return d, float(closes[-1])

def main():
    fb = json.load(open(BOOK, encoding="utf-8"))
    picks = [p for p in fb["picks"] if p["strategy"] == "R2_best_six_months"]
    marks = []
    for p in picks:
        d, c = latest_close(p["symbol"])
        if c is None:
            print(f"FETCH_FAIL {p['symbol']}")
            sys.exit(2)
        marks.append({"symbol": p["symbol"], "entry_px": p["entry_px"],
                     "mark_date": d, "mark_px": round(c, 4),
                     "unrealized_pct": round((c / p["entry_px"] - 1) * 100, 3),
                     "open_days": (datetime.datetime.strptime(d, "%Y-%m-%d")
                                   - datetime.datetime.strptime(ENTRY_DATE, "%Y-%m-%d")).days})
    fb.setdefault("marks_log", []).append({
        "mark_date": marks[0]["mark_date"], "as_of": "cron refresh", "marks": marks,
        "total_weight_unrealized_pct": round(sum(m["unrealized_pct"] for m in marks) / len(marks), 3)})
    json.dump(fb, open(BOOK, "w", encoding="utf-8"), indent=2)
    avg = fb["marks_log"][-1]["total_weight_unrealized_pct"]
    print(f"FORWARD_REFRESH_OK {marks[0]['mark_date']} avg_unrealized={avg:+.2f}% n={len(marks)}")

if __name__ == "__main__":
    main()
