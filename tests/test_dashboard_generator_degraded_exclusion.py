"""Regression tests for the P0-2 degraded-resolver-row exclusion.

Background: ``universal_pick_resolver`` tags rows it could not measure
honestly -- ``resolution_method="close_approx"`` (single-snapshot check,
not intrabar first-touch), ``_mtm`` in {"fallback", "breakeven_fallback",
"unresolved"} (TIME_EXIT PnL estimated / forced to breakeven / never
measured), and ``_intrabar_ambiguous=True`` (one bar touched both TP and
SL). The dashboard's ``_is_valid_resolved_pick`` ignored all three tags,
so degraded rows pooled into headline WR/PF exactly like measured rows.

The fix excludes explicitly degraded-tagged rows from metric surfaces
(flag ``DASHBOARD_EXCLUDE_DEGRADED_RESOLVED``, default ON) while COUNTING
them in the excluded breakdown under named buckets:
``degraded_close_approx``, ``degraded_unmeasured_mtm``,
``degraded_intrabar_ambiguous``. A missing ``_mtm`` is NOT degraded --
only TIME_EXIT-priced rows carry one; most TP/SL rows carry none.

These tests assert the gate without running the full dashboard generator
(per repo rule: never run dashboard generators locally). They use fake
rows only: one per bucket, measured-row inclusion, multi-bucket naming,
and the excluded-cohort attribution path.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from audit_trail import dashboard_generator as dg  # noqa: E402
from alpha_engine import resolved_closed_view as rcv  # noqa: E402


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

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


def _clean_time_exit(**overrides) -> dict:
    """A measured TIME_EXIT row (the only path that stamps _mtm)."""
    pick = _base_pick(
        exit_price=30600.0,
        pnl_pct=2.0,
        status="CLOSED",
        exit_reason="TIME_EXIT",
        _mtm="measured",
    )
    pick.update(overrides)
    return pick


# ---------------------------------------------------------------------------
# Measured / clean rows are included (no over-exclusion)
# ---------------------------------------------------------------------------

def test_clean_row_without_any_tags_is_valid():
    assert dg._is_valid_resolved_pick(_base_pick()) is True
    assert dg._degraded_resolved_reason(_base_pick()) is None


def test_intrabar_resolution_is_valid():
    pick = _base_pick(resolution_method="intrabar")
    assert dg._is_valid_resolved_pick(pick) is True


def test_measured_time_exit_is_valid():
    # _mtm="measured" (resolver L2092) is the one clean MTM value.
    assert dg._is_valid_resolved_pick(_clean_time_exit()) is True
    assert dg._degraded_resolved_reason(_clean_time_exit()) is None


def test_missing_mtm_is_not_degraded():
    # Most TP/SL rows carry no _mtm key at all; absence must not exclude.
    pick = _clean_time_exit()
    pick.pop("_mtm", None)
    assert dg._is_valid_resolved_pick(pick) is True


def test_unambiguous_intrabar_flag_false_is_valid():
    pick = _base_pick(resolution_method="intrabar", _intrabar_ambiguous=False)
    assert dg._is_valid_resolved_pick(pick) is True


# ---------------------------------------------------------------------------
# Bucket 1: resolution_method=close_approx
# ---------------------------------------------------------------------------

def test_close_approx_rejected_and_named():
    pick = _base_pick(resolution_method="close_approx")
    assert dg._is_valid_resolved_pick(pick) is False
    assert dg._degraded_resolved_reason(pick) == "degraded_close_approx"
    assert rcv.default_exclusion_reason(pick) == "approx_resolution"  # coarse classifier (union #2484+#2486)


# ---------------------------------------------------------------------------
# Bucket 2: _mtm != measured (exact resolver values)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "mtm", ["fallback", "breakeven_fallback", "unresolved"]
)
def test_degraded_mtm_values_rejected_and_named(mtm):
    pick = _clean_time_exit(_mtm=mtm, pnl_pct=0.0)
    assert dg._is_valid_resolved_pick(pick) is False
    assert dg._degraded_resolved_reason(pick) == "degraded_unmeasured_mtm"
    assert rcv.default_exclusion_reason(pick) == "approx_resolution"  # coarse classifier (union #2484+#2486)


# ---------------------------------------------------------------------------
# Bucket 3: _intrabar_ambiguous=True
# ---------------------------------------------------------------------------

def test_intrabar_ambiguous_rejected_and_named():
    pick = _base_pick(resolution_method="intrabar", _intrabar_ambiguous=True)
    assert dg._is_valid_resolved_pick(pick) is False
    assert (
        dg._degraded_resolved_reason(pick)
        == "degraded_intrabar_ambiguous"
    )
    assert (
        rcv.default_exclusion_reason(pick)
        == "degraded_intrabar_ambiguous"
    )


# ---------------------------------------------------------------------------
# Multi-bucket rows: excluded once, attributed to the first bucket
# ---------------------------------------------------------------------------

def test_multi_bucket_row_excluded_once_first_bucket_names_it():
    pick = _base_pick(
        resolution_method="close_approx",
        _intrabar_ambiguous=True,
    )
    assert dg._is_valid_resolved_pick(pick) is False
    assert dg._degraded_resolved_reason(pick) == "degraded_close_approx"


# ---------------------------------------------------------------------------
# Flag OFF restores the pre-patch predicate (rollback path)
# ---------------------------------------------------------------------------

def test_flag_off_readmits_degraded_rows(monkeypatch):
    monkeypatch.setattr(dg, "_DASHBOARD_EXCLUDE_DEGRADED_RESOLVED", False)
    # second layer (union #2484+#2486): close_approx/_mtm rows are also behind
    # the FTE_INCLUDE_APPROX_RESOLVED env opt-in
    monkeypatch.setenv("FTE_INCLUDE_APPROX_RESOLVED", "1")
    assert (
        dg._is_valid_resolved_pick(
            _base_pick(resolution_method="close_approx")
        )
        is True
    )
    assert dg._is_valid_resolved_pick(_clean_time_exit(_mtm="fallback")) is True
    assert (
        dg._is_valid_resolved_pick(
            _base_pick(_intrabar_ambiguous=True)
        )
        is True
    )
    # The naming helper agrees: disabled means no bucket fires.
    assert (
        dg._degraded_resolved_reason(
            _base_pick(resolution_method="close_approx")
        )
        is None
    )


# ---------------------------------------------------------------------------
# Excluded-cohort reporting: counted, named, never silently dropped
# ---------------------------------------------------------------------------

def test_collect_excluded_cohort_rows_names_degraded_buckets():
    close_approx = _base_pick(symbol="AAAUSDT", resolution_method="close_approx")
    mtm_fallback = _clean_time_exit(symbol="BBBUSDT", _mtm="fallback")
    ambiguous = _base_pick(symbol="CCCUSDT", _intrabar_ambiguous=True)
    clean = _base_pick(symbol="DDDUSDT")
    cohorts = dg._collect_excluded_cohort_rows(
        pre_filter_rows=[close_approx, mtm_fallback, ambiguous, clean],
        valid_rows=[clean],
    )
    reasons = {
        row["symbol"]: row["exclude_reason"]
        for row in cohorts["integrity_excluded"]
    }
    assert reasons == {
        "AAAUSDT": "approx_resolution",
        "BBBUSDT": "approx_resolution",
        "CCCUSDT": "degraded_intrabar_ambiguous",
    }
    # The tag values travel with the projected row for downstream counts.
    by_symbol = {
        row["symbol"]: row for row in cohorts["integrity_excluded"]
    }
    assert by_symbol["AAAUSDT"]["resolution_method"] == "close_approx"
    assert by_symbol["BBBUSDT"]["_mtm"] == "fallback"
    assert by_symbol["CCCUSDT"]["_intrabar_ambiguous"] is True


def test_collect_excluded_cohort_rows_keeps_prior_invalid_reason():
    # Already invalid for another reason (no numeric PnL): the degraded
    # tag must NOT reclassify it — attribution only, no widening.
    pick = _base_pick(resolution_method="close_approx")
    pick.pop("pnl_pct", None)
    cohorts = dg._collect_excluded_cohort_rows(
        pre_filter_rows=[pick], valid_rows=[]
    )
    assert cohorts["integrity_excluded"][0]["exclude_reason"] == (
        "no_numeric_pnl"
    )
