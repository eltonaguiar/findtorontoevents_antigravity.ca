"""Tests for the scan-health registry and the honest-exit guard.

Regression context: alpha-engine-fast run 48523286219 concluded SUCCESS while
its log held a total premiumIndex outage and 26 swallowed strategy exceptions.
"""
from __future__ import annotations

import importlib
import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

os.environ.setdefault("GITHUB_ACTIONS", "true")

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "alpha_engine"))

from alpha_engine import scan_health  # noqa: E402


@pytest.fixture(autouse=True)
def _clean_registry():
    scan_health.reset()
    yield
    scan_health.reset()


def test_clean_run_exits_zero():
    assert scan_health.exit_code() == 0
    assert scan_health.failure_annotation() is None


def test_data_outage_is_fatal():
    scan_health.record_data_outage("premiumIndex (Binance fapi + Bybit)")
    assert scan_health.exit_code() == 1


def test_partial_strategy_failures_annotate_but_stay_green():
    for i in range(10):
        scan_health.record_strategy_attempt(f"ok_{i}")
    for i in range(3):
        scan_health.record_strategy_failure(f"strat_{i}", ValueError("boom"))
    assert scan_health.exit_code() == 0  # 3 of 13 failed -- not systemic
    annotation = scan_health.failure_annotation()
    assert annotation.startswith("::error::3 of 13 strategies failed"), annotation
    assert "strat_0" in annotation


def test_majority_failure_is_fatal():
    for i in range(4):
        scan_health.record_strategy_failure(f"bad_{i}", "boom")
    for i in range(4):
        scan_health.record_strategy_attempt(f"ok_{i}")
    assert scan_health.exit_code() == 1


def test_registry_is_shared_across_import_aliases():
    alias = importlib.import_module("scan_health")
    assert alias is not scan_health  # two module objects...
    alias.record_data_outage("shared-outage")
    assert scan_health.data_outages() == ["shared-outage"]  # ...one shared state


def test_funding_rate_total_outage_is_recorded():
    from alpha_engine import funding_rate_arb as fra

    fra.FETCH_FAILED = False
    session = MagicMock()
    session.get.side_effect = RuntimeError("no route")
    with patch.object(fra, "FAPI_BASES", ["https://fapi.invalid"]), patch.object(
        fra, "BYBIT_BASES", ["https://bybit.invalid"]
    ):
        assert fra._fetch_premium_index(session) == []
    assert "premiumIndex" in " ".join(scan_health.data_outages())


def test_production_scanner_guard_fails_on_outage():
    from alpha_engine import production_scanner as ps

    scan_health.record_data_outage("premiumIndex (Binance fapi + Bybit)")
    assert ps._enforce_scan_health_exit() == 1


def test_production_scanner_guard_passes_clean_run():
    from alpha_engine import production_scanner as ps

    assert ps._enforce_scan_health_exit() == 0
