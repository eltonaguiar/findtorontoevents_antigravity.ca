"""Regression tests: approximate resolutions must not feed headline metrics.

Background (2026-12-19 resolver P0 audit, P0-2):
`audit_trail/universal_pick_resolver.py` tags rows it could not resolve
honestly with ``resolution_method="close_approx"`` (single-snapshot close
check, can mark a TP "win" on a pick that hit SL intrabar) or with ``_mtm``
in {"fallback", "breakeven_fallback", "unresolved"}. Nothing consumed the
tags: ``audit_trail/dashboard_generator.py::_is_valid_resolved_pick`` pooled
them with intrabar rows in every WR/PF/PnL aggregate.

The fix rejects tagged rows in ``_is_valid_resolved_pick`` (opt back in with
FTE_INCLUDE_APPROX_RESOLVED=1) and attributes the exclusion as
``approx_resolution`` in the excluded-cohort summary.

These tests assert the gate without running the full dashboard generator.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from audit_trail import dashboard_generator as dg  # noqa: E402
from audit_trail import excluded_cohorts as ec  # noqa: E402
from alpha_engine import resolved_closed_view as rcv  # noqa: E402


def _base_pick(**overrides) -> dict:
    """A minimal *genuine* resolved pick that MUST pass validity."""
    pick = {
        "symbol": "BTCUSDT",
        "direction": "LONG",
        "asset_class": "CRYPTO",
        "strategy": "signal_validation",
        "entry_price": 30000.0,
        "exit_price": 31500.0,
        "pnl_pct": 5.0,
        "status": "WON",
        "exit_reason": "TP_HIT",
        "outcome": "WON",
    }
    pick.update(overrides)
    return pick


# ---------------------------------------------------------------------------
# Predicate: approximate rows are excluded by default
# ---------------------------------------------------------------------------

def test_untagged_pick_still_valid(monkeypatch):
    monkeypatch.delenv("FTE_INCLUDE_APPROX_RESOLVED", raising=False)
    assert dg._is_valid_resolved_pick(_base_pick()) is True


def test_intrabar_and_measured_mtm_still_valid(monkeypatch):
    monkeypatch.delenv("FTE_INCLUDE_APPROX_RESOLVED", raising=False)
    pick = _base_pick(resolution_method="intrabar", _mtm="measured")
    assert dg._is_valid_resolved_pick(pick) is True


def test_close_approx_rejected(monkeypatch):
    monkeypatch.delenv("FTE_INCLUDE_APPROX_RESOLVED", raising=False)
    assert dg._is_valid_resolved_pick(
        _base_pick(resolution_method="close_approx")) is False


def test_close_approx_tag_is_case_and_space_tolerant(monkeypatch):
    monkeypatch.delenv("FTE_INCLUDE_APPROX_RESOLVED", raising=False)
    assert dg._is_valid_resolved_pick(
        _base_pick(resolution_method="  Close_Approx ")) is False


@pytest.mark.parametrize("mtm", ["fallback", "breakeven_fallback", "unresolved",
                                "Fallback"])
def test_fallback_mtm_rejected(monkeypatch, mtm):
    monkeypatch.delenv("FTE_INCLUDE_APPROX_RESOLVED", raising=False)
    assert dg._is_valid_resolved_pick(_base_pick(_mtm=mtm)) is False


def test_env_opt_in_pools_approx_rows_again(monkeypatch):
    monkeypatch.setenv("FTE_INCLUDE_APPROX_RESOLVED", "1")
    assert dg._is_valid_resolved_pick(
        _base_pick(resolution_method="close_approx")) is True
    assert dg._is_valid_resolved_pick(_base_pick(_mtm="fallback")) is True


def test_opt_in_does_not_rescue_other_defects(monkeypatch):
    # A close_approx row with a placeholder exit stays invalid even opted-in.
    monkeypatch.setenv("FTE_INCLUDE_APPROX_RESOLVED", "1")
    pick = _base_pick(resolution_method="close_approx", exit_price=0.0,
                      pnl_pct=0.0, status="EXPIRED", exit_reason="TIME_EXIT")
    assert dg._is_valid_resolved_pick(pick) is False


# ---------------------------------------------------------------------------
# Exclusion attribution: the dropped rows are named, not silent
# ---------------------------------------------------------------------------

def test_default_exclusion_reason_names_approx_resolution():
    assert rcv.default_exclusion_reason(
        _base_pick(resolution_method="close_approx")) == "approx_resolution"
    assert rcv.default_exclusion_reason(
        _base_pick(_mtm="breakeven_fallback")) == "approx_resolution"


def test_default_exclusion_reason_unchanged_for_other_rows():
    assert rcv.default_exclusion_reason(_base_pick()) is None
    assert rcv.default_exclusion_reason(
        _base_pick(exit_reason="RESOLVE_FAILED_BREAKEVEN")) == \
        "resolver_breakeven_fallback"


def test_summary_counts_approx_resolution_bucket():
    rows = [
        {"asset_class": "CRYPTO", "exclude_reason": "approx_resolution",
         "pnl_pct": -1.0, "symbol": "SOLUSDT"},
        {"asset_class": "CRYPTO", "exclude_reason": "approx_resolution",
         "pnl_pct": 2.0, "symbol": "ETHUSDT"},
        {"asset_class": "EQUITY", "exclude_reason": "invalid_row",
         "pnl_pct": 0.5, "symbol": "SPY"},
    ]
    summary = ec.summarize_excluded_rows({"closed": rows})
    assert summary["by_reason"]["approx_resolution"] == 2
    assert summary["by_class_and_reason"]["CRYPTO"]["approx_resolution"] == 2
    assert "approx_resolution" in summary["reason_detail"]
