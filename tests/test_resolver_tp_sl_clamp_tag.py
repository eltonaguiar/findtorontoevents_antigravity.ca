"""TP/SL clamp tagging (2026-12-19).

The resolver clamps every pick's own TP/SL into 2-4% / 1-2.5% before it
resolves. Measured on the 2026-12-19 book: 25/40 TPs and 18/40 SLs were
rewritten, so most outcomes described the clamp, not the strategy. The clamp
now tags what it rewrites (``tp_sl_clamped`` + ``tp_sl_clamp_original``) and
the behaviour is otherwise unchanged.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from audit_trail.universal_pick_resolver import _clamp_tp_sl  # noqa: E402


def _pick(**overrides) -> dict:
    pick = {
        "symbol": "BTCUSDT",
        "direction": "LONG",
        "entry_price": 100.0,
        "take_profit": 103.0,
        "stop_loss": 98.5,
    }
    pick.update(overrides)
    return pick


def test_levels_inside_bands_are_untouched_and_untagged():
    p = _pick()  # TP 3%, SL 1.5% - both inside
    _clamp_tp_sl(p)
    assert p["take_profit"] == 103.0
    assert p["stop_loss"] == 98.5
    assert "tp_sl_clamped" not in p
    assert "tp_sl_clamp_original" not in p


def test_wide_tp_is_clamped_and_tagged():
    p = _pick(take_profit=110.0)  # 10% TP
    _clamp_tp_sl(p)
    assert p["take_profit"] == pytest.approx(103.5)  # 3.5%
    assert p["tp_sl_clamped"] is True
    assert p["tp_sl_clamp_original"] == {"take_profit": 110.0, "stop_loss": 98.5}


def test_tight_sl_is_widened_and_tagged():
    p = _pick(stop_loss=99.5)  # 0.5% SL
    _clamp_tp_sl(p)
    assert p["stop_loss"] == pytest.approx(99.0)  # 1%
    assert p["tp_sl_clamped"] is True
    assert p["tp_sl_clamp_original"]["stop_loss"] == 99.5


def test_short_direction_uses_mirrored_levels():
    p = _pick(direction="SHORT", entry_price=100.0, take_profit=90.0, stop_loss=103.0)
    _clamp_tp_sl(p)
    assert p["take_profit"] == pytest.approx(96.5)   # 3.5% below
    assert p["stop_loss"] == pytest.approx(102.0)    # 2% above
    assert p["tp_sl_clamped"] is True


def test_original_levels_survive_a_second_pass():
    p = _pick(take_profit=110.0)
    _clamp_tp_sl(p)
    first = dict(p["tp_sl_clamp_original"])
    _clamp_tp_sl(p)  # already clamped: no further rewrite
    assert p["tp_sl_clamp_original"] == first


def test_missing_entry_or_levels_is_a_noop():
    for bad in ({"entry_price": 0}, {"take_profit": None}, {"stop_loss": 0}):
        p = _pick(**bad)
        before = dict(p)
        _clamp_tp_sl(p)
        assert p == before


def test_non_numeric_levels_do_not_raise():
    p = _pick(take_profit="n/a")
    _clamp_tp_sl(p)
    assert p["take_profit"] == "n/a"
    assert "tp_sl_clamped" not in p
