#!/usr/bin/env python3
"""forward_refresh.py — daily forward-book refresh / marker (restored 2026-12-04).

Recomputed unrealized marks for every OPEN FORWARD pick in forward_book.json
against the LATEST CACHED daily bar, appends one snapshot to marks_log, prints a
one-line summary. Real cached data only — never fabricated:

  * cached lookup order: local tools/hermes_oos_hunt cache (ooshunt/<CLS>/<SYM>.csv)
    first; if the symbol is not cached locally, fall back to the host's hub_scan
    cache over ssh (eltonsgx10:/home/eaguiar2015/findtorontoevents_antigravity.ca/
    data/cache/hub_scan/<SYM>_1d.csv).
  * if the last cached bar cannot be resolved -> MISSING_DATA line, book unchanged
    (exit 2). No synthetic fills, ever.
  * idempotent: if the latest marks_log snapshot already covers the same mark_date
    for the same (strategy, symbol) set, a duplicate snapshot is NOT appended.
  * entry reference: pick["entry_px"] (or pick["entry_basket_ref"] for baskets).
    Basket picks (FOREX-F3) are marked as the equal-weight mean of USD-per-base
    legs; legs without a cached bar are excluded and reported.

Usage: python3 forward_refresh.py
Print contract: FORWARD_REFRESH_OK <mark_date> avg_unrealized=% n=<marks> (cron greps).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BOOK = os.path.join(HERE, "forward_book.json")

# local ooshunt cache: ooshunt/<CLS>/<SYM>.csv
LOCAL_CACHE = os.path.join(os.path.dirname(HERE), "..", "data", "cache", "ooshunt")
LOCAL_CACHE = os.path.abspath(LOCAL_CACHE)

# host hub_scan cache (ssh)
HOST = "eltonsgx10"
HOST_HUB = "/home/eaguiar2015/findtorontoevents_antigravity.ca/data/cache/hub_scan"
SSH_TMPL = (
    "ssh -o BatchMode=yes -o ConnectTimeout=15 {host} "
    "'cat {path}'"
)


def _local_csv(cls, sym):
    return os.path.join(LOCAL_CACHE, cls, f"{sym}.csv")


def _read_local(path):
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def _ssh_exe():
    """Absolute ssh binary. On this host a packaged-app ssh on PATH
    (WindowsApps/.../usr/bin/ssh.EXE) fails with WinError 5 -> use the real
    OpenSSH client when present."""
    import shutil as _sh
    cands = [os.environ.get("FORWARD_SSH"),
             r"C:/Windows/System32/OpenSSH/ssh.exe",
             "/usr/bin/ssh",
             _sh.which("ssh")]
    for c in cands:
        if c and os.path.exists(c) and "WindowsApps" not in c:
            return c
    return "ssh"


def _read_host(sym):
    # hub_scan names: <SYM>_1d.csv (forward slash — remote Linux path)
    path = f"{HOST_HUB}/{sym}_1d.csv"
    args = [_ssh_exe(), "-o", "BatchMode=yes", "-o", "ConnectTimeout=15",
            HOST, f"cat {path}"]
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=60)
    except Exception as exc:            # never let the marker die on a transport error
        print(f"HOST_READ_FAIL {sym}: {exc}", file=sys.stderr)
        return None
    if r.returncode != 0 or not r.stdout.strip():
        if r.stderr.strip():
            print(f"HOST_READ_FAIL {sym}: {r.stderr.strip()[:160]}", file=sys.stderr)
        return None
    return r.stdout


def _last_close_from_csv(csv_text, sym):
    """Return (last_date_str, last_close_float) from a yfinance-style CSV:
    header row with 'Date' and a close-ish column; last non-empty row."""
    import csv as _csv
    import io
    if not csv_text:
        return None, None
    rows = list(_csv.reader(io.StringIO(csv_text)))
    if len(rows) < 2:
        return None, None
    header = [h.strip().lower() for h in rows[0]]
    for col in ("close", "adj close", "adj_close"):
        if col in header:
            ci = header.index(col)
            break
    else:
        return None, None
    di = header.index("date") if "date" in header else 0
    # last non-empty close
    for row in reversed(rows[1:]):
        if len(row) <= ci:
            continue
        raw = row[ci].strip()
        if not raw:
            continue
        try:
            val = float(raw)
        except ValueError:
            continue
        return row[di].strip(), val
    return None, None


# F3 basket: ccy code -> (pair name in host hub_scan, is_USD_base)
# file close is base-per-USD when USD is base -> USD-per-base = 1/close
BASKET_PAIRS = {
    "EUR": ("EURUSD=X", False),
    "GBP": ("GBPUSD=X", False),
    "AUD": ("AUDUSD=X", False),
    "NZD": ("NZDUSD=X", False),
    "JPY": ("USDJPY=X", True),
    "CHF": ("USDCHF=X", True),
    "CAD": ("USDCAD=X", True),
    "SEK": ("USDSEK=X", True),
    "NOK": ("USDNOK=X", True),
}


def resolve_last_bar(pick):
    """Return (date_str, close) for the pick's symbol/legs — freshest real bar
    across local ooshunt cache and host hub_scan cache."""
    cls = pick.get("asset_class", "")
    sym = pick.get("symbol", "")
    basket = pick.get("entry_basket_ref")
    if basket:
        # basket pick: equal-weight USD-per-base legs
        legs = {}
        leg_dates = []
        for ccy, ref in basket.items():
            pair, usd_base = BASKET_PAIRS.get(ccy, (None, False))
            if pair is None:
                continue
            pair_local = pair.replace("=", "_")
            got = False
            for cand, use in (
                (os.path.join(LOCAL_CACHE, "FOREX", f"{pair_local}.csv"), "local"),
                (pair, "host"),
            ):
                txt = None
                if use == "local" and os.path.exists(cand):
                    txt = _read_local(cand)
                elif use == "host":
                    txt = _read_host(cand)
                if txt:
                    d, c = _last_close_from_csv(txt, ccy)
                    if c is not None:
                        legs[ccy] = (1.0 / c) if usd_base else c
                        if d:
                            leg_dates.append(d)
                        got = True
                        break
            if not got:
                continue
        if not legs:
            return None, None
        avg = sum(legs.values()) / len(legs)
        date = max(leg_dates) if leg_dates else None
        return date, round(avg, 6)
    # single symbol pick: freshest across local and host
    best_d, best_c = None, None
    local = _local_csv(cls, sym)
    if os.path.exists(local):
        d, c = _last_close_from_csv(_read_local(local), sym)
        if c is not None:
            best_d, best_c = d, c
    txt = _read_host(sym)
    if txt:
        d, c = _last_close_from_csv(txt, sym)
        if c is not None and (best_d is None or (d and d > best_d)):
            best_d, best_c = d, c
    return best_d, best_c


def _save(fb):
    """Write the book with LF endings so published bytes do not vary by host OS."""
    with open(BOOK, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(fb, fh, indent=2, ensure_ascii=False)

def main():
    if not os.path.exists(BOOK):
        print("FORWARD_REFRESH_FAIL no_book")
        sys.exit(2)
    fb = json.load(open(BOOK, encoding="utf-8"))
    picks = [p for p in fb.get("picks", []) if p.get("status") == "OPEN"]

    marks = []
    missing = []
    for p in picks:
        sym = p.get("symbol", "")
        entry = p.get("entry_px")
        basket = p.get("entry_basket_ref")
        d, c = resolve_last_bar(p)
        if c is None:
            missing.append(sym)
            print(f"MISSING_DATA {sym}")
            continue
        if basket:
            # basket: use mean leg close as the mark; entry ref is the basket mean
            entry_ref = sum(basket.values()) / len(basket)
            upct = round((c / entry_ref - 1.0) * 100.0, 3)
        else:
            if not entry:
                missing.append(sym)
                print(f"MISSING_DATA {sym} (no entry_px)")
                continue
            upct = round((c / entry - 1.0) * 100.0, 3)
        marks.append({
            "symbol": sym,
            "side": p.get("side"),
            "strategy": p.get("strategy"),
            "entry_px": entry,
            "mark_date": d,
            "mark_px": c,
            "unrealized_pct": upct,
        })

    if not marks:
        print("FORWARD_REFRESH_FAIL no_marks")
        sys.exit(2)

    mark_date = marks[0]["mark_date"]
    # idempotency: skip if last snapshot already covers this mark_date for the
    # same (strategy, symbol) set (symbols alone are not unique — SPY appears in
    # both R2 and B1c)
    log = fb.setdefault("marks_log", [])
    # dedupe (defensive): a restore/rewrite of the book between runs can leave an
    # identical snapshot already present; keep only the last occurrence so the log
    # can never accumulate byte-identical duplicates.
    seen, keep = set(), []
    for snap in reversed(log):
        k = json.dumps(snap, sort_keys=True, ensure_ascii=False)
        if k in seen:
            continue
        seen.add(k)
        keep.append(snap)
    keep.reverse()
    deduped = len(keep) != len(log)
    if deduped:
        log[:] = keep
    if log:
        last = log[-1]
        last_keys = {(m.get("strategy"), m.get("symbol")) for m in last.get("marks", [])}
        cur_keys = {(m.get("strategy"), m.get("symbol")) for m in marks}
        # freshness guard: never append a snapshot older than the last one
        # (a stale local cache / dead host fallback used to re-mark an old date)
        if str(last.get("mark_date") or "") > str(mark_date or ""):
            print(f"FORWARD_REFRESH_STALE {mark_date} is older than last mark "
                  f"{last.get('mark_date')} (missing={missing}); book unchanged")
            sys.exit(3)
        if last.get("mark_date") == mark_date and last_keys == cur_keys:
            avg = last.get("total_weight_unrealized_pct")
            if deduped:
                _save(fb)
            print(f"FORWARD_REFRESH_OK {mark_date} avg_unrealized={avg:+.2f}% n={len(marks)} (no-op, already marked)")
            return

    avg = round(sum(m["unrealized_pct"] for m in marks) / len(marks), 3)
    log.append({
        "mark_date": mark_date,
        "as_of": "forward_refresh.py cron (cached bars)",
        "marks": marks,
        "total_weight_unrealized_pct": avg,
    })
    _save(fb)
    if missing:
        print(f"FORWARD_REFRESH_PARTIAL {mark_date} avg_unrealized={avg:+.2f}% n={len(marks)} missing={missing}")
    else:
        print(f"FORWARD_REFRESH_OK {mark_date} avg_unrealized={avg:+.2f}% n={len(marks)}")


if __name__ == "__main__":
    main()
