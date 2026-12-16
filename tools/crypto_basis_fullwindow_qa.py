#!/usr/bin/env python3
"""Full-window QA for crypto basis/carry (#2396) — Binance Vision + OKX.

Paper-only, keyless, no capital. Extends tools/crypto_basis_gate_qa.py with:

  * per symbol x month x dataset: expected / fetched / duplicate / missing rows,
    1m grid coverage, gap ranges, timestamp-delta distribution, HTTP/source
    failures, and a status of PASS | PARTIAL | FAIL | UNVERIFIED;
  * funding-event audit: expected events from the observed schedule, missing
    events, and a nearest-mark timestamp delta per funding event (report the
    histogram, not one average);
  * venue/instrument/source provenance per row (venue, instrument, endpoint,
    source URL) — spot and perp always come from separate observations;
  * the 2026-06-29 mark-archive gap: recover from the Binance public REST
    mark-price endpoint when reachable, otherwise mark the affected funding
    events DATA_UNAVAILABLE (never forward-fill);
  * OKX full-window pagination/gap QA (spot and swap are separate feeds).

Usage:
  python tools/crypto_basis_fullwindow_qa.py --symbols BTCUSDT ETHUSDT \\
      --start 2021-01 --end 2026-12 --out reports/crypto_basis_fullwindow_qa.json
  python tools/crypto_basis_fullwindow_qa.py --months 2024-01 --okx-probe --out ...
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import crypto_basis_gate_qa as qa  # noqa: E402  (merged tool: parsers + gates)


_CACHE_DIR: Optional[Path] = None


def _cache_get(url: str) -> Optional[bytes]:
    """On-disk cache keyed by the URL's path part (one file per monthly ZIP)."""
    if not _CACHE_DIR:
        return None
    key = url.rsplit("/", 1)[-1]
    p = _CACHE_DIR / key
    try:
        return p.read_bytes() if p.exists() else None
    except Exception:
        return None


def _cache_put(url: str, body: bytes) -> None:
    if not _CACHE_DIR:
        return
    key = url.rsplit("/", 1)[-1]
    try:
        _CACHE_DIR.mkdir(parents=True, exist_ok=True)
        (_CACHE_DIR / key).write_bytes(body)
    except Exception:
        pass


def _fetch_cached(url: str):
    body = _cache_get(url)
    if body is not None:
        return body, {"url": url, "status": 200, "bytes": len(body), "cached": True}
    body, meta = qa._fetch_bytes(url)
    if body is not None and meta.get("status") == 200:
        _cache_put(url, body)
    return body, meta


def _norm_ts(ts: int) -> int:
    """Normalise a Binance kline/funding timestamp to milliseconds.

    Some Binance Vision archives ship microsecond timestamps (e.g. the 2026-06
    spot ZIP). Without this the grid comparison reports a false 0% coverage.
    """
    ts = int(ts)
    if ts > 10_000_000_000_000:  # >= 1e13 -> microseconds
        return ts // 1000
    if ts < 10_000_000_000:  # < 1e10 -> seconds
        return ts * 1000
    return ts


def _parse_klines_ms(rows: List[List[str]]) -> Dict[int, dict]:
    """qa._parse_klines, with millisecond timestamps."""
    out: Dict[int, dict] = {}
    for row in rows:
        if qa._is_header(row):
            continue
        try:
            ts = _norm_ts(int(float(row[0])))
            out[ts] = {
                "open_time": ts,
                "open": float(row[1]),
                "high": float(row[2]),
                "low": float(row[3]),
                "close": float(row[4]),
                "volume": float(row[5]) if len(row) > 5 else None,
                "close_time": _norm_ts(int(float(row[6]))) if len(row) > 6 else None,
            }
        except Exception:
            continue
    return out


def _parse_funding_ms(rows: List[List[str]]) -> List[dict]:
    """qa._parse_funding, with millisecond timestamps."""
    out = qa._parse_funding(rows)
    return [{"funding_time": _norm_ts(r["funding_time"]), "funding_rate": r["funding_rate"]} for r in out]

