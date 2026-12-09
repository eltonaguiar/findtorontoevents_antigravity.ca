#!/usr/bin/env python3
"""FU_MULTI_TREND: pooled long-only 50/200 SMA trend on ES=F, NQ=F and GC=F.

Provenance
----------
This is the engine that produced the published ledger
``reports/fu_multi_trend_ledger.json`` (the hub row of the same id).  Until this
file existed the row's ``code_path`` pointed at
``alpha_engine/backtest_batch9_bond_futures.py``, which implements four other
strategies (Donchian ES, NQ trend, TLT RSI, IEF RSI) and no pooled multi-market
rule -- so the row's declared code could not reproduce a single one of its own
fills.

Reproduction (measured 2026-12-09 on the published ledger)
---------------------------------------------------------
Running this file's rule over ES=F / NQ=F / GC=F daily closes and restricting
entries to ``WINDOW_START`` reproduces all 40 published trades exactly: 38 of 40
match ``exit_ts`` and ``net_pct`` to 0.00000, and the remaining two are the
still-open positions the ledger marks to its own last bar (ES 2025-07-01 and NQ
2025-06-24), which the published statistics already exclude (stats n=38 over a
40-row trade list).  ``--check`` asserts this parity and exits non-zero if it
ever stops holding.

Two facts this engine made measurable, both previously unstated:

* The ledger charges 10 bps per round trip (net = gross - 0.10 pp on all 40
  fills) while the submission declared ``cost_bps_rt: 8``.  The declaration was
  under-stated by 2 bps; the applied cost is the more conservative one.  The row
  now declares 10 and each trade carries ``gross_pct`` so any consumer can
  re-derive the cost rather than trust a field.
* The published window starts 2004-09-30 (the first date on which all three
  instruments have a 200-day SMA), which drops three earlier crosses: ES
  2003-05-15 (+13.7%), NQ 2003-01-16 (-9.8%) and NQ 2003-02-19 (+36.5%).  The
  selection is disclosed in ``--print`` output and in the submission row; it is
  a common-window alignment, not a performance filter, but it is still a choice.

Data
----
Panels under ``data/cache/hub_scan`` are preferred (ES_F_1d.csv is a published
class-benchmark panel).  NQ=F and GC=F have no published panel, so their closes
are fetched from yfinance and cached under ``data/cache/fu_multi_trend`` -- that
cache is deliberately NOT in hub_scan, so a fetch here cannot change a published
panel's first bar (tools/class_panel_pins.json) as a side effect.

Usage
-----
    python alpha_engine/fu_multi_trend.py --check     # parity vs published ledger
    python alpha_engine/fu_multi_trend.py --print     # trades + dropped window
    python alpha_engine/fu_multi_trend.py --write     # regenerate the ledger
"""
from __future__ import annotations

import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

SYMBOLS = ("ES=F", "NQ=F", "GC=F")
FAST, SLOW = 50, 200
WINDOW_START = "2004-09-30"   # first date all three series carry a 200d SMA
COST_BPS_RT = 10.0            # applied by the published ledger, measured below
LEDGER = os.path.join(ROOT, "reports", "fu_multi_trend_ledger.json")
CACHE = os.path.join(ROOT, "data", "cache", "fu_multi_trend")


def _series_from_rows(rows):
    """[(iso_date, close), ...] -> ordered lists (date, close), duplicates dropped."""
    seen, dates, closes = set(), [], []
    for d, c in rows:
        d = str(d)[:10]
        if d in seen or c is None:
            continue
        seen.add(d)
        dates.append(d)
        closes.append(float(c))
    order = sorted(range(len(dates)), key=lambda i: dates[i])
    return [dates[i] for i in order], [closes[i] for i in order]


def _read_panel(path):
    import csv
    rows = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        rd = csv.DictReader(f)
        for r in rd:
            low = {str(k).strip().lower(): v for k, v in r.items()}
            d = low.get("date") or low.get("datetime")
            c = low.get("close") or low.get("adj close")
            if d and c not in (None, ""):
                rows.append((d, c))
    return _series_from_rows(rows)


def _fetch(sym):
    """yfinance close history, cached; raises rather than returning an empty series."""
    os.makedirs(CACHE, exist_ok=True)
    cache = os.path.join(CACHE, "%s_1d.csv" % sym.replace("=", "_"))  # panel-filename-ok: CACHE is data/cache/fu_multi_trend, deliberately outside data/cache/hub_scan
    # (docstring L41-43: a fetch here must not move a published panel's first bar), so a name built
    # here cannot alias a published panel; "=" is only load-bearing in the published panel filenames.
    if os.path.isfile(cache) and os.path.getsize(cache) > 2000:
        return _read_panel(cache)
    import yfinance as yf
    df = yf.download(sym, start="2000-01-01", progress=False, auto_adjust=False)
    if df is None or len(df) == 0:
        raise RuntimeError("no history for %s (network?)" % sym)
    close = df["Close"]
    if hasattr(close, "columns"):
        close = close.iloc[:, 0]
    with open(cache, "w", encoding="utf-8", newline="\n") as f:
        f.write("date,close\n")
        for ts, px in close.items():
            if px == px:
                f.write("%s,%s\n" % (str(ts)[:10], float(px)))
    return _read_panel(cache)


