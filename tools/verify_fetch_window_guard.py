#!/usr/bin/env python3
"""Prove the cache-window guard in the two daily-bar fetchers that stamp hub rows.

Why this exists. Both `hub_variation_lab.fetch()` and `hermes_z_fade_vix25.fetch()`
reused any cache file over 2 KB without recording which window it was written for, so a
cache built for a LATER start silently truncated an earlier recompute (observed: a
2026-12-window cache cut a 2019-start recompute from 144 trades to 2, and made two A/B
arms identical). This self-check runs the pre-fix code path and the guarded one against
the same synthetic cache and asserts the difference, so the guard is shown to have teeth
without touching the network.

Cases per module:
  A  full cache, start inside it        -> no download, cached frame returned as-is
  B  truncated cache (later window)     -> ONE refetch at the requested start, cache healed
  C  truncated cache, symbol is short   -> ONE refetch, loud SHORT HISTORY line, no crash
  D  pre-fix code on the same cache     -> returns the truncated frame (defect reproduces)

Run:
  python tools/verify_fetch_window_guard.py [--verbose]
Exit 0 = guard behaves; 1 = regression.
"""
import argparse
import contextlib
import io
import os
import shutil
import sys
import tempfile

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import hub_variation_lab as lab                 # noqa: E402
import hermes_z_fade_vix25 as vixfade           # noqa: E402

FULL_START = "2019-01-01"
TRUNC_START = "2026-01-02"  # later window, and > 2 KB so the cache is actually consulted
END = "2026-12-04"


def _bars(first, last):
    days = pd.bdate_range(first, last)
    rows = []
    px = 100.0
    for d in days:
        px *= 1.0002
        rows.append({"Date": d.strftime("%Y-%m-%d"), "Open": px, "High": px * 1.001,
                     "Low": px * 0.999, "Close": px, "Volume": 1000000})
    return pd.DataFrame(rows).set_index("Date")


def _write_cache(path, frame):
    frame.to_csv(path)


class FakeYf(object):
    """Records yf.download calls and serves a fixed frame."""

    def __init__(self, frame):
        self.frame = frame
        self.calls = []

    def __call__(self, sym, start=None, auto_adjust=None, progress=None, **kw):
        self.calls.append({"sym": sym, "start": start})
        return self.frame.copy()


def old_fetch(sym, start, cache, volume=False):
    """PRE-FIX logic, verbatim in shape: reuse any cache over 2 KB, no window check.

    Kept here only to prove the failure the guard removes; never call it in production.
    """
    os.makedirs(cache, exist_ok=True)
    path = os.path.join(cache, ("v_" if volume else "") + sym.replace("=", "_") + ".csv")
    if os.path.exists(path) and os.path.getsize(path) > 2000:
        df = pd.read_csv(path, index_col=0, parse_dates=True)
    else:
        df = lab.yf.download(sym, start=start, auto_adjust=False, progress=False)
        if getattr(df.columns, "nlevels", 1) > 1:
            df.columns = [c[0] for c in df.columns]
        cols = ["Open", "High", "Low", "Close"] + (["Volume"] if volume else [])
        df = df[cols].dropna()
        df.to_csv(path)
    idx = pd.to_datetime(df.index)
    if getattr(idx, "tz", None) is not None:
        idx = idx.tz_localize(None)
    df.index = idx
    return df.sort_index()


def _first(df):
    return pd.Timestamp(df.index.min()).date()


