"""Repair a trailing null close in the daily price panel before it is written.

Why this exists
---------------
2026-12-27 (issue #2846): the FX panel writer (the yfinance step inside
tools/cron_explore_strategies.py) saves the daily frame exactly as served, and
Yahoo served EURUSD=X's last bar (2026-12-25) with open/high/low but a NULL
close.  tools/registry_measure.py's `frame()` does `astype(float).dropna()`, so
that bar silently vanished; every FX trade that had closed on 12-25 was
re-derived one or two bars earlier, and tools/panel_freshness_gate.py correctly
refused the regen ("a row's latest exit moved backwards"), which restored the
previous hub and froze the WHOLE strategy board while every scheduled run went
red.

Measured on the same fetched rows (2026-12-27, this host, yfinance 1.3.0):

    raw panel as served      FX-02 EURUSD n 129 last 2026-12-23
                             FX-09 EURUSD n 553 last 2026-12-24
                             FX-10 EURUSD n 537 last 2026-12-24
    the same rows with the
    12-25 close repaired     FX-02 EURUSD n 130 last 2026-12-25
                             FX-09 EURUSD n 553 last 2026-12-25
                             FX-10 EURUSD n 537 last 2026-12-25
    published hub            130 / 12-25, 553 / 12-25, 537 / 12-25

so the single null close was the whole difference.  (The panel census said the
same thing: EURUSD=X_1d.csv was 5986 rows ending 2026-12-25 both on the last
passing run and on the failing one - the file did not get shorter, its last bar
lost its close.)

What the repair may and may not do
---------------------------------
* It only touches the TRAILING run of null closes.  A null in the middle of the
  series would also shift every later bar's date, so it is reported by name and
  left alone rather than silently interpolated.
* It never invents a price: the fill is the last non-null close Yahoo served
  for that SAME day on an intraday fetch.  When no intraday close exists the
  bar is left as served (the reader drops it, exactly as before) and the
  symbol and date are named in the log.
* It never deletes, re-dates or reorders a bar.

PAPER ONLY. No orders, no capital.
"""
from __future__ import annotations

import datetime as _dt


def _as_series(df, col):
    try:
        return df[col]
    except Exception as exc:  # a frame without a close column is a caller bug
        raise ValueError("panel has no %r column: %s" % (col, exc)) from exc


def trailing_null_rows(df, col="close"):
    """Positions of the TRAILING run of rows whose `col` is null.

    Returns [] when the last row is not null.  A null earlier in the series is
    not part of the run: filling it would change no date, and guessing a price
    for a bar deep in history is exactly what this module refuses to do.
    """
    s = _as_series(df, col)
    pos = []
    for i in range(len(s) - 1, -1, -1):
        try:
            is_null = s.iloc[i] != s.iloc[i]  # NaN is the only value != itself
        except Exception:
            is_null = False
        if not is_null:
            break
        pos.append(i)
    return sorted(pos)


def interior_null_rows(df, col="close"):
    """Positions of null `col` rows that are NOT in the trailing run."""
    s = _as_series(df, col)
    tail = set(trailing_null_rows(df, col))
    out = []
    for i in range(len(s)):
        try:
            is_null = s.iloc[i] != s.iloc[i]
        except Exception:
            is_null = False
        if is_null and i not in tail:
            out.append(i)
    return out


def intraday_last_closes(yf_module, sym, period="5d", interval="1h"):
    """{date: last non-null close} from an intraday fetch; {} when unavailable.

    The daily bar Yahoo could not close is still traded intraday, so the last
    intraday print of that day is the honest close for it.  Any failure (network,
    empty frame, a multi-index shape we do not recognise) yields {} and the
    caller leaves the bar as served.
    """
    try:
        got = yf_module.download(sym, period=period, interval=interval,
                                 progress=False, auto_adjust=False)
    except Exception:
        return {}
    if got is None or not len(got):
        return {}
    try:
        close = got["Close"]
        if getattr(close, "ndim", 1) > 1:
            close = close.iloc[:, 0]
        close = close.dropna()
        if not len(close):
            return {}
        out = {}
        for stamp, value in close.items():
            try:
                day = stamp.date()
            except Exception:
                day = _dt.date.fromisoformat(str(stamp)[:10])
            out[day] = float(value)  # later rows overwrite: last print wins
        return out
    except Exception:
        return {}


def repair_trailing_closes(df, closes_by_day, col="close"):
    """Fill trailing null `col` rows from {date: close}.

    Returns (frame, repairs, unrepaired): `repairs` and `unrepaired` are lists of
    {date, index} describing what was filled and what could not be.  The input is
    never mutated.
    """
    pos = trailing_null_rows(df, col)
    if not pos:
        return df, [], []
    out = df.copy()
    dates = out["Date"] if "Date" in getattr(out, "columns", []) else None
    repairs, unrepaired = [], []
    for i in pos:
        try:
            day = dates.iloc[i].date() if dates is not None else out.index[i].date()
        except Exception:
            day = _dt.date.fromisoformat(str((dates.iloc[i] if dates is not None
                                              else out.index[i]))[:10])
        px = closes_by_day.get(day)
        item = {"date": day.isoformat(), "index": i}
        if px is None or px != px:
            unrepaired.append(item)
            continue
        out.iloc[i, out.columns.get_loc(col)] = float(px)
        repairs.append(dict(item, close=round(float(px), 6)))
    return out, repairs, unrepaired


def repair_panel_tail(df, sym, yf_module=None, name=None, log=print):
    """Repair one symbol's trailing null closes in place of the writer.

    Returns the (possibly repaired) frame.  Never raises for a data problem: a
    failed intraday fetch is a named line in the log, because the panel must
    still be written and the freshness gate remains the judge.
    """
    label = name or sym
    try:
        pos = trailing_null_rows(df)
        interior = interior_null_rows(df)
    except Exception as exc:
        log("  %s: tail repair skipped: %s" % (label, exc))
        return df
    for i in interior:
        try:
            day = str(df["Date"].iloc[i])[:10] if "Date" in df.columns else str(df.index[i])[:10]
        except Exception:
            day = "?"
        log("  %s: WARNING null close at %s is not at the tail - left as served "
            "(the reader drops it and later bars shift a day)" % (label, day))
    if not pos:
        return df
    if yf_module is None:
        log("  %s: %d trailing null close(s) and no fetcher - left as served" % (label, len(pos)))
        return df
    closes = intraday_last_closes(yf_module, sym)
    out, repairs, unrepaired = repair_trailing_closes(df, closes)
    for r in repairs:
        log("  %s: repaired null close on %s -> %s (last intraday close of that day)"
            % (label, r["date"], r["close"]))
    for u in unrepaired:
        log("  %s: UNREPAIRED null close on %s - no intraday close for that day; the "
            "freshness gate will judge the panel" % (label, u["date"]))
    return out