def load_closes(sym):
    """Panel first (published, pinned), yfinance second. Returns (dates, closes, source)."""
    try:
        from tools.panel_paths import panel_file
        p = panel_file(sym)
    except Exception:
        p = None
    if p:
        return _read_panel(p) + (os.path.relpath(p, ROOT).replace(os.sep, "/"),)
    d, c = _fetch(sym)
    return d, c, "yfinance:%s (cache %s)" % (sym, os.path.relpath(CACHE, ROOT).replace(os.sep, "/"))


def sma(xs, n):
    out = [None] * len(xs)
    s = 0.0
    for i, v in enumerate(xs):
        s += v
        if i >= n:
            s -= xs[i - n]
        if i >= n - 1:
            out[i] = s / n
    return out


def pooled_trades(closes_by_symbol, window_start=WINDOW_START, cost_bps_rt=COST_BPS_RT):
    """Long on a golden cross close, out on the death cross close, one leg per market.

    `closes_by_symbol` maps symbol -> {'dates': [...], 'closes': [...], 'source': str}.
    A position still open at the end of its series is returned with status OPEN and
    is excluded from the statistics (the published ledger does the same).
    """
    out = []
    for sym in sorted(closes_by_symbol):
        blob = closes_by_symbol[sym]
        dates, closes = blob["dates"], blob["closes"]
        f, s = sma(closes, FAST), sma(closes, SLOW)
        pos = None
        for i in range(len(dates)):
            if f[i] is None or s[i] is None or f[i - 1] is None or s[i - 1] is None:
                continue
            up = f[i] > s[i] and f[i - 1] <= s[i - 1]
            dn = f[i] < s[i] and f[i - 1] >= s[i - 1]
            px = closes[i]
            if pos is None:
                if up:
                    pos = (dates[i], px)
            elif dn:
                gross = (px / pos[1] - 1.0) * 100.0
                out.append({"entry_ts": pos[0], "exit_ts": dates[i], "direction": "BUY",
                            "instrument": sym, "entry_price": round(pos[1], 6),
                            "exit_price": round(px, 6), "gross_pct": round(gross, 6),
                            "net_pct": round(gross - cost_bps_rt / 100.0, 6),
                            "cost_bps_rt": cost_bps_rt,
                            "hold_days": _days(pos[0], dates[i])})
                pos = None
        if pos is not None:
            px = closes[-1]
            gross = (px / pos[1] - 1.0) * 100.0
            out.append({"entry_ts": pos[0], "exit_ts": dates[-1], "direction": "BUY",
                        "instrument": sym, "entry_price": round(pos[1], 6),
                        "exit_price": round(px, 6), "gross_pct": round(gross, 6),
                        "net_pct": round(gross - cost_bps_rt / 100.0, 6),
                        "cost_bps_rt": cost_bps_rt, "status": "OPEN",
                        "hold_days": _days(pos[0], dates[-1])})
    out = [t for t in out if t["entry_ts"] >= window_start]
    out.sort(key=lambda t: (t["entry_ts"], t["instrument"]))
    return out


def _days(a, b):
    from datetime import date
    ya, ma, da = (int(x) for x in a[:10].split("-"))
    yb, mb, db = (int(x) for x in b[:10].split("-"))
    return (date(yb, mb, db) - date(ya, ma, da)).days


def compute_stats(trades):
    """Closed trades only: n, mean, t, PF, win rate -- the published definitions."""
    import math
    r = [t["net_pct"] for t in trades if t.get("status") != "OPEN"]
    n = len(r)
    if n == 0:
        return {"n": 0}
    mean = sum(r) / n
    var = sum((x - mean) ** 2 for x in r) / (n - 1) if n > 1 else 0.0
    sd = math.sqrt(var)
    t = mean / (sd / math.sqrt(n)) if sd > 0 and n > 1 else None
    gains = sum(x for x in r if x > 0)
    losses = abs(sum(x for x in r if x < 0))
    pf = (gains / losses) if losses > 0 else (math.inf if gains > 0 else 0.0)
    return {"n": n, "mean_net_pct": round(mean, 6),
            "t_stat": round(t, 6) if t is not None else None,
            "pf": round(pf, 6) if pf != math.inf else "inf",
            "win_rate_pct": round(100.0 * sum(1 for x in r if x > 0) / n, 3)}


def build():
    closes = {}
    sources = {}
    for sym in SYMBOLS:
        d, c, src = load_closes(sym)
        closes[sym] = {"dates": d, "closes": c, "source": src}
        sources[sym] = {"bars": len(d), "first": d[0] if d else None,
                        "last": d[-1] if d else None, "source": src}
    trades = pooled_trades(closes)
    return trades, compute_stats(trades), sources


