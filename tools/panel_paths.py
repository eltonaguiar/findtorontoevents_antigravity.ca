"""Resolve a hub_scan symbol to the CSV that actually holds its history.

The panel carries two spellings of the same instrument:

    EURUSD=X_1d.csv   5,971 rows   2003-12-01..   <- written by the data cron, ticker as-is
    EURUSD_X_1d.csv   1,300 rows   2021-12-06..   <- built by tools that sanitise "=" to "_"

Tools that constructed the name themselves (`sym.replace("=", "_")`) silently read
the second one, so every FOREX rule measured through them had **no in-sample
period**: the whole sample started 2021-12-06 and the IS/OOS split at 2018-12-31
put 100% of the trades out of sample. Nothing was wrong with the data - the long
history was on disk the entire time under the unsanitised name.

Resolve by row count instead of assuming a spelling, and let callers see which
file was chosen so a short read is diagnosable rather than invisible.
"""
from __future__ import annotations

import os

import numpy as np

PANEL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "data", "cache", "hub_scan")
_CACHE: dict[tuple, str | None] = {}

#: A >5% single-day move in a major pair is a suspect print. What makes 5% safe
#: rather than trigger-happy is the second test: a spike is only treated as bad
#: data when the two-day round trip is within 2%, i.e. the price came back to
#: where it was. A real event does not undo itself the next day. (At 10% the
#: first run still left EURUSD's +7.5%/-6.9% fake of 2008-02-08 in the series.)
FX_MAX_DAY = 0.05
FX_REVERSAL_TOL = 0.02


def candidates(sym: str, cache_dir: str | None = None) -> list[str]:
    """Every plausible filename for `sym`, in preference order (not by length)."""
    s = str(sym)
    names = ["%s_1d.csv" % s,                                  # ticker as-is, cron writes this
             "%s_1d.csv" % s.replace("=", "_"),                 # sanitised spelling
             "%s_1d.csv" % s.replace("=", "_").replace("^", ""),
             "%s_1d.csv" % s.replace("=", "_").replace("-", "_"),
             "%s_1d.csv" % s.replace("=", "_").replace("/", "_")]
    base = str(cache_dir) if cache_dir else PANEL
    out, seen = [], set()
    for n in names:
        if n not in seen:
            seen.add(n)
            out.append(os.path.join(base, n))
    return out


def _rows(path: str) -> int:
    try:
        with open(path, "rb") as f:
            return sum(1 for _ in f)
    except OSError:
        return 0


def panel_file(sym: str, cache_dir: str | None = None) -> str | None:
    """The existing candidate with the most lines (None when the panel lacks `sym`).

    `cache_dir` lets a tool keep its own cache directory (`data/cache/buyhold`, ...)
    while still resolving the spelling by history length rather than by guess.
    """
    key = (str(sym), str(cache_dir) if cache_dir else PANEL)
    if key in _CACHE:
        return _CACHE[key]
    best, best_rows = None, 0
    for p in candidates(sym, cache_dir):
        if not os.path.isfile(p):
            continue
        n = _rows(p)
        if n > best_rows:
            best, best_rows = p, n
    _CACHE[key] = best
    return best


def clean_fx_spikes(d, sym: str, max_day: float = FX_MAX_DAY,
                    tol: float = FX_REVERSAL_TOL):
    """Quarantine reversed one-day spike prints in a FOREX series.

    The long yfinance FX history carries bad prints that show up as a huge move
    undone the next day: EURUSD prints +17.3% on 2008-12-08 and -13.4% on
    2008-12-09 (net +1.6%); USDJPY prints +17.7% then -15.5% on the same pair of
    days. Those are not market events and they sit inside what would become the
    in-sample window, where a 2.5xATR stop would fire on a print nobody traded.

    Real one-day events (USDJPY -6.7% on 1998-10-07) do not revert the next day,
    so they are left untouched.

    Repair keeps the calendar honest: the bad bar's close becomes the previous
    close and its O/H/L collapse onto it, so it contributes no range and cannot
    trigger a stop. Returns (frame, repairs) with every repair listed.
    """
    if not str(sym).upper().endswith("=X"):
        return d, []
    cols = ["open", "high", "low", "close"]
    if any(c not in d.columns for c in cols) or len(d) < 4:
        return d, []
    o = d["open"].to_numpy(dtype=float).copy()
    h = d["high"].to_numpy(dtype=float).copy()
    lo = d["low"].to_numpy(dtype=float).copy()
    c = d["close"].to_numpy(dtype=float).copy()
    r = np.zeros(len(c))
    with np.errstate(divide="ignore", invalid="ignore"):
        r[1:] = c[1:] / c[:-1] - 1.0
    repairs = []
    for i in range(1, len(c) - 1):
        if not np.isfinite(r[i]) or abs(r[i]) <= max_day:
            continue
        if not np.isfinite(r[i + 1]):
            continue
        if abs((1.0 + r[i]) * (1.0 + r[i + 1]) - 1.0) >= tol:
            continue  # a real move, not a print that got corrected
        repairs.append({"date": str(d.index[i].date()),
                        "raw_pct": round(float(r[i]) * 100.0, 2),
                        "next_pct": round(float(r[i + 1]) * 100.0, 2),
                        "close_replaced_with": round(float(c[i - 1]), 6)})
        c[i] = c[i - 1]
        o[i] = h[i] = lo[i] = c[i]
    if not repairs:
        return d, []
    out = d.copy()
    out["open"], out["high"], out["low"], out["close"] = o, h, lo, c
    return out, repairs


def describe(sym: str, cache_dir: str | None = None) -> str:
    """One line naming the chosen file and every rejected candidate, for reports."""
    chosen = panel_file(sym, cache_dir)
    if not chosen:
        return "%s: no panel file" % sym
    parts = []
    for p in candidates(sym, cache_dir):
        if os.path.isfile(p):
            parts.append("%s(%d)" % (os.path.basename(p), _rows(p)))
    return "%s: chose %s from %s" % (sym, os.path.basename(chosen), ", ".join(parts))
