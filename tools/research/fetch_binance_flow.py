#!/usr/bin/env python3
"""Fetch Binance Vision order-flow data (metrics / bookDepth / 5m klines). Resumable."""
import argparse, io, os, sys, time, zipfile, urllib.request, urllib.error
import concurrent.futures as cf
from datetime import date, timedelta

BASE = "https://data.binance.vision/data/futures/um/daily"
def url_for(kind, sym, d):
    if kind == "metrics":
        return f"{BASE}/metrics/{sym}/{sym}-metrics-{d}.zip"
    if kind == "bookDepth":
        return f"{BASE}/bookDepth/{sym}/{sym}-bookDepth-{d}.zip"
    if kind == "klines5m":
        return f"{BASE}/klines/{sym}/5m/{sym}-5m-{d}.zip"
    raise SystemExit("bad kind")

def fetch_one(kind, sym, d, outdir):
    out = os.path.join(outdir, kind, sym, f"{sym}-{kind}-{d}.csv")
    if os.path.exists(out) and os.path.getsize(out) > 100:
        return (sym, d, "skip", 0)
    for attempt in range(3):
        try:
            req = urllib.request.Request(url_for(kind, sym, d), headers={"User-Agent": "curl/8"})
            with urllib.request.urlopen(req, timeout=60) as r:
                blob = r.read()
            zf = zipfile.ZipFile(io.BytesIO(blob))
            name = zf.namelist()[0]
            data = zf.read(name)
            os.makedirs(os.path.dirname(out), exist_ok=True)
            with open(out, "wb") as f:
                f.write(data)
            return (sym, d, "ok", len(data))
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return (sym, d, "404", 0)
            time.sleep(1 + attempt * 2)
        except Exception:
            time.sleep(1 + attempt * 2)
    return (sym, d, "fail", 0)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", required=True, choices=["metrics", "bookDepth", "klines5m"])
    ap.add_argument("--symbols", required=True)
    ap.add_argument("--start", required=True)
    ap.add_argument("--end", required=True)
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--outroot", default="data/cache/binance_flow")
    a = ap.parse_args()
    s = date.fromisoformat(a.start); e = date.fromisoformat(a.end)
    days = [(s + timedelta(days=i)).isoformat() for i in range((e - s).days + 1)]
    jobs = [(a.kind, sym, d, a.outroot) for sym in a.symbols.split(",") for d in days]
    t0 = time.time(); stats = {}
    with cf.ThreadPoolExecutor(max_workers=a.workers) as ex:
        futs = [ex.submit(fetch_one, *j) for j in jobs]
        for i, f in enumerate(cf.as_completed(futs), 1):
            sym, d, st, n = f.result()
            stats[st] = stats.get(st, 0) + 1
            if i % 200 == 0:
                print(f"{i}/{len(jobs)} {stats} {time.time()-t0:.0f}s", flush=True)
    print(f"DONE {a.kind} {stats} in {time.time()-t0:.0f}s", flush=True)

if __name__ == "__main__":
    main()