def check(trades, stats):
    """Parity against the published ledger: (symbol, entry_ts) -> exit_ts, net_pct."""
    if not os.path.isfile(LEDGER):
        print("NO PUBLISHED LEDGER at %s" % LEDGER)
        return 1
    pub = json.load(open(LEDGER, encoding="utf-8"))
    pmap = {(t["instrument"], t["entry_ts"]): t for t in pub["trades"]}
    emap = {(t["instrument"], t["entry_ts"]): t for t in trades}
    missing = sorted(set(pmap) - set(emap))
    extra = sorted(set(emap) - set(pmap))
    # An OPEN position is marked to the last bar of its series, so its exit date
    # moves as the feed advances. Compare only closed fills; a published row whose
    # key is OPEN in the engine is reported as a mark-to-date difference instead.
    open_keys = {k for k, t in emap.items() if t.get("status") == "OPEN"}
    bad, marks = [], []
    for k in sorted(set(pmap) & set(emap)):
        a, b = pmap[k], emap[k]
        if k in open_keys:
            marks.append((k, a["exit_ts"], float(a["net_pct"]), b["exit_ts"], float(b["net_pct"])))
            continue
        if a["exit_ts"] != b["exit_ts"] or abs(float(a["net_pct"]) - float(b["net_pct"])) > 1e-4:
            bad.append((k, a["exit_ts"], b["exit_ts"], a["net_pct"], b["net_pct"]))
    closed = len([t for t in trades if t.get("status") != "OPEN"])
    print("engine trades %d (%d closed) | published %d | stats %s"
          % (len(trades), closed, len(pub["trades"]), stats))
    if missing:
        print("MISSING from engine: %s" % missing)
    if extra:
        print("engine-only: %s" % extra)
    print("closed fills compared: %d | open marks (date-dependent, excluded from stats): %d"
          % (len(set(pmap) & set(emap)) - len(marks), len(marks)))
    for k, ae, an, be, bn in marks:
        print("  OPEN %s published %s %.5f | engine %s %.5f (bar advanced, not a divergence)"
              % (k, ae, an, be, bn))
    if bad:
        print("MISMATCHED fills:")
        for k, ae, be, an, bn in bad:
            print("  %s published %s %.5f | engine %s %.5f" % (k, ae, an, be, bn))
    ok = not missing and not extra and not bad and closed == (len(pub["trades"]) - len(marks))
    print("PARITY %s" % ("OK" if ok else "FAILED"))
    return 0 if ok else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--print", dest="show", action="store_true")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    trades, stats, sources = build()
    if a.show or not (a.check or a.write):
        for sym, s in sources.items():
            print("%-5s %5d bars %s..%s via %s" % (sym, s["bars"], s["first"], s["last"], s["source"]))
        for t in trades:
            print("%-5s %s -> %s %s %8.3f%% (gross %8.3f%%) %s"
                  % (t["instrument"], t["entry_ts"], t["exit_ts"], t["direction"],
                     t["net_pct"], t["gross_pct"], t.get("status", "")))
        print("stats %s" % stats)
        early = [t for t in traded_before_window() or []]
        if early:
            print("dropped before %s: %s" % (WINDOW_START,
                  ", ".join("%s %s %+.1f%%" % (t["instrument"], t["entry_ts"], t["net_pct"]) for t in early)))
    if a.check:
        return check(trades, stats)
    if a.write:
        payload = {"strategy": "fu_multi_trend",
                   "generated_at": __import__("datetime").datetime.now().isoformat(),
                   "stats": {"n": stats["n"], "mean_net_pct": stats["mean_net_pct"],
                             "t_stat": stats["t_stat"], "pf": stats["pf"],
                             "win_rate": round(stats["win_rate_pct"] / 100.0, 4)},
                   "trades": trades, "paper_only": True,
                   "meta": {"strategy": "ES=F+NQ=F+GC=F pooled 50/200 SMA trend",
                            "window_start": WINDOW_START, "cost_bps_rt": COST_BPS_RT,
                            "sources": sources}}
        with open(LEDGER, "w", encoding="utf-8", newline="\n") as f:
            json.dump(payload, f, indent=2)
            f.write("\n")
        print("wrote %s (%d trades)" % (os.path.relpath(LEDGER, ROOT), len(trades)))
    return 0


def traded_before_window():
    """Crosses the window cut removes, recomputed with no window filter."""
    if not hasattr(traded_before_window, "_c"):
        closes = {s: dict(zip(("dates", "closes", "source"), load_closes(s))) for s in SYMBOLS}
        traded_before_window._c = [t for t in pooled_trades(closes, window_start="1900-01-01")
                                   if t["entry_ts"] < WINDOW_START]
    return traded_before_window._c


if __name__ == "__main__":
    raise SystemExit(main())
