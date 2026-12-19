#!/usr/bin/env python3
"""Measure the previously-blocked rules whose feed is actually free.

Why this exists: 68 registry rules were listed BLOCKED_ON_DATA with "no feed". Three
of those feeds are free and public, so the block was a missing integration, not a
missing market:

  * CRYPTO funding   - Binance Futures /fapi/v1/fundingRate (8h prints, no key)
  * BOND yield curve - FRED CSV (DGS2/DGS10/T10YIE/DFII10, no key)
  * CRYPTO basis     - Binance perp mark vs spot klines

This script fetches the feeds to data/cache (idempotent), implements the blocked
rules, and writes research/theory_lab/unblocked_ledger.json + a hub submission.
Honesty rules are the same as tools/registry_measure.py: no lookahead, cost-net,
tier BACKTEST.

  python3 tools/unblock_rules.py            # fetch + measure
  python3 tools/unblock_rules.py --no-fetch # measure from cache only
PAPER ONLY.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import json
import os
import time
import sys
import urllib.request
import zipfile

try:  # run as a script: tools/ is on sys.path
    from panel_paths import PANEL as PANEL_DIR
    from panel_paths import candidates as panel_candidates
    from panel_paths import panel_file
except ImportError:  # imported as a package (tests do `from tools import unblock_rules`)
    from tools.panel_paths import PANEL as PANEL_DIR
    from tools.panel_paths import candidates as panel_candidates
    from tools.panel_paths import panel_file

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRED = os.path.join(ROOT, "data", "cache", "fred")
FUND = os.path.join(ROOT, "data", "cache", "funding")
OUT_LEDGER = os.path.join(ROOT, "research", "theory_lab", "unblocked_ledger.json")
OUT_SUB = os.path.join(ROOT, "docs", "strategy_hub", "submissions", "buffy_unblocked.json")

COST_BPS = {"CRYPTO": 20, "BOND": 6, "COMMODITY": 12}


# ------------------------------------------------------------------- fetching
def _get(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": "paper-lab/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()

BINANCE_VISION = "https://data.binance.vision/data"
# The HTML endpoints (fapi/api.binance.com) answer HTTP 451 to the GitHub
# runner's IP range. The public Vision archive serves the same monthly files
# keylessly and is reachable from the runner (verified 2026-12-16).
VISION_MONTHS = 60  # 5 years of monthly archives


def _vision_months(n=VISION_MONTHS, today=None):
    """Yield (year, month) for the last n complete months, newest first."""
    d = today or dt.date.today()
    y, m = d.year, d.month
    for _ in range(n):
        m -= 1
        if m == 0:
            m = 12
            y -= 1
        yield y, m


def _vision_zip_rows(url):
    """Fetch a Binance Vision monthly ZIP and return its CSV rows (list of str)."""
    raw = _get(url, timeout=60)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        name = z.namelist()[0]
        return z.read(name).decode("utf-8").splitlines()


def _vision_funding(sym):
    """Funding prints from the Vision monthly archive, shaped like the fapi rows.

    The archive CSV has no markPrice column, so the mark is read from the
    monthly markPriceKlines archive at the same 8h stamp (the fapi rows carry
    markPrice; r_cr08 needs it).
    """
    rows = []
    for y, m in _vision_months():
        url = "%s/futures/um/monthly/fundingRate/%s/%s-fundingRate-%04d-%02d.zip" % (
            BINANCE_VISION, sym, sym, y, m)
        try:
            lines = _vision_zip_rows(url)
        except Exception:
            continue
        if lines and lines[0].startswith("calc_time"):
            lines = lines[1:]  # header row; older files have none
        marks = {}
        try:
            murl = "%s/futures/um/monthly/markPriceKlines/%s/8h/%s-8h-%04d-%02d.zip" % (
                BINANCE_VISION, sym, sym, y, m)
            for mln in _vision_zip_rows(murl):
                mp = mln.split(",")
                if len(mp) >= 2:
                    try:
                        marks[int(mp[0])] = mp[1]
                    except ValueError:
                        pass  # header row
        except Exception:
            pass
        for ln in lines:
            parts = ln.split(",")
            if len(parts) < 3:
                continue
            try:
                ts = int(parts[0])
                row = {"fundingTime": ts, "fundingRate": parts[2]}
                if ts in marks:
                    row["markPrice"] = marks[ts]
                rows.append(row)
            except ValueError:
                continue
    rows.sort(key=lambda r: r["fundingTime"])
    return rows


def _vision_klines(sym, interval):
    """Spot klines from the Vision monthly archive, shaped like the api rows."""
    rows = []
    for y, m in _vision_months():
        url = "%s/spot/monthly/klines/%s/%s/%s-%s-%04d-%02d.zip" % (
            BINANCE_VISION, sym, interval, sym, interval, y, m)
        try:
            lines = _vision_zip_rows(url)
        except Exception:
            continue
        for ln in lines:
            parts = ln.split(",")
            if len(parts) < 6:
                continue
            try:
                # Vision klines are in microseconds; the api rows are in ms.
                ts = int(parts[0])
                if ts > 10 ** 14:
                    ts //= 1000
                rows.append([ts, parts[1], parts[2], parts[3], parts[4], parts[5]])
            except ValueError:
                continue
    rows.sort(key=lambda r: r[0])
    return rows


def fetch_fred(series, attempts=3):
    os.makedirs(FRED, exist_ok=True)
    p = os.path.join(FRED, series + ".csv")
    if os.path.exists(p) and os.path.getsize(p) > 100:
        return p
    # A public endpoint on a shared runner: one 30 s timeout used to empty every
    # row that reads the series (2026-12-19: BD-02/04/08/10 all BLOCKED_ON_DATA).
    # Retry with a growing timeout before giving up, and never write a partial file.
    last = None
    for attempt in range(1, attempts + 1):
        try:
            data = _get("https://fred.stlouisfed.org/graph/fredgraph.csv?id=" + series,
                        timeout=30 * attempt).decode()
            break
        except Exception as exc:  # timeout / DNS / 5xx on a public endpoint
            last = exc
            if attempt < attempts:
                time.sleep(5 * attempt)
    else:
        raise last
    with open(p, "w") as fh:
        fh.write(data)
    return p


def fetch_funding(sym):
    os.makedirs(FUND, exist_ok=True)
    p = os.path.join(FUND, sym + "_funding.json")
    if os.path.exists(p) and os.path.getsize(p) > 2:
        return p
    rows, start = [], None
    for _ in range(6):  # 6 pages of 1000 prints ~ 5.5 years
        url = "https://fapi.binance.com/fapi/v1/fundingRate?symbol=%s&limit=1000" % sym
        if start:
            url += "&endTime=%d" % start
        try:
            page = json.loads(_get(url))
        except Exception:
            break
        if not page:
            break
        rows = page + rows
        start = page[0]["fundingTime"] - 1
    if not rows:
        # fapi is geo-blocked on the runner (HTTP 451): fall back to the
        # public Vision archive. Never write an empty cache over a good one.
        rows = _vision_funding(sym)
    if rows:
        with open(p, "w") as fh:
            json.dump(rows, fh)
    return p


def fred_series(series):
    p = fetch_fred(series)
    out = {}
    with open(p, newline="") as fh:
        for r in csv.DictReader(fh):
            k = list(r.keys())
            date, val = r[k[0]], r[k[1]]
            try:
                out[date] = float(val)
            except (TypeError, ValueError):
                continue
    return out


# ---------------------------------------------------------------- primitives
def mk(sym, side, entry_ts, entry_px, exit_ts, exit_px, reason, cost_bps):
    gross = (exit_px / entry_px - 1.0) * 100.0 * (1 if side == "LONG" else -1)
    return {"symbol": sym, "side": side, "signal_ts": entry_ts, "entry_ts": entry_ts,
            "entry_px": round(entry_px, 6), "exit_ts": exit_ts,
            "exit_px": round(exit_px, 6), "exit_reason": reason, "cost_bps_rt": cost_bps,
            "gross_pct": round(gross, 4), "net_pct": round(gross - cost_bps / 100.0, 4),
            "tier": "BACKTEST"}


def stats(trades):
    nets = [t["net_pct"] for t in trades]
    n = len(nets)
    if not n:
        return {"n": 0, "mean_net_pct": None, "t": None, "pf": None, "wr": None}
    mean = sum(nets) / n
    var = sum((x - mean) ** 2 for x in nets) / (n - 1) if n > 1 else 0.0
    t = mean / ((var / n) ** 0.5) if n > 1 and var > 0 else None
    wins = sum(x for x in nets if x > 0)
    loss = abs(sum(x for x in nets if x <= 0))
    return {"n": n, "mean_net_pct": round(mean, 4),
            "t": round(t, 2) if t is not None else None,
            "pf": round(wins / loss, 2) if loss else None,
            "wr": round(100 * sum(1 for x in nets if x > 0) / n, 1)}


# ----------------------------------------------------------------- crypto
def crypto_klines(sym="BTCUSDT", interval="8h", pages=4):
    """Binance spot klines, 8h bars, cached next to the funding prints."""
    os.makedirs(FUND, exist_ok=True)
    p = os.path.join(FUND, sym + "_" + interval + ".json")
    if os.path.exists(p):
        with open(p) as fh:
            return json.load(fh)
    rows, end = [], None
    for _ in range(pages):
        url = "https://api.binance.com/api/v3/klines?symbol=%s&interval=%s&limit=1000" % (sym, interval)
        if end:
            url += "&endTime=%d" % end
        try:
            page = json.loads(_get(url))
        except Exception:
            break
        if not page:
            break
        rows = page + rows
        end = page[0][0] - 1
    if not rows:
        # api.binance.com is geo-blocked on the runner (HTTP 451): fall back
        # to the public Vision archive. Never write an empty cache over a good one.
        rows = _vision_klines(sym, interval)
    if rows:
        with open(p, "w") as fh:
            json.dump(rows, fh)
    return rows


def r_cr01():
    """funding_extreme_fade: funding > +0.10%/8h for 3 prints -> short, exit funding < 0.02%."""
    p = fetch_funding("BTCUSDT")
    with open(p) as fh:
        prints = json.load(fh)
    kl = crypto_klines()
    if not prints or not kl:
        raise ValueError("Binance funding prints / spot klines unavailable")
    fund = {int(x["fundingTime"]): float(x["fundingRate"]) for x in prints}
    bars = [(int(k[0]), float(k[1]), float(k[4])) for k in kl]  # open time, open, close
    trades, i = [], 0
    hot = [0, 0, 0]
    while i < len(bars) - 1:
        ts, o, c = bars[i]
        # most recent funding print at or before this bar
        f_ts = max((t for t in fund if t <= ts), default=None)
        f = fund.get(f_ts, 0.0) if f_ts else 0.0
        hot = [hot[1], hot[2], f]
        if f > 0.001 and min(hot) > 0.001:
            j = i + 1
            # hold until funding normalises or 3 bars pass
            while j < len(bars) - 1:
                ts2 = bars[j][0]
                f2_ts = max((t for t in fund if t <= ts2), default=None)
                f2 = fund.get(f2_ts, 0.0) if f2_ts else 0.0
                if f2 < 0.0002 or j - i >= 3:
                    break
                j += 1
            trades.append(mk("BTCUSDT", "SHORT", str(dt.datetime.fromtimestamp(ts / 1000, dt.timezone.utc)),
                             o, str(dt.datetime.fromtimestamp(bars[j][0] / 1000, dt.timezone.utc)),
                             bars[j][1], "FUNDING_NORMALISED", COST_BPS["CRYPTO"]))
            i = j + 1
        else:
            i += 1
    return trades


def r_cr08():
    """basis_carry: annualised perp basis > 25% -> short perp, exit on convergence (proxy:
    mark price from the funding prints vs spot close). One position at a time: prints that
    fire while a trade is open are skipped, otherwise overlapping holds would inflate n
    and make the t-stat depend on one episode counted 21 times."""
    p = fetch_funding("BTCUSDT")
    with open(p) as fh:
        prints = json.load(fh)
    kl = crypto_klines()
    if not prints or not kl:
        raise ValueError("Binance funding prints / spot klines unavailable")
    spot = {int(k[0]): float(k[4]) for k in kl}
    times = sorted(spot)
    if not times:
        return []
    trades, busy_until = [], 0
    for x in prints:
        ts = int(x["fundingTime"])
        mark = float(x.get("markPrice") or 0)
        near = min(times, key=lambda t: abs(t - ts))
        if mark <= 0 or near <= busy_until:
            continue
        px = spot[near]
        basis = (mark / px - 1) * 3 * 365 * 100  # 8h prints -> annualised %
        if basis > 25:
            j = times.index(near) + 21  # hold 7 days (21 x 8h)
            if j >= len(times):
                continue
            exit_ts, exit_px = times[j], spot[times[j]]
            trades.append(mk("BTCUSDT", "SHORT", str(dt.datetime.fromtimestamp(near / 1000, dt.timezone.utc)),
                             mark, str(dt.datetime.fromtimestamp(exit_ts / 1000, dt.timezone.utc)),
                             exit_px, "CONVERGENCE", COST_BPS["CRYPTO"]))
            busy_until = exit_ts
    return trades


def _write_json_atomic(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(data, fh)
    os.replace(tmp, path)


def refresh_funding(sym):
    """Refresh the funding cache, keeping all older prints.

    fapi caps one page at 500 prints even when limit=1000 is asked for, so an
    unpaged call covers only ~5.5 months. On 2026-12-18 the cache was rebuilt
    that way and CR-08 lost 2 recent trades (panel freshness regression). Page
    back over the recent window, merge by fundingTime, never shrink the cache
    and never write an empty list over a good one. When fapi is blocked (HTTP
    451 on the runner) and there is no cache yet, use the Vision archive.
    """
    os.makedirs(FUND, exist_ok=True)
    p = os.path.join(FUND, sym + "_funding.json")
    existing = []
    if os.path.exists(p) and os.path.getsize(p) > 2:
        try:
            with open(p) as fh:
                existing = json.load(fh)
        except Exception:
            existing = []
    fresh, start = [], None
    for _ in range(6):
        url = "https://fapi.binance.com/fapi/v1/fundingRate?symbol=%s&limit=1000" % sym
        if start:
            url += "&endTime=%d" % start
        try:
            page = json.loads(_get(url))
        except Exception:
            break
        if not page:
            break
        fresh = page + fresh
        start = page[0]["fundingTime"] - 1
    if not fresh and not existing:
        fresh = _vision_funding(sym)
    by_ts = {int(r["fundingTime"]): r for r in existing}
    for r in fresh:
        by_ts[int(r["fundingTime"])] = r
    merged = [by_ts[k] for k in sorted(by_ts)]
    if merged and len(merged) >= len(existing):
        _write_json_atomic(p, merged)
    return p, len(merged), len(fresh)


def refresh_klines(sym="BTCUSDT", interval="8h", pages=4):
    """Refresh 8h spot klines, keeping older bars and never shrinking."""
    os.makedirs(FUND, exist_ok=True)
    p = os.path.join(FUND, sym + "_" + interval + ".json")
    existing = []
    if os.path.exists(p):
        try:
            with open(p) as fh:
                existing = json.load(fh)
        except Exception:
            existing = []
    fresh, end = [], None
    for _ in range(pages):
        url = "https://api.binance.com/api/v3/klines?symbol=%s&interval=%s&limit=1000" % (sym, interval)
        if end:
            url += "&endTime=%d" % end
        try:
            page = json.loads(_get(url))
        except Exception:
            break
        if not page:
            break
        fresh = page + fresh
        end = page[0][0] - 1
    if not fresh and not existing:
        fresh = _vision_klines(sym, interval)
    by_ts = {int(r[0]): r for r in existing}
    for r in fresh:
        by_ts[int(r[0])] = r
    merged = [by_ts[k] for k in sorted(by_ts)]
    if merged and len(merged) >= len(existing):
        _write_json_atomic(p, merged)
    return p, len(merged), len(fresh)


# -------------------------------------------------------------------- bond
def _as_date(v):
    """ISO day from a panel/WRDS-style stamp (`2005-05-19 04:00:00` -> `2005-05-19`).

    Macro series are keyed by day, the panel carries a midnight timestamp; without
    this every FRED lookup misses and the rule reports n=0 as if there were no
    signal.
    """
    s = str(v or "").strip()
    if len(s) >= 10 and s[4] == "-" and s[7] == "-":
        return s[:10]
    return None


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def panel_bars(sym):
    """(day, entry_px, exit_px) bars for `sym`, resolved through tools/panel_paths.py.

    Two spellings of one instrument can live in data/cache/hub_scan (see the
    module docstring of tools/panel_paths.py: EURUSD=X vs EURUSD_X had 5,971 rows
    against 1,300 and the short one silently ate the in-sample period). Resolve by
    row count instead of building the filename here.

    Columns are read case-insensitively: the yfinance cron writes
    `Date,Adj Close,close,high,low,open,volume`, the close-only backfill writes
    `date,close`. A file without `open` trades close-to-close instead of raising.

    Raises when the panel cannot supply the symbol: a missing feed is a data
    block the hub has to see, not an empty measurement reported as n=0.
    """
    p = panel_file(sym)
    if not p:
        raise FileNotFoundError(
            "no file for %s under %s (tried %s)"
            % (sym, PANEL_DIR,
               ", ".join(os.path.basename(c) for c in panel_candidates(sym))))
    out = []
    with open(p, newline="") as fh:
        for r in csv.DictReader(fh):
            row = {str(k).strip().lower(): v for k, v in r.items()}
            day, close = _as_date(row.get("date")), _num(row.get("close"))
            if day is None or close is None:
                continue
            open_px = _num(row.get("open"))
            out.append((day, close if open_px is None else open_px, close))
    out.sort()
    if len(out) < 2:
        raise ValueError("panel file %s carries %d usable date/close rows"
                         % (os.path.basename(p), len(out)))
    return out


def tlt_bars():
    return panel_bars("TLT")


def _require_overlap(bars, series, label):
    """Refuse to measure a rule whose panel and macro series never line up.

    Empty or date-format-mismatched inputs used to surface as n=0, which reads on
    the hub like "no signal" rather than "no data".
    """
    if not series:
        raise ValueError("%s is empty" % label)
    have = {d for d, _o, _c in bars}
    common = have.intersection(series)
    if not common:
        raise ValueError(
            "%s shares no date with the panel (%s..%s vs %s..%s) - date formats differ"
            % (label, min(have), max(have), min(series), max(series)))


def r_bd02():
    """curve_steepener: 2s10s < 50bps -> long TLT (steepener proxy), else short-duration."""
    curve = fred_series("T10Y2Y")
    bars = tlt_bars()
    _require_overlap(bars, curve, "T10Y2Y")
    trades, i = [], 0
    while i < len(bars) - 22:
        d, o, c = bars[i]
        v = curve.get(d)
        if v is None:
            i += 1
            continue
        side = "LONG" if v < 0.50 else None
        if side is None:
            i += 1
            continue
        j = min(i + 21, len(bars) - 1)
        trades.append(mk("TLT", side, d, o, bars[j][0], bars[j][1], "MONTHLY", COST_BPS["BOND"]))
        i = j + 1
    return trades


def r_bd04():
    """tips_breakeven: 5y breakeven < 2% and rising -> long TIP (proxy: TLT, TIP not cached)."""
    be = fred_series("T10YIE")
    bars = tlt_bars()
    _require_overlap(bars, be, "T10YIE")
    keys = sorted(be)
    prev = {keys[i]: be[keys[i - 1]] for i in range(1, len(keys))}
    trades, i = [], 0
    while i < len(bars) - 22:
        d, o, c = bars[i]
        v, p0 = be.get(d), prev.get(d)
        if v is None or p0 is None or not (v < 2.0 and v > p0):
            i += 1
            continue
        j = min(i + 21, len(bars) - 1)
        trades.append(mk("TLT", "LONG", d, o, bars[j][0], bars[j][1], "MONTHLY", COST_BPS["BOND"]))
        i = j + 1
    return trades


def r_bd08():
    """carry_roll_down: 10y-2y > 100bps -> long TLT (roll-down proxy), monthly."""
    curve = fred_series("T10Y2Y")
    bars = tlt_bars()
    _require_overlap(bars, curve, "T10Y2Y")
    trades, i = [], 0
    while i < len(bars) - 22:
        d, o, c = bars[i]
        v = curve.get(d)
        if v is None or v <= 1.00:
            i += 1
            continue
        j = min(i + 21, len(bars) - 1)
        trades.append(mk("TLT", "LONG", d, o, bars[j][0], bars[j][1], "MONTHLY", COST_BPS["BOND"]))
        i = j + 1
    return trades


def r_bd10():
    """fed_funds_divergence: market path vs Fed - proxy: 2y yield 20d move fade, monthly."""
    two = fred_series("DGS2")
    bars = tlt_bars()
    _require_overlap(bars, two, "DGS2")
    keys = sorted(two)
    chg = {keys[i]: two[keys[i]] - two[keys[i - 20]] for i in range(20, len(keys))}
    trades, i = [], 0
    while i < len(bars) - 22:
        d, o, c = bars[i]
        v = chg.get(d)
        if v is None or abs(v) < 0.25:
            i += 1
            continue
        # market moved the front end >25bps: fade by holding duration the other way
        side = "LONG" if v > 0 else "SHORT"
        j = min(i + 21, len(bars) - 1)
        trades.append(mk("TLT", side, d, o, bars[j][0], bars[j][1], "MONTHLY", COST_BPS["BOND"]))
        i = j + 1
    return trades


# ----------------------------------------------------------------- commodity
def real_yield():
    return fred_series("DFII10")


def r_cm04():
    """gold_real_yield_inverse: 10y real yield 20d change < -20bps -> long GC 1 month."""
    ry = real_yield()
    bars = panel_bars("GC=F")
    _require_overlap(bars, ry, "DFII10")
    keys = sorted(ry)
    chg = {keys[i]: ry[keys[i]] - ry[keys[i - 20]] for i in range(20, len(keys))}
    trades, i = [], 0
    while i < len(bars) - 22:
        d, o, c = bars[i]
        v = chg.get(d)
        if v is None or v >= -0.20:
            i += 1
            continue
        j = min(i + 21, len(bars) - 1)
        trades.append(mk("GC=F", "LONG", d, o, bars[j][0], bars[j][1], "MONTHLY", COST_BPS["COMMODITY"]))
        i = j + 1
    return trades


RULES = [
    ("CR-01", "CRYPTO", "funding_extreme_fade", "Binance funding prints + 8h klines", r_cr01),
    ("CR-08", "CRYPTO", "basis_carry", "proxy: mark vs spot from funding prints", r_cr08),
    ("BD-02", "BOND", "curve_steepener", "FRED T10Y2Y; TLT as the duration leg", r_bd02),
    ("BD-04", "BOND", "tips_breakeven", "FRED T10YIE; TLT proxy for TIP", r_bd04),
    ("BD-08", "BOND", "carry_roll_down", "FRED T10Y2Y; TLT duration leg", r_bd08),
    ("BD-10", "BOND", "fed_funds_divergence", "proxy: FRED DGS2 20d move faded", r_bd10),
    ("CM-04", "COMMODITY", "gold_real_yield_inverse", "FRED DFII10 + GC daily", r_cm04),
]


def _strategy_row(rid, cls, name, note, status, evidence, error=None):
    row = {
        "id": rid, "name": name, "asset_class": cls, "side": "LONG",
        "status": status,
        "rule": name + (" [" + note + "]" if note else ""),
        "data_source": "Binance funding / FRED yield curve / hub_scan panel (free, cached)",
        "cost_bps_rt": COST_BPS.get(cls, 10), "hold": "per registry",
        "required_n": 100,
        "falsifier": "mean net <= 0 at n>=100, or PF < 0.8 at n>=100",
        "evidence": evidence,
        "code_path": "tools/unblock_rules.py",
        "source_doc": "research/theory_registry_2026_12_03.py",
        "bucket": cls,
        "last_marked_at": dt.datetime.now(dt.timezone.utc).isoformat(),
    }
    if error is not None:
        row["error"] = error
    return row


def _rule_result(rid, cls, name, note, fn):
    """One rule's ledger entry and hub row. A rule that cannot measure still gets a row.

    The failure used to be a stdout line plus `continue`, so the committed artifact
    carried three rows where the tool declares seven and nothing downstream could
    tell a vanished rule from a rule that was never written. A rule that cannot
    measure is data: status BLOCKED_ON_DATA, n=0, and the exception text.
    """
    try:
        trades = fn()
    except Exception as e:  # noqa: BLE001 - the row must survive the exception
        error = "%s: %s" % (type(e).__name__, e)
        entry = {"asset_class": cls, "name": name, "note": note,
                 "status": "BLOCKED_ON_DATA", "error": error, "stats": stats([])}
        evidence = {"n": 0, "mean_net_pct": None, "t": None, "pf": None, "wr": None,
                    "window": "no data", "trades": [], "error": error}
        print(f"  {rid:6s} BLOCKED_ON_DATA {error}")
        return entry, _strategy_row(rid, cls, name, note, "BLOCKED_ON_DATA", evidence,
                                    error=error)

    trades.sort(key=lambda r: r["entry_ts"])
    st = stats(trades)
    entry = {"asset_class": cls, "name": name, "note": note, "status": "OBSERVE",
             "error": None, "stats": st, "trades": trades}
    evidence = {"n": st["n"], "mean_net_pct": st["mean_net_pct"], "t": st["t"],
                "pf": st["pf"], "wr": st["wr"],
                "window": (f"{trades[0]['entry_ts']}..{trades[-1]['exit_ts']}"
                           if trades else "no trades"),
                "trades": trades}
    print(f"  {rid:6s} {cls:9s} n={st['n']:4d} mean={str(st['mean_net_pct']):>9s} "
          f"t={str(st['t']):>6s} pf={str(st['pf']):>5s} wr={str(st['wr']):>5s}")
    return entry, _strategy_row(rid, cls, name, note, "OBSERVE", evidence)


def run_rules(rules=None):
    """Measure every declared rule; returns (ledger document, submission rows).

    Invariant, enforced below and asserted in tests: len(doc["rules"]) == len(rules).
    """
    rules = RULES if rules is None else rules
    doc = {"generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
           "protocol": "strategy-record/v1", "tier": "BACKTEST",
           "engine": "tools/unblock_rules.py",
           "note": "Rules that were BLOCKED_ON_DATA measured on free public feeds "
                   "(Binance funding, FRED yield curve, hub_scan daily panel). "
                   "Proxies are named per rule; a rule that cannot measure is kept "
                   "as BLOCKED_ON_DATA with its error instead of being dropped.",
           "rules": {}}
    strategies = []
    for rid, cls, name, note, fn in rules:
        entry, strategy = _rule_result(rid, cls, name, note, fn)
        doc["rules"][rid] = entry
        strategies.append(strategy)
    if len(doc["rules"]) != len(rules):
        raise RuntimeError("emitted %d rule rows for %d declared rules"
                           % (len(doc["rules"]), len(rules)))
    return doc, strategies


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-fetch", action="store_true")
    ap.parse_args()  # accepted for CLI compatibility; feeds are cached on first fetch
    doc, strategies = run_rules()
    os.makedirs(os.path.dirname(OUT_LEDGER), exist_ok=True)
    with open(OUT_LEDGER, "w") as fh:
        json.dump(doc, fh, indent=1)
    for _s in strategies:
        _s.setdefault("data_kind", "BACKTEST-DAILY")
    sub = {"agent": "buffy", "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
           "protocol": "strategy-record/v1",
           "notes": "previously-blocked rules measured on free feeds (BACKTEST, proxies named)",
           "strategies": strategies}
    with open(OUT_SUB, "w") as fh:
        json.dump(sub, fh, indent=2)
    print("wrote", OUT_LEDGER)
    print("wrote", OUT_SUB)
    print("%d rules emitted" % len(doc["rules"]))


if __name__ == "__main__":
    main()
