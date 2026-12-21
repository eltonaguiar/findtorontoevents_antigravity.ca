"""The Smart Picks summary banner must not crash on a missing BTC price.

Regression for run 50768601402 (2026-12-21): the engine saved its output, then
the ``__main__`` banner formatted ``btc_price=None`` with ``:,.0f`` and raised
``TypeError: unsupported format string passed to NoneType.__format__``, turning
the Smart Picks Tracker job red after a completed run.
"""
from __future__ import annotations

import pytest

from alpha_engine import smart_picks_engine as spe


@pytest.mark.parametrize(
    "value, expected",
    [
        (None, "n/a"),
        (0, "n/a"),
        (0.0, "n/a"),
        (96543.21, "$96,543"),
        (1_000_000, "$1,000,000"),
    ],
)
def test_fmt_btc_price(value, expected):
    assert spe._fmt_btc_price(value) == expected
