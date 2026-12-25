"""The Smart Picks summary print must not crash on None pick fields.

Regression for issue #2738 (run 51700178621, 2026-12-25 01:15Z): the engine
saved ``smart_picks.json`` and then the ``__main__`` summary print formatted a
DOTUSDT SHORT pick with ``tp=None`` using ``:.4g`` and raised::

    TypeError: unsupported format string passed to NoneType.__format__

Same class as the missing BTC price covered by
``tests/test_smart_picks_summary_none_btc.py``.
"""
from __future__ import annotations

import pytest

from alpha_engine import smart_picks_engine as spe


@pytest.mark.parametrize(
    "value, expected",
    [
        (None, "n/a"),
        ("not-a-number", "n/a"),
        (True, "n/a"),
        (float("nan"), "nan"),
    ],
)
def test_fmt_num_non_numeric(value, expected):
    assert spe._fmt_num(value) == expected


@pytest.mark.parametrize(
    "spec, value, expected",
    [
        (".4g", 0.123456, "0.1235"),
        ("+.2f", -1.5, "-1.50"),
        (".0f", 50.0, "50"),
        (".1f", 999.0, "999.0"),
    ],
)
def test_fmt_num_specs(spec, value, expected):
    assert spe._fmt_num(value, spec) == expected


def test_format_pick_lines_none_tp_and_sl():
    """The exact shape of the crashing DOTUSDT SHORT pick: tp and sl are None."""
    pick = {
        "symbol": "DOTUSDT",
        "direction": "SHORT",
        "smart_score": 52,
        "entry": 4.123456,
        "live": 4.0,
        "tp": None,
        "sl": None,
        "pnl_pct": 3.0,
        "tp_remaining_pct": 50.0,
        "age_hours": 1.2,
        "risk_note": "No SL defined.",
        "explanation": "test",
    }
    entry_line, pnl_line = spe._format_pick_lines(pick)
    assert entry_line == "       Entry: 4.123  Live: 4  TP: n/a  SL: n/a"
    assert pnl_line == "       PnL: +3.00% | TP left: 50% | Age: 1.2h | No SL defined."


def test_format_pick_lines_all_none_or_missing():
    """Every formatted field missing/None still renders without raising."""
    entry_line, pnl_line = spe._format_pick_lines({"tp": None, "sl": None})
    assert entry_line == "       Entry: n/a  Live: n/a  TP: n/a  SL: n/a"
    assert pnl_line == "       PnL: n/a% | TP left: n/a% | Age: n/ah | "


def test_format_pick_lines_prints_without_crashing(capsys):
    """Drive the same print loop shape as ``__main__``."""
    pick = {
        "symbol": "DOTUSDT", "direction": "SHORT", "smart_score": 52,
        "entry": 4.123456, "live": 4.0, "tp": None, "sl": None,
        "pnl_pct": 3.0, "tp_remaining_pct": 50.0, "age_hours": 1.2,
        "risk_note": "No SL defined.", "explanation": "test",
    }
    print(f"  #{1}  {pick['symbol']} {pick['direction']}  --  Score {pick['smart_score']}/100")
    for line in spe._format_pick_lines(pick):
        print(line)
    out = capsys.readouterr().out
    assert "DOTUSDT SHORT" in out
    assert "TP: n/a  SL: n/a" in out