def run_case(module, name, cache_frame, download_frame, start, verbose):
    """Return a detail dict for one synthetic case."""
    tmp = tempfile.mkdtemp(prefix="fetchguard_")
    try:
        path = os.path.join(tmp, "SYM.csv")
        if cache_frame is not None:
            _write_cache(path, cache_frame)
            # A cache under 2 KB is ignored by both implementations, so a tiny fixture
            # would silently test the download path instead of the reuse path.
            assert os.path.getsize(path) > 2000, (
                "fixture cache is %d B; fetch() ignores caches <= 2 KB"
                % os.path.getsize(path))
        fake = FakeYf(download_frame if download_frame is not None else _bars(FULL_START, END))
        orig = module.yf.download
        module.yf.download = fake
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                df = module.fetch("SYM", start, tmp)
        finally:
            module.yf.download = orig
        out = buf.getvalue()
        detail = {"calls": len(fake.calls), "first": str(_first(df)),
                  "rows": len(df), "stdout": out.strip().splitlines()[-1:] if out.strip() else []}
        if verbose:
            print("   ", name, detail)
        return detail
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()

    full = _bars(FULL_START, END)
    trunc = _bars(TRUNC_START, END)
    failures = []

    for module, mname in ((lab, "hub_variation_lab"), (vixfade, "hermes_z_fade_vix25")):
        print("==", mname)

        # A: cache already reaches back past the request -> must NOT refetch.
        d = run_case(module, "A", full, full, FULL_START, args.verbose)
        ok_a = d["calls"] == 0 and d["first"] <= "2019-01-08" and d["rows"] == len(full)
        print("A full-cache        calls=%d first=%s rows=%d  %s"
              % (d["calls"], d["first"], d["rows"], "PASS" if ok_a else "FAIL"))

        # B: cache written for a later window -> refetch at the REQUESTED start, heal file.
        d = run_case(module, "B", trunc, full, FULL_START, args.verbose)
        ok_b = (d["calls"] == 1 and d["first"] <= "2019-01-08" and d["rows"] == len(full)
                and d["stdout"] and "CACHE TOO SHORT" in d["stdout"][0])
        print("B truncated-cache   calls=%d first=%s rows=%d  %s"
              % (d["calls"], d["first"], d["rows"], "PASS" if ok_b else "FAIL"))

        # C: symbol genuinely has no earlier bars -> one refetch, loud line, no crash/loop.
        d = run_case(module, "C", trunc, trunc, FULL_START, args.verbose)
        ok_c = (d["calls"] == 1 and d["first"] >= TRUNC_START
                and d["stdout"] and "SHORT HISTORY" in d["stdout"][0])
        print("C short-symbol      calls=%d first=%s  %s"
              % (d["calls"], d["first"], "PASS" if ok_c else "FAIL"))

        for ok, label in ((ok_a, "A full-cache"), (ok_b, "B truncated-cache"),
                          (ok_c, "C short-symbol")):
            if not ok:
                failures.append("%s %s" % (mname, label))

    # D: the pre-fix code on the same truncated cache returns the truncated frame.
    tmp = tempfile.mkdtemp(prefix="fetchguard_old_")
    try:
        path = os.path.join(tmp, "SYM.csv")
        _write_cache(path, trunc)
        fake = FakeYf(full)
        orig = lab.yf.download
        lab.yf.download = fake
        try:
            df = old_fetch("SYM", FULL_START, tmp)
        finally:
            lab.yf.download = orig
        ok_d = len(fake.calls) == 0 and str(_first(df)) >= TRUNC_START
        print("D pre-fix code      calls=%d first=%s  %s (defect reproduces)"
              % (len(fake.calls), _first(df), "PASS" if ok_d else "FAIL"))
        if not ok_d:
            failures.append("pre-fix reproduction")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # E: volume=True must keep its own namespace and still be guarded.
    tmp = tempfile.mkdtemp(prefix="fetchguard_vol_")
    try:
        _write_cache(os.path.join(tmp, "v_SYM.csv"), trunc)
        fake = FakeYf(full)
        orig = lab.yf.download
        lab.yf.download = fake
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                df = lab.fetch("SYM", FULL_START, tmp, volume=True)
        finally:
            lab.yf.download = orig
        ok_e = len(fake.calls) == 1 and str(_first(df)) <= "2019-01-08" and "Volume" in df.columns
        print("E volume-cache      calls=%d first=%s  %s"
              % (len(fake.calls), _first(df), "PASS" if ok_e else "FAIL"))
        if not ok_e:
            failures.append("E volume-cache")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    if failures:
        print("\nFAILED: " + "; ".join(failures))
        return 1
    print("\nall cases PASS - a later-window cache can no longer truncate an earlier recompute")
    return 0


if __name__ == "__main__":
    sys.exit(main())
