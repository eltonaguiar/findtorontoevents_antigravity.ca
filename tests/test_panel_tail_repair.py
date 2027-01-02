"""Tests for tools/panel_tail_repair.py (issue #2846).

Measured 2026-12-27: Yahoo's daily EURUSD=X bar for 2026-12-25 carried
open/high/low but a NULL close.  The panel reader drops null rows, so every FX
trade that had closed on 12-25 was re-derived 1-2 bars earlier and the
freshness gate (correctly) froze the whole strategy board.  These tests pin the
repair's contract:

  * only the TRAILING run of null closes is touched - an interior null is
    reported, never guessed;
  * a bar is filled only from the same day's last intraday close, never from a
    neighbouring day or an interpolation;
  * an unreachable intraday source leaves the bar exactly as served
    (fail-open for the panel, fail-closed for the gate);
  * the writer in tools/cron_explore_strategies.py calls it BEFORE saving.
"""
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import panel_tail_repair as R  # noqa: E402


# ------------------------------------------------------------------ fixtures
def panel(rows):
    """rows: [(date, open, high, low, close)] -> the frame the writer holds."""
    return pd.DataFrame([{"Date": pd.Timestamp(d), "open": o, "high": h,
                          "low": lo, "close": c, "volume": 0}
                         for d, o, h, lo, c in rows])


BASE = [("2026-12-22", 1.07, 1.08, 1.06, 1.0706),
        ("2026-12-23", 1.07, 1.08, 1.06, 1.0703),
        ("2026-12-24", 1.06, 1.08, 1.06, 1.0675)]


class FakeYF:
    """Minimal stand-in for yfinance: one intraday frame per symbol."""

    def __init__(self, frames):
        self.frames = frames
        self.calls = []

    def download(self, sym, period="5d", interval="1d", progress=False, auto_adjust=False):
        self.calls.append((sym, period, interval))
        got = self.frames.get(sym)
        if got is None:
            raise RuntimeError("no data for %s" % sym)
        return got


def intraday(pairs):
    idx = pd.to_datetime([p[0] for p in pairs], utc=True)
    return pd.DataFrame({"Close": [p[1] for p in pairs]}, index=idx)


# ------------------------------------------------------- what the repair sees
def test_trailing_null_is_found_and_interior_null_is_not():
    df = panel(BASE + [("2026-12-25", 1.0708, 1.0716, 1.0697, None)])
    assert R.trailing_null_rows(df) == [3]
    assert R.interior_null_rows(df) == []


def test_interior_null_is_reported_but_never_in_the_trailing_run():
    df = panel(BASE[:1] + [("2026-12-23", 1.07, 1.08, 1.06, None)] + BASE[2:])
    assert R.trailing_null_rows(df) == []
    assert R.interior_null_rows(df) == [1]


def test_a_clean_panel_is_untouched():
    df = panel(BASE)
    out, reps, bad = R.repair_trailing_closes(df, {})
    assert reps == [] and bad == []
    assert out.equals(df)


def test_two_trailing_nulls_are_both_in_the_run():
    df = panel(BASE + [("2026-12-25", 1.0, 1.0, 1.0, None),
                       ("2026-12-26", 1.0, 1.0, 1.0, None)])
    assert R.trailing_null_rows(df) == [3, 4]


# -------------------------------------------------------- what the repair does
def test_trailing_null_close_is_filled_from_the_same_day():
    df = panel(BASE + [("2026-12-25", 1.0708, 1.0716, 1.0697, None)])
    closes = {pd.Timestamp("2026-12-25").date(): 1.07104,
              pd.Timestamp("2026-12-24").date(): 1.0675}
    out, reps, bad = R.repair_trailing_closes(df, closes)
    assert bad == []
    assert reps == [{"date": "2026-12-25", "index": 3, "close": 1.07104}]
    assert out["close"].iloc[-1] == pytest.approx(1.07104)
    # the OHLC the source served is preserved; only the close is repaired
    assert out["high"].iloc[-1] == pytest.approx(1.0716)
    assert out["open"].iloc[-1] == pytest.approx(1.0708)
    # the input frame is not mutated
    assert df["close"].isna().iloc[-1]


def test_no_same_day_close_leaves_the_bar_as_served():
    df = panel(BASE + [("2026-12-25", 1.0708, 1.0716, 1.0697, None)])
    out, reps, bad = R.repair_trailing_closes(
        df, {pd.Timestamp("2026-12-24").date(): 1.0675})
    assert reps == [] and bad == [{"date": "2026-12-25", "index": 3}]
    assert out["close"].isna().iloc[-1]


def test_intraday_last_close_wins_over_earlier_prints():
    yf = FakeYF({"EURUSD=X": intraday([
        ("2026-12-25T06:00", 1.0711), ("2026-12-25T07:00", 1.0715),
        ("2026-12-25T22:00", 1.0704), ("2026-12-25T23:00", float("nan"))])})
    got = R.intraday_last_closes(yf, "EURUSD=X")
    assert got == {pd.Timestamp("2026-12-25").date(): 1.0704}


def test_multicolumn_intraday_frame_is_read_on_column_zero():
    idx = pd.to_datetime(["2026-12-25T22:00"], utc=True)
    frame = pd.DataFrame({("Close", "EURUSD=X"): [1.0704],
                          ("Open", "EURUSD=X"): [1.0705]}, index=idx)
    yf = FakeYF({"EURUSD=X": frame})
    assert R.intraday_last_closes(yf, "EURUSD=X") == {idx[0].date(): 1.0704}


@pytest.mark.parametrize("frames", [{}, {"EURUSD=X": pd.DataFrame()}])
def test_an_unreachable_or_empty_source_yields_no_closes(frames):
    assert R.intraday_last_closes(FakeYF(frames), "EURUSD=X") == {}


# ------------------------------------------------------- the writer contract
def test_repair_panel_tail_logs_each_repair_and_each_failure():
    lines = []
    df = panel(BASE + [("2026-12-25", 1.0708, 1.0716, 1.0697, None)])
    yf = FakeYF({"EURUSD=X": intraday([("2026-12-25T22:00", 1.0704)])})
    out = R.repair_panel_tail(df, "EURUSD=X", yf, log=lines.append)
    assert out["close"].iloc[-1] == pytest.approx(1.0704)
    assert any("repaired null close on 2026-12-25" in ln for ln in lines), lines


def test_repair_panel_tail_without_a_fetcher_leaves_the_bar():
    lines = []
    df = panel(BASE + [("2026-12-25", 1.0708, 1.0716, 1.0697, None)])
    out = R.repair_panel_tail(df, "EURUSD=X", None, log=lines.append)
    assert out["close"].isna().iloc[-1]
    assert any("no fetcher" in ln for ln in lines), lines


def test_repair_panel_tail_names_an_interior_null():
    lines = []
    df = panel(BASE[:1] + [("2026-12-23", 1.07, 1.08, 1.06, None)] + BASE[2:])
    R.repair_panel_tail(df, "SPY", FakeYF({}), log=lines.append)
    assert any("WARNING null close at 2026-12-23" in ln for ln in lines), lines


def test_the_panel_writer_repairs_before_it_saves():
    src = (ROOT / "tools" / "cron_explore_strategies.py").read_text(encoding="utf-8")
    call = src.index("repair_panel_tail(")
    save = src.index("d.to_csv(f'data/cache/hub_scan/{name}_1d.csv'")
    assert call < save, "the panel must be repaired before it is written"