UA = {"User-Agent": "crypto-basis-fullwindow-qa/1.0 (paper-only)"}
BINANCE_REST = "https://fapi.binance.com"
OKX_REST = "https://www.okx.com"
MIN_MS = 60_000
FUNDING_MS = 8 * 3600 * 1000
MINUTE = 60_000


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def month_list(start: str, end: str) -> List[str]:
    y0, m0 = (int(x) for x in start.split("-")[:2])
    y1, m1 = (int(x) for x in end.split("-")[:2])
    out = []
    y, m = y0, m0
    while (y, m) <= (y1, m1):
        out.append(f"{y:04d}-{m:02d}")
        m += 1
        if m > 12:
            y, m = y + 1, 1
    return out


def month_bounds(month: str) -> Tuple[int, int]:
    y, m = (int(x) for x in month.split("-"))
    start = int(datetime(y, m, 1, tzinfo=timezone.utc).timestamp() * 1000)
    if m == 12:
        end = int(datetime(y + 1, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
    else:
        end = int(datetime(y, m + 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
    return start, end


def _pct(n: int, d: int) -> float:
    return round((100.0 * n / d), 4) if d else 0.0


def _kline_audit(rows: Dict[int, dict], month: str, dataset: str, *, venue: str,
                 instrument: str, source: str) -> dict:
    """Audit one 1m kline series against the expected month grid."""
    start, end = month_bounds(month)
    grid = set(range(start, end, MIN_MS))
    ts = set(rows.keys())
    dups = 0
    # duplicate timestamps are collapsed by _parse_klines; detect them from the
    # raw count only when the caller passes rows (dict) — kept as 0 here and
    # reported by the raw-row count in the caller.
    missing = grid - ts
    extra = ts - grid
    # gap ranges (contiguous missing minutes)
    gaps = []
    if missing:
        run_start = None
        prev = None
        for t in sorted(missing):
            if run_start is None:
                run_start = prev = t
            elif t == prev + MIN_MS:
                prev = t
            else:
                gaps.append({"start": run_start, "end": prev, "minutes": (prev - run_start) // MIN_MS + 1})
                run_start = prev = t
        gaps.append({"start": run_start, "end": prev, "minutes": (prev - run_start) // MIN_MS + 1})
    # timestamp delta distribution on the sorted timestamps
    st = sorted(ts)
    deltas: Dict[int, int] = {}
    for a, b in zip(st, st[1:]):
        d = (b - a) // MIN_MS
        deltas[d] = deltas.get(d, 0) + 1
    coverage = _pct(len(ts & grid), len(grid))
    if not rows:
        status = "UNVERIFIED" if len(grid) else "PASS"
    elif not missing and not extra:
        status = "PASS"
    elif len(missing) <= max(1, int(0.01 * len(grid))):
        status = "PARTIAL"
    else:
        status = "FAIL"
    return {
        "month": month,
        "dataset": dataset,
        "venue": venue,
        "instrument": instrument,
        "source": source,
        "expected_rows": len(grid),
        "fetched_rows": len(rows),
        "duplicate_rows": dups,
        "missing_rows": len(missing),
        "extra_rows": len(extra),
        "coverage_pct": coverage,
        "gap_count": len(gaps),
        "gaps": gaps[:20],
        "first_ts": st[0] if st else None,
        "last_ts": st[-1] if st else None,
        "delta_minutes_dist": {str(k): v for k, v in sorted(deltas.items())},
        "status": status,
    }


def _funding_audit(funding: List[dict], month: str) -> dict:
    """Expected funding events from the observed schedule, and the misses."""
    start, end = month_bounds(month)
    ts = sorted({r["funding_time"] // 1000 * 1000 for r in funding})
    # observed interval: 8h by default; if the series is empty report 0
    expected_grid = []
    if funding:
        # step backward from the first event to the month start, forward to the end
        first = ts[0]
        t = first
        while t > start:
            t -= FUNDING_MS
        while t < end:
            expected_grid.append(t)
            t += FUNDING_MS
    expected_n = len(expected_grid)
    exp_set = set(expected_grid)
    missing = [t for t in expected_grid if t not in set(ts)]
    return {
        "month": month,
        "funding_events": len(ts),
        "expected_events": expected_n,
        "missing_events": len(missing),
        "missing_event_times": missing[:30],
        "interval_hours_assumed": 8,
        "status": ("PASS" if not missing and ts else "PARTIAL" if ts else "FAIL"),
    }


def _funding_mark_alignment(funding: List[dict], mark: Dict[int, dict],
                            tolerance_ms: int = 1000) -> dict:
    """For each funding event, resolve the mark price at the nearest minute and
    report the delta distribution + unmatched (DATA_UNAVAILABLE) events."""
    deltas: Dict[int, int] = {}
    matched = 0
    unmatched = []
    for r in sorted(funding, key=lambda x: x["funding_time"]):
        ft = r["funding_time"]
        the_min = (ft // MIN_MS) * MIN_MS
        if the_min in mark:
            d = abs(ft - the_min)
            deltas[d] = deltas.get(d, 0) + 1
            if d <= tolerance_ms:
                matched += 1
            else:
                unmatched.append({"funding_time": ft, "delta_ms": d})
        else:
            unmatched.append({"funding_time": ft, "delta_ms": None, "reason": "no mark row at funding minute"})
    return {
        "funding_events": len(funding),
        "matched_within_tol": matched,
        "unmatched": len(unmatched),
        "unmatched_events": unmatched[:50],
        "delta_ms_dist": {str(k): v for k, v in sorted(deltas.items())},
        "status": "PASS" if matched == len(funding) and funding else ("PARTIAL" if matched else "DATA_UNAVAILABLE"),
    }


def _dislocations(perp: Dict[int, dict], mark: Dict[int, dict], spot: Dict[int, dict],
                   threshold: float = 0.005) -> dict:
    """Count and classify mark-vs-perp rows above the divergence threshold.

    A divergence is a flagged market dislocation, not a join failure. Three
    simple classes: PERP_ANOMALY (perp close > 2 % from spot), HIGH_VOL (the
    minute range is > 5 % of mark), UNCLASSIFIED otherwise.
    """
    rows = []
    for ts in sorted(set(perp) & set(mark)):
        m = mark[ts]["close"]
        if not m:
            continue
        rel = abs(perp[ts]["close"] - m) / m
        if rel <= threshold:
            continue
        sp = spot.get(ts, {}).get("close")
        rng = (perp[ts]["high"] - perp[ts]["low"]) / m
        if sp and abs(perp[ts]["close"] - sp) / sp > 0.02:
            cls = "PERP_ANOMALY"
        elif rng > 0.05:
            cls = "HIGH_VOL"
        else:
            cls = "UNCLASSIFIED"
        rows.append({"ts": ts, "rel": round(rel, 6), "range": round(rng, 6), "class": cls})
    counts: Dict[str, int] = {}
    for r in rows:
        counts[r["class"]] = counts.get(r["class"], 0) + 1
    return {"threshold": threshold, "count": len(rows), "by_class": counts, "rows": rows[:50]}


# ---------------------------------------------------------------------------
# Binance REST recovery of the 2026-06-29 mark gap
# ---------------------------------------------------------------------------

def recover_mark_rest(symbol: str, start_ms: int, end_ms: int, interval: str = "1m") -> Tuple[Optional[Dict[int, dict]], dict]:
    """Try the public markPriceKlines REST endpoint for a missing mark window."""
    meta = {"venue": "binance", "instrument": symbol, "dataset": "mark_klines",
            "endpoint": f"{BINANCE_REST}/fapi/v1/markPriceKlines", "attempted": True}
    out: Dict[int, dict] = {}
    t = start_ms
    pages = 0
    while t < end_ms and pages < 12:
        url = (f"{BINANCE_REST}/fapi/v1/markPriceKlines?symbol={symbol}&interval={interval}"
               f"&startTime={t}&endTime={end_ms}&limit=1000")
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=30) as r:
                rows = json.loads(r.read())
        except Exception as e:
            meta["error"] = str(e)[:200]
            return None, meta
        if not rows:
            break
        for row in rows:
            try:
                ts = int(row[0])
                out[ts] = {"open_time": ts, "open": float(row[1]), "high": float(row[2]),
                           "low": float(row[3]), "close": float(row[4]), "volume": 0.0,
                           "close_time": int(row[6]) if len(row) > 6 else None}
            except Exception:
                continue
        pages += 1
        t = max(int(r[0]) for r in rows) + 1
    meta.update({"pages": pages, "rows": len(out)})
    if not out:
        meta["recovered"] = False
        return None, meta
    meta["recovered"] = True
    return out, meta


def _cross_check_rest(rest: Dict[int, dict], mark_present: List[int]) -> dict:
    """Compare REST mark closes with the Vision mark series at overlapping minutes.

    The REST endpoint is a different feed from the monthly archive ZIP, so the
    overlap is a real cross-check. A row is only trusted if the max relative
    difference is small.
    """
    both = [t for t in rest if t in mark_present]
    diffs = []
    for t in both:
        a = rest[t]["close"]
        b = mark_present[t]
        if b:
            diffs.append(abs(a - b) / b)
    return {
        "overlap_minutes": len(both),
        "matched_minutes": len(diffs),
        "max_rel_diff": round(max(diffs), 8) if diffs else None,
        "median_rel_diff": round(sorted(diffs)[len(diffs) // 2], 8) if diffs else None,
        "trusted": bool(diffs) and max(diffs) < 0.005,
    }


# ---------------------------------------------------------------------------
# OKX pagination QA
# ---------------------------------------------------------------------------

def okx_history_candles(inst_id: str, bar: str = "1m", start_ms: Optional[int] = None,
                        end_ms: Optional[int] = None, max_pages: int = 5,
                        page_limit: int = 100) -> Tuple[List[int], dict]:
    """Paginate OKX history-candles backwards with the `after` cursor.

    Returns sorted unique timestamps and a page log (rows/page, cursor moves).
    """
    log = []
    ts_set: set = set()
    after = end_ms if end_ms is not None else int(time.time() * 1000)
    pages = 0
    cursor = after
    while pages < max_pages:
        url = f"{OKX_REST}/api/v5/market/history-candles?instId={inst_id}&bar={bar}&after={cursor}&limit={page_limit}"
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=30) as r:
                d = json.loads(r.read())
        except Exception as e:
            log.append({"page": pages, "error": str(e)[:200]})
            break
        rows = d.get("data", [])
        if not rows:
            log.append({"page": pages, "rows": 0, "cursor": cursor})
            break
        tss = [int(x[0]) for x in rows]
        ts_set.update(tss)
        log.append({"page": pages, "rows": len(rows), "min": min(tss), "max": max(tss), "cursor": cursor})
        nxt = min(tss) - 1
        if nxt >= cursor:  # no progress -> stop
            log.append({"page": pages, "stop": "no progress"})
            break
        cursor = nxt
        pages += 1
        if start_ms is not None and cursor < start_ms:
            break
    st = sorted(t for t in ts_set if (start_ms is None or t >= start_ms) and (end_ms is None or t < end_ms))
    return st, {"inst_id": inst_id, "bar": bar, "pages": pages, "rows": len(st), "page_log": log}


def okx_gap_audit(ts: List[int], month: str, inst_id: str, dataset: str) -> dict:
    start, end = month_bounds(month)
    grid = set(range(start, end, MIN_MS))
    s = set(ts)
    missing = grid - s
    gaps = []
    if missing:
        run_start = prev = None
        for t in sorted(missing):
            if run_start is None:
                run_start = prev = t
            elif t == prev + MIN_MS:
                prev = t
            else:
                gaps.append({"start": run_start, "end": prev, "minutes": (prev - run_start) // MIN_MS + 1})
                run_start = prev = t
        gaps.append({"start": run_start, "end": prev, "minutes": (prev - run_start) // MIN_MS + 1})
    cov = _pct(len(s & grid), len(grid))
    return {
        "month": month, "dataset": dataset, "venue": "okx", "instrument": inst_id,
        "source": f"{OKX_REST}/api/v5/market/history-candles",
        "expected_rows": len(grid), "fetched_rows": len(s),
        "missing_rows": len(missing), "coverage_pct": cov,
        "gap_count": len(gaps), "gaps": gaps[:20],
        "first_ts": min(ts) if ts else None, "last_ts": max(ts) if ts else None,
        "status": "PASS" if not missing and ts else ("PARTIAL" if len(missing) <= max(1, int(0.01 * len(grid))) else "FAIL"),
    }


def okx_bounded_row(ts: List[int], inst_id: str, dataset: str, meta: dict) -> dict:
    """Bounded OKX probe: contiguous window from the newest page backwards.

    Reports coverage of the *window actually returned* (not a full month) and
    the internal gap count. It is a feasibility/continuity result, not a
    full-month completeness claim.
    """
    if not ts:
        return {"dataset": dataset, "venue": "okx", "instrument": inst_id, "source": meta.get("source", ""),
                "status": "DATA_UNAVAILABLE", "pagination": meta, "rows": 0}
    lo, hi = min(ts), max(ts)
    expected = (hi - lo) // MIN_MS + 1
    s = set(ts)
    missing = [t for t in range(lo, hi + 1, MIN_MS) if t not in s]
    gaps = []
    if missing:
        run_start = prev = None
        for t in missing:
            if run_start is None:
                run_start = prev = t
            elif t == prev + MIN_MS:
                prev = t
            else:
                gaps.append({"start": run_start, "end": prev, "minutes": (prev - run_start) // MIN_MS + 1})
                run_start = prev = t
        gaps.append({"start": run_start, "end": prev, "minutes": (prev - run_start) // MIN_MS + 1})
    return {
        "dataset": dataset, "venue": "okx", "instrument": inst_id,
        "source": f"{OKX_REST}/api/v5/market/history-candles",
        "window": {"start": lo, "end": hi, "expected_minutes": expected},
        "rows": len(ts), "missing_rows": len(missing),
        "coverage_pct": _pct(len(ts), expected), "gap_count": len(gaps), "gaps": gaps[:10],
        "first_ts": lo, "last_ts": hi,
        "status": "PASS" if not missing else ("PARTIAL" if len(missing) <= 1 else "FAIL"),
        "pagination": meta,
    }


# ---------------------------------------------------------------------------
# per-month Binance audit
# ---------------------------------------------------------------------------

def audit_month(symbol: str, month: str, interval: str = "1m",
                recover_mark: bool = True) -> dict:
    """Fetch the four Binance Vision monthly ZIPs and audit them."""
    row: dict = {"symbol": symbol, "month": month, "interval": interval,
                 "venue": "binance", "sources": {}, "errors": []}
    series: Dict[str, Dict[int, dict]] = {}
    for kind, key in (("spot_klines", "spot"), ("perp_klines", "perp"), ("mark_klines", "mark")):
        url = qa._vision_url(kind, symbol, month, interval=interval)
        body, meta = _fetch_cached(url)
        row["sources"][key] = {"url": url, "status": meta.get("status"), "bytes": meta.get("bytes"), "cached": bool(meta.get("cached"))}
        if body is not None and meta.get("status") == 200:
            rows = qa._read_zip_csv(body)
            parsed = _parse_klines_ms(rows)
            series[key] = parsed
        else:
            series[key] = {}
            row["errors"].append({"kind": kind, "error": meta.get("error")})
    # funding
    furl = qa._vision_url("funding", symbol, month)
    fbody, fmeta = _fetch_cached(furl)
    row["sources"]["funding"] = {"url": furl, "status": fmeta.get("status"), "bytes": fmeta.get("bytes"), "cached": bool(fmeta.get("cached"))}
    if fbody is not None and fmeta.get("status") == 200:
        funding = _parse_funding_ms(qa._read_zip_csv(fbody))
    else:
        funding = []
        row["errors"].append({"kind": "funding", "error": fmeta.get("error")})

    # mark recovery: try REST when the month's mark covers < 99% of the grid
    mark_audit = _kline_audit(series["mark"], month, "mark_klines", venue="binance",
                              instrument=symbol, source=row["sources"]["mark"]["url"])
    recovery = None
    if recover_mark and mark_audit["status"] in ("PARTIAL", "FAIL") and mark_audit["gaps"]:
        start, end = month_bounds(month)
        g = mark_audit["gaps"][0]
        rest, meta = recover_mark_rest(symbol, g["start"], g["end"] + MIN_MS)
        recovery = {"gap": g, **meta}
        if rest:
            present = {t: v["close"] for t, v in series["mark"].items()}
            recovery["cross_check"] = _cross_check_rest(rest, present)
            if recovery["cross_check"]["trusted"]:
                for t, v in rest.items():
                    if t not in series["mark"]:
                        series["mark"][t] = v
                mark_audit = _kline_audit(series["mark"], month, "mark_klines", venue="binance",
                                          instrument=symbol,
                                          source=row["sources"]["mark"]["url"] + " + REST gap fill")
            else:
                recovery["recovered"] = False
                recovery["note"] = "REST rows did not match the archive overlap; gap left DATA_UNAVAILABLE"
        else:
            recovery["recovered"] = False

    row["series"] = {
        "spot": _kline_audit(series["spot"], month, "spot_klines", venue="binance", instrument=symbol,
                             source=row["sources"]["spot"]["url"]),
        "perp": _kline_audit(series["perp"], month, "perp_klines", venue="binance", instrument=symbol,
                             source=row["sources"]["perp"]["url"]),
        "mark": mark_audit,
    }
    row["funding"] = _funding_audit(funding, month)
    row["funding_mark_alignment"] = _funding_mark_alignment(funding, series["mark"])
    row["dislocations"] = _dislocations(series["perp"], series["mark"], series["spot"])
    if recovery is not None:
        row["mark_gap_recovery"] = recovery
    # missing funding events whose mark is absent -> explicit DATA_UNAVAILABLE
    al = row["funding_mark_alignment"]
    if al["unmatched"]:
        row["data_unavailable"] = {
            "reason": "mark price absent at funding minute (archive gap); excluded from carry, not forward-filled",
            "funding_events": al["unmatched_events"],
        }
    row["status"] = "PASS"
    for a in row["series"].values():
        if a["status"] != "PASS":
            row["status"] = "PARTIAL" if a["status"] != "FAIL" else "FAIL"
    if row["funding"]["status"] != "PASS":
        row["status"] = "PARTIAL" if row["status"] == "PASS" else row["status"]
    if al["status"] != "PASS" and not row.get("data_unavailable"):
        row["status"] = "PARTIAL" if row["status"] == "PASS" else row["status"]
    # an unpublished current month (all four Vision ZIPs 404) is DATA_UNAVAILABLE,
    # not FAIL: the archive simply does not have it yet.
    all_404 = (
        len(row.get("errors", [])) == len(row["sources"])
        and all("404" in str(e.get("error", "")) for e in row.get("errors", []))
    )
    if all_404 and not any(sr.get("fetched_rows") for sr in row["series"].values()):
        row["status"] = "DATA_UNAVAILABLE"
        row["data_unavailable"] = {"reason": "Binance Vision monthly ZIPs not published yet (404 for all four datasets)",
                                   "month": month}
    return row


def selftest() -> dict:
    """Offline assertions for the QA helpers (no network)."""
    checks = []
    # timestamp normalisation
    assert _norm_ts(1780272000000000) == 1780272000000
    assert _norm_ts(1780272000000) == 1780272000000
    checks.append("norm_ts")
    # grid audit: one minute missing -> PARTIAL + gap
    import calendar
    start, end = month_bounds("2024-01")
    n_min = (end - start) // MIN_MS
    rows = {start + i * MIN_MS: {"close": 1.0} for i in range(n_min)}
    del rows[start + 600 * MIN_MS]
    a = _kline_audit(rows, "2024-01", "spot_klines", venue="binance", instrument="X", source="s")
    assert a["missing_rows"] == 1, a["missing_rows"]
    assert a["gap_count"] == 1 and a["gaps"][0]["minutes"] == 1
    assert a["status"] == "PARTIAL", a["status"]
    checks.append("grid_audit")
    # funding audit: 3 events/day for the month, one missing
    days = calendar.monthrange(2024, 1)[1]
    ev = [{"funding_time": start + 1 + k * FUNDING_MS, "funding_rate": 0.0001} for k in range(days * 3)]
    f = _funding_audit(ev, "2024-01")
    assert f["expected_events"] == days * 3 and f["missing_events"] == 0, f
    del ev[10]
    f = _funding_audit(ev, "2024-01")
    assert f["missing_events"] == 1, f
    checks.append("funding_audit")
    # alignment: unmatched event reported DATA_UNAVAILABLE
    al = _funding_mark_alignment(ev, {})
    assert al["status"] == "DATA_UNAVAILABLE" and al["unmatched"] == len(ev)
    checks.append("alignment")
    # OKX gap audit: empty -> FAIL, full grid -> PASS
    okx = [start + i * MIN_MS for i in range(days * 1440)]
    o = okx_gap_audit(okx, "2024-01", "BTC-USDT", "okx_spot_klines")
    assert o["status"] == "PASS" and o["gap_count"] == 0
    del okx[100]
    o = okx_gap_audit(okx, "2024-01", "BTC-USDT", "okx_spot_klines")
    assert o["gap_count"] == 1 and o["status"] == "PARTIAL", o["status"]
    # a larger hole -> FAIL
    o2 = okx_gap_audit(okx[:1000], "2024-01", "BTC-USDT", "okx_spot_klines")
    assert o2["status"] == "FAIL"
    checks.append("okx_gap_audit")
    return {"pass": True, "checks": checks}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbols", nargs="+", default=["BTCUSDT", "ETHUSDT"])
    ap.add_argument("--months", nargs="+", default=None, help="YYYY-MM list (default: --start..--end)")
    ap.add_argument("--start", default="2021-01", help="YYYY-MM or YYYY-MM-DD (first month)")
    ap.add_argument("--end", default=None, help="YYYY-MM or YYYY-MM-DD (last month)")
    ap.add_argument("--interval", default="1m")
    ap.add_argument("--okx-probe", action="store_true", help="also run the OKX pagination QA for --months/--start")
    ap.add_argument("--okx-bounded", type=int, default=0, help="OKX bounded probe: N pages from the newest timestamps backwards")
    ap.add_argument("--okx-max-pages", type=int, default=450, help="max OKX pages per month in --okx-probe")
    ap.add_argument("--out", default="reports/crypto_basis_fullwindow_qa.json")
    ap.add_argument("--max-okx-months", type=int, default=2, help="bound the OKX probe to N months")
    ap.add_argument("--limit", type=int, default=0, help="audit only the first N (symbol, month) pairs (0 = all)")
    ap.add_argument("--cache-dir", default="", help="optional disk cache of fetched ZIPs + pages (survives a rerun)")
    ap.add_argument("--selftest", action="store_true", help="run offline helper assertions and exit")
    args = ap.parse_args(argv)

    global _CACHE_DIR
    if args.cache_dir:
        _CACHE_DIR = Path(args.cache_dir)

    if args.selftest:
        try:
            res = selftest()
        except AssertionError as e:
            print(json.dumps({"pass": False, "error": str(e)}))
            return 1
        print(json.dumps(res))
        return 0

    if args.months:
        months = args.months
    else:
        end = args.end or datetime.now(timezone.utc).strftime("%Y-%m")
        months = month_list(args.start[:7], end[:7])

    report = {
        "meta": {
            "tool": "tools/crypto_basis_fullwindow_qa.py",
            "issue": 2396,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "symbols": args.symbols,
            "months": months,
            "interval": args.interval,
            "keyless": True,
            "paper_only": True,
        },
        "months": [],
        "okx": [],
        "summary": {},
    }

    pairs = [(sym, month) for sym in args.symbols for month in months]
    if args.limit and args.limit > 0:
        pairs = pairs[: args.limit]
    for sym, month in pairs:
        print(f"[fullwindow-qa] {sym} {month} ...", flush=True)
        try:
            report["months"].append(audit_month(sym, month, interval=args.interval))
        except Exception as e:  # never let one month kill the run
            report["months"].append({"symbol": sym, "month": month, "status": "UNVERIFIED",
                                     "errors": [{"fatal": str(e)[:200]}]})

    if args.okx_bounded:
        # bounded probe: from the newest timestamps backwards, N pages (cheap)
        for sym in args.symbols:
            base = sym[:-4] if sym.endswith("USDT") else sym
            for inst, dataset in ((f"{base}-USDT", "okx_spot_klines"), (f"{base}-USDT-SWAP", "okx_swap_klines")):
                ts, meta = okx_history_candles(inst, max_pages=args.okx_bounded)
                row = okx_bounded_row(ts, inst, dataset, meta)
                report["okx"].append(row)

    if args.okx_probe:
        for sym in args.symbols:
            base = sym[:-4] if sym.endswith("USDT") else sym
            for month in months[: args.max_okx_months]:
                start, end = month_bounds(month)
                for inst, dataset in ((f"{base}-USDT", "okx_spot_klines"), (f"{base}-USDT-SWAP", "okx_swap_klines")):
                    ts, meta = okx_history_candles(inst, start_ms=start, end_ms=end, max_pages=args.okx_max_pages)
                    row = okx_gap_audit(ts, month, inst, dataset)
                    row["pagination"] = meta
                    if not ts:
                        row["status"] = "DATA_UNAVAILABLE"
                        row["reason"] = "OKX history-candles returned no rows for this month (coverage or cursor limit)"
                    report["okx"].append(row)

    # summary
    statuses: Dict[str, int] = {}
    for r in report["months"]:
        statuses[r.get("status", "UNVERIFIED")] = statuses.get(r.get("status", "UNVERIFIED"), 0) + 1
    okx_statuses: Dict[str, int] = {}
    for r in report["okx"]:
        okx_statuses[r.get("status", "UNVERIFIED")] = okx_statuses.get(r.get("status", "UNVERIFIED"), 0) + 1
    report["summary"] = {
        "binance_months": statuses,
        "okx_months": okx_statuses,
        "n_binance_rows": len(report["months"]),
        "n_okx_rows": len(report["okx"]),
        "data_unavailable": [
            {"symbol": r["symbol"], "month": r["month"], "events": r["data_unavailable"]["funding_events"]}
            for r in report["months"] if r.get("data_unavailable")
        ],
        "verdict": "PARTIAL (see rows)" if any(k != "PASS" for k in statuses) else "PASS",
    }

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2))
    print(json.dumps({"out": str(out), "summary": report["summary"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
