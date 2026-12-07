#!/usr/bin/env python3
"""Historical S&P 500 constituents, so a point-in-time universe is possible.

Why this exists
---------------
`tools/pit_universe_check.py` used to build its "universe at each entry date"
from `data/cache/hub_scan/`, which only contains symbols that still exist.
That removes *selection by hindsight* but not *delisting bias*: a company that
was in the index in 2008 and went to zero in 2009 simply is not in the panel,
so the surviving names get a survivorship bonus the rule never earned.

This module supplies the missing half: an ex-ante membership rule, plus as much
price history for removed constituents as free sources will give us, and an
explicit measurement of what is still missing.

Source (free, public, citable)
------------------------------
    https://github.com/fja05680/sp500
      "S&P 500 Historical Components & Changes (Updated).csv"  point-in-time
      membership snapshots: one row per change date, the full ticker list.
      "sp500_ticker_start_end.csv"  first/last membership date per ticker.

The snapshots go back to 1996-01-02 and contain delisted tickers (bankruptcy
tickers such as `AAMRQ`, `CQ`), which is the whole point. Membership is
*reconstructed*, not official: the upstream repo says so, and this module
records the source URL + fetch time in `meta.json` so a reader can judge it.

    python3 tools/index_constituents.py --refresh     # (re)download the source CSVs
    python3 tools/index_constituents.py --stats       # membership + price coverage
    python3 tools/index_constituents.py --fetch-prices [--limit N]

PAPER ONLY. No capital, no orders.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

CACHE = os.path.join(ROOT, "data", "cache", "index_constituents")
COMPONENTS = os.path.join(CACHE, "components.csv")
START_END = os.path.join(CACHE, "ticker_start_end.csv")
META = os.path.join(CACHE, "meta.json")
PRICES = os.path.join(CACHE, "prices")
MANIFEST = os.path.join(CACHE, "price_manifest.json")

SOURCE_REPO = "https://github.com/fja05680/sp500"
SOURCE_COMPONENTS = ("https://raw.githubusercontent.com/fja05680/sp500/master/"
                     "S%26P%20500%20Historical%20Components%20%26%20Changes%20(Updated).csv")
SOURCE_START_END = ("https://raw.githubusercontent.com/fja05680/sp500/master/"
                    "sp500_ticker_start_end.csv")
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/120 Safari/537.36")


def _get(url, timeout=60):
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def yahoo_symbol(ticker):
    """Yahoo writes class shares with a dash: BF.B -> BF-B."""
    return ticker.replace(".", "-").upper()


def safe_name(ticker):
    """Filename for a cached price series (keeps the original ticker readable)."""
    return ticker.replace("/", "_").upper()


# --------------------------------------------------------------------------- #
# membership
# --------------------------------------------------------------------------- #
def load_components():
    """[(date, frozenset(tickers))] sorted by date, from the cached CSV."""
    rows = []
    with open(COMPONENTS, newline="") as fh:
        for rec in csv.DictReader(fh):
            d = (rec.get("date") or "").strip()
            tk = (rec.get("tickers") or "").strip()
            if not d or not tk:
                continue
            rows.append((dt.date.fromisoformat(d),
                         frozenset(t.strip().upper() for t in tk.split(",") if t.strip())))
    rows.sort(key=lambda r: r[0])
    return rows


def members_on(date, snapshots=None):
    """The constituent set in force on `date` (last snapshot on/before it)."""
    snaps = snapshots if snapshots is not None else load_components()
    if not snaps:
        return frozenset()
    d = dt.date.fromisoformat(date) if isinstance(date, str) else date
    lo, hi, found = 0, len(snaps) - 1, None
    while lo <= hi:
        mid = (lo + hi) // 2
        if snaps[mid][0] <= d:
            found = snaps[mid][1]
            lo = mid + 1
        else:
            hi = mid - 1
    return found or frozenset()


def intervals():
    """{ticker: (start_date, end_date|None)} from the upstream start/end table."""
    out = {}
    if not os.path.exists(START_END):
        return out
    with open(START_END, newline="") as fh:
        for rec in csv.DictReader(fh):
            t = (rec.get("ticker") or "").strip().upper()
            if not t:
                continue
            s = (rec.get("start_date") or "").strip()
            e = (rec.get("end_date") or "").strip()
            out[t] = (dt.date.fromisoformat(s) if s else None,
                      dt.date.fromisoformat(e) if e else None)
    return out


def all_tickers(snapshots=None):
    """Every ticker that appears in any snapshot."""
    snaps = snapshots if snapshots is not None else load_components()
    seen = set()
    for _, members in snaps:
        seen.update(members)
    return sorted(seen)


# --------------------------------------------------------------------------- #
# prices
# --------------------------------------------------------------------------- #
def price_path(ticker):
    return os.path.join(PRICES, "%s_1d.csv" % safe_name(ticker))


def load_manifest():
    if not os.path.exists(MANIFEST):
        return {}
    try:
        with open(MANIFEST) as fh:
            return json.load(fh)
    except Exception:
        return {}


def save_manifest(man):
    os.makedirs(CACHE, exist_ok=True)
    tmp = MANIFEST + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(man, fh, indent=1, sort_keys=True)
    os.replace(tmp, MANIFEST)


def fetch_one(ticker, retries=2):
    """Download one ticker's full daily history. Returns a manifest record."""
    import yfinance as yf
    last = None
    for attempt in range(retries + 1):
        try:
            d = yf.download(yahoo_symbol(ticker), period="max", interval="1d",
                            progress=False, auto_adjust=False, threads=False)
            if d is not None and len(d):
                if hasattr(d.columns, "nlevels") and d.columns.nlevels > 1:
                    d.columns = [c[0] for c in d.columns]
                # The index carries the dates. Without this the CSV is a headerless
                # wall of quote columns and every cached series is unusable.
                d = d.reset_index()
                d.columns = [str(c) for c in d.columns]
                if "Date" not in d.columns:
                    raise RuntimeError("no Date column after reset_index: %s"
                                       % list(d.columns))
                os.makedirs(PRICES, exist_ok=True)
                d.to_csv(price_path(ticker), index=False)
                return {"status": "OK", "rows": int(len(d)),
                        "first": str(d.index.min().date()), "last": str(d.index.max().date()),
                        "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
            last = "no rows (likely delisted)"
        except Exception as e:  # noqa: BLE001 - network failures are data, not crashes
            last = "%s: %s" % (type(e).__name__, str(e)[:120])
        if attempt < retries:
            time.sleep(1.5 * (attempt + 1))
    # A failed *re-fetch* must not erase data we already hold: rate limits come and
    # go, the cached series does not. Recover the record from the file instead.
    if file_has_dates(ticker):
        bars = load_prices(ticker) or []
        return {"status": "OK", "rows": len(bars),
                "first": str(bars[0][0]) if bars else None,
                "last": str(bars[-1][0]) if bars else None,
                "recovered": True, "reason": last,
                "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    return {"status": "FAILED", "reason": last,
            "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}


def file_has_dates(ticker):
    """True when the cached price CSV starts with a header containing Date."""
    try:
        with open(price_path(ticker)) as fh:
            return "Date" in fh.readline()
    except OSError:
        return False


def fetch_prices(limit=None, workers=4):
    tickers = all_tickers()
    man = load_manifest()
    # An OK record whose file has no Date column is a broken cache entry, not a
    # success: re-fetch it instead of trusting the manifest.
    todo = [t for t in tickers
            if man.get(t, {}).get("status") != "FAILED"
            and not (man.get(t, {}).get("status") == "OK" and file_has_dates(t))]
    if limit:
        todo = todo[:limit]
    print("%d tickers total, %d to fetch (%d cached OK, %d cached FAILED)" % (
        len(tickers), len(todo),
        sum(1 for t in tickers if man.get(t, {}).get("status") == "OK"),
        sum(1 for t in tickers if man.get(t, {}).get("status") == "FAILED")))
    from concurrent.futures import ThreadPoolExecutor, as_completed
    done = 0
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(fetch_one, t): t for t in todo}
        for f in as_completed(futs):
            t = futs[f]
            man[t] = f.result()
            done += 1
            if done % 25 == 0 or done == len(todo):
                save_manifest(man)
                ok = sum(1 for v in man.values() if v.get("status") == "OK")
                print("  %d/%d fetched (%d OK so far)" % (done, len(todo), ok), flush=True)
    save_manifest(man)
    return man


def load_prices(ticker):
    """Cached daily bars for a ticker as [(date, open, close, low, high)]."""
    p = price_path(ticker)
    if not os.path.exists(p):
        return None
    out = []
    with open(p, newline="") as fh:
        if "Date" not in (fh.readline() or ""):
            return None          # undated cache entry: unusable, never count it
        fh.seek(0)
        for rec in csv.DictReader(fh):
            try:
                d = dt.date.fromisoformat((rec.get("Date") or "")[:10])
                out.append((d, float(rec["Open"]), float(rec["Close"]),
                            float(rec["Low"]), float(rec["High"])))
            except (KeyError, TypeError, ValueError):
                continue
    out.sort(key=lambda r: r[0])
    return out or None


def reconcile(write=True):
    """Make the manifest agree with the files on disk.

    The source of truth is the cached series, not the last fetch attempt: a run
    that dies on a 429 must not turn 700 good files into "FAILED".
    """
    man = load_manifest()
    fixed = 0
    for t in all_tickers():
        if not file_has_dates(t):
            continue
        rec = man.setdefault(t, {})
        if rec.get("status") == "OK":
            continue
        bars = load_prices(t) or []
        rec.update(status="OK", rows=len(bars),
                   first=str(bars[0][0]) if bars else None,
                   last=str(bars[-1][0]) if bars else None,
                   recovered=True)
        fixed += 1
    if write:
        save_manifest(man)
    print("reconciled %d records from the cached files" % fixed)
    return man


def coverage():
    """How much of each snapshot's membership we can actually price."""
    snaps = load_components()
    man = load_manifest()
    have = {t for t, m in man.items() if m.get("status") == "OK"}
    rows = []
    for d, members in snaps:
        n = len(members)
        rows.append((d, n, len(members & have), round(100.0 * len(members & have) / n, 1) if n else 0.0))
    return rows


def stats():
    snaps = load_components()
    tickers = all_tickers(snaps)
    man = load_manifest()
    have = {t for t, m in man.items() if m.get("status") == "OK"}
    cov = coverage()
    pcts = sorted(c[3] for c in cov)
    print("source: %s (fetched %s)" % (SOURCE_REPO, _meta().get("fetched_at", "never")))
    print("snapshots: %d  %s -> %s" % (len(snaps), snaps[0][0] if snaps else "-",
                                      snaps[-1][0] if snaps else "-"))
    print("unique tickers: %d · priced OK: %d · failed: %d" % (
        len(tickers), len(have), sum(1 for t in tickers if man.get(t, {}).get("status") == "FAILED")))
    if pcts:
        print("snapshot coverage: min %.1f%% · median %.1f%% · max %.1f%%" % (
            pcts[0], pcts[len(pcts) // 2], pcts[-1]))
    print("latest snapshot: %d members, %d priced (%.1f%%)" % (
        cov[-1][1], cov[-1][2], cov[-1][3]) if cov else "no snapshots")


def _meta():
    if not os.path.exists(META):
        return {}
    try:
        with open(META) as fh:
            return json.load(fh)
    except Exception:
        return {}


def refresh():
    """Download both source CSVs and record provenance."""
    os.makedirs(CACHE, exist_ok=True)
    comp = _get(SOURCE_COMPONENTS)
    se = _get(SOURCE_START_END)
    # Validate before replacing the cache: a truncated download must not pass.
    rows = list(csv.DictReader(io.StringIO(comp.decode("utf-8", "replace"))))
    if len(rows) < 2000 or "tickers" not in (rows[0] if rows else {}):
        raise SystemExit("components.csv looks wrong (%d rows, keys %s)" % (
            len(rows), list(rows[0].keys()) if rows else []))
    for name, payload in ((COMPONENTS, comp), (START_END, se)):
        tmp = name + ".tmp"
        with open(tmp, "wb") as fh:
            fh.write(payload)
        os.replace(tmp, name)
    snaps = load_components()
    meta = {"source_repo": SOURCE_REPO,
            "source_components": SOURCE_COMPONENTS,
            "source_start_end": SOURCE_START_END,
            "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "snapshots": len(snaps),
            "first_snapshot": str(snaps[0][0]) if snaps else None,
            "last_snapshot": str(snaps[-1][0]) if snaps else None,
            "unique_tickers": len(all_tickers(snaps)),
            "caveat": ("Membership is reconstructed from public change records, not "
                       "official S&P data. Price history for removed constituents is "
                       "whatever free sources still serve; coverage is measured, and a "
                       "missing price is delisting bias that remains.")}
    with open(META, "w") as fh:
        json.dump(meta, fh, indent=1)
    print("refreshed: %d snapshots %s -> %s, %d unique tickers" % (
        meta["snapshots"], meta["first_snapshot"], meta["last_snapshot"],
        meta["unique_tickers"]))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true", help="re-download the source CSVs")
    ap.add_argument("--stats", action="store_true", help="membership + price coverage")
    ap.add_argument("--fetch-prices", action="store_true", help="download missing price history")
    ap.add_argument("--reconcile", action="store_true",
                    help="rebuild the price manifest from the cached files")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    if a.refresh:
        return refresh()
    if a.reconcile:
        reconcile()
        return 0
    if a.fetch_prices:
        fetch_prices(limit=a.limit, workers=a.workers)
        return 0
    stats()
    return 0


if __name__ == "__main__":
    sys.exit(main())
