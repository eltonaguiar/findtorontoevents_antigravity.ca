"""Regression tests for the two resolver-audit P0 fixes (2026-12-19).

P0-1: TIME_EXIT must be priced at the EXPIRY moment, not the entry-hour bar.
      (Confirmed against fresh origin/main: _per_pick_price returned the first
      bar at/after entry, so time exits were priced ~at entry.)
P0-2: _is_valid_resolved_pick must quarantine close_approx and _mtm
      fallback/breakeven/unresolved rows from WR/PF aggregates.

Run: python -m pytest tests/test_resolver_p0_fixes.py -v
"""
from __future__ import annotations

import os
import sys

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from audit_trail.universal_pick_resolver import _price_at_expiry  # noqa: E402

HOUR_MS = 3_600_000
T0 = 1_700_000_000_000  # fixed epoch-ms


def bar(hours_after, close):
    return {"timestamp": T0 + hours_after * HOUR_MS, "open": close, "high": close,
            "low": close, "close": close, "volume": 1.0}


def pick(ts_ms=T0):
    return {"symbol": "PM", "direction": "LONG", "entry_price": 100.0,
            "timestamp": _iso(ts_ms)}


def _iso(ms):
    from datetime import datetime, timezone
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).isoformat()


# ── P0-1: TIME_EXIT priced at expiry ─────────────────────────────────────────
def test_time_exit_prices_at_expiry_not_entry_bar():
    # Entry at T0, 2h hold -> expiry T0+2h. Bars: T0 close=100 (entry hour),
    # T0+2h close=106 (expiry), T0+4h close=120 (later). Must be 106, NOT 100.
    bars = [bar(0, 100.0), bar(2, 106.0), bar(4, 120.0)]
    price = _price_at_expiry(pick(), "PM", {"PM": bars}, None, 2.0)
    assert price == 106.0


def test_time_exit_uses_last_bar_at_or_before_expiry():
    # Expiry T0+3h falls between bars T0+2h and T0+4h -> the bar containing the
    # expiry (T0+2h) is the honest price, never a future bar.
    bars = [bar(0, 100.0), bar(2, 104.0), bar(4, 130.0)]
    price = _price_at_expiry(pick(), "PM", {"PM": bars}, None, 3.0)
    assert price == 104.0


def test_time_exit_first_bar_after_expiry_when_no_earlier_bar():
    # All bars start after the expiry -> the first bar after it is the best
    # available anchor.
    bars = [bar(5, 111.0), bar(6, 112.0)]
    price = _price_at_expiry(pick(), "PM", {"PM": bars}, None, 2.0)
    assert price == 111.0


def test_time_exit_falls_back_to_snapshot_without_bars():
    assert _price_at_expiry(pick(), "PM", {}, 99.5, 2.0) == 99.5
    assert _price_at_expiry(pick(), "PM", {"PM": []}, 99.5, 2.0) == 99.5


def test_time_exit_unparseable_timestamp_falls_back():
    p = pick()
    p["timestamp"] = ""
    assert _price_at_expiry(p, "PM", {"PM": [bar(0, 100.0)]}, 42.0, 2.0) == 42.0


# ── P0-2: quarantine non-first-touch rows from WR/PF ─────────────────────────
def _valid_pick(**kw):
    from audit_trail.dashboard_generator import _is_valid_resolved_pick
    base = {"symbol": "AAPL", "direction": "LONG", "entry_price": 100.0,
            "exit_price": 103.0, "pnl_pct": 3.0, "exit_reason": "TP_HIT",
            "status": "CLOSED"}
    base.update(kw)
    return _is_valid_resolved_pick(base)


def test_close_approx_rows_are_quarantined():
    assert _valid_pick(resolution_method="close_approx") is False
    # an intrabar row stays valid
    assert _valid_pick(resolution_method="intrabar") is True


def test_mtm_fallback_rows_are_quarantined():
    assert _valid_pick(_mtm="fallback") is False
    assert _valid_pick(_mtm="breakeven_fallback") is False
    assert _valid_pick(_mtm="unresolved") is False
    assert _valid_pick(_mtm="measured") is True
