"""Regression tests: unmeasurable ledgers stay out of headline metrics.

Background (2026-12-19): genome/data/closed_picks.json holds 1,420
mega_mutation_* resolved rows with no entry_time at all (0/1420), so hold
duration and exit-bar replay cannot be checked. A Binance kline replay found
0/887 TP rows verifiable, and 1,419 rows carried ~56% pnl/price mismatches.
126 of the 1,420 still passed `_is_valid_resolved_pick` and fed WR 56.4% /
PF 1.72 into the aggregates.

The quarantine rejects rows from the retired ledger in
`_is_valid_resolved_pick` (opt back in with FTE_INCLUDE_QUARANTINED_LEDGERS=1)
and attributes the exclusion as `quarantined_ledger`.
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
# Predicate
# ---------------------------------------------------------------------------

def test_unrelated_strategy_still_valid(monkeypatch):
    monkeypatch.delenv("FTE_INCLUDE_QUARANTINED_LEDGERS", raising=False)
    assert dg._is_valid_resolved_pick(_base_pick()) is True


@pytest.mark.parametrize("strategy", [
    "mega_mutation_tournament",
    "mega_mutation_macd_rsi_m048",
    "Mega_Mutation_EMA_Momentum_M006",
])
def test_quarantined_strategy_rejected(monkeypatch, strategy):
    monkeypatch.delenv("FTE_INCLUDE_QUARANTINED_LEDGERS", raising=False)
    assert dg._is_valid_resolved_pick(_base_pick(strategy=strategy)) is False


def test_quarantined_source_rejected_when_strategy_is_renamed(monkeypatch):
    monkeypatch.delenv("FTE_INCLUDE_QUARANTINED_LEDGERS", raising=False)
    pick = _base_pick(strategy="renamed_sleeve", source_system="mega_mutation")
    assert dg._is_valid_resolved_pick(pick) is False


def test_env_opt_in_pools_quarantined_rows_again(monkeypatch):
    monkeypatch.setenv("FTE_INCLUDE_QUARANTINED_LEDGERS", "1")
    assert dg._is_valid_resolved_pick(
        _base_pick(strategy="mega_mutation_tournament")) is True


def test_opt_in_does_not_rescue_other_defects(monkeypatch):
    monkeypatch.setenv("FTE_INCLUDE_QUARANTINED_LEDGERS", "1")
    pick = _base_pick(strategy="mega_mutation_tournament", exit_price=0.0,
                      pnl_pct=0.0, status="EXPIRED", exit_reason="TIME_EXIT")
    assert dg._is_valid_resolved_pick(pick) is False


# ---------------------------------------------------------------------------
# Exclusion attribution
# ---------------------------------------------------------------------------

def test_default_exclusion_reason_names_quarantined_ledger():
    assert rcv.default_exclusion_reason(
        _base_pick(strategy="mega_mutation_tournament")) == "quarantined_ledger"
    assert rcv.default_exclusion_reason(
        _base_pick(source_system="mega_mutation")) == "quarantined_ledger"


def test_default_exclusion_reason_unchanged_for_other_rows():
    assert rcv.default_exclusion_reason(_base_pick()) is None


def test_summary_counts_quarantined_ledger_bucket():
    rows = [
        {"asset_class": "CRYPTO", "exclude_reason": "quarantined_ledger",
         "pnl_pct": 3.0, "symbol": "DOGEUSDT"},
        {"asset_class": "CRYPTO", "exclude_reason": "invalid_row",
         "pnl_pct": 0.5, "symbol": "BTCUSDT"},
    ]
    summary = ec.summarize_excluded_rows({"closed": rows})
    assert summary["by_reason"]["quarantined_ledger"] == 1
    assert summary["by_class_and_reason"]["CRYPTO"]["quarantined_ledger"] == 1
    assert "quarantined_ledger" in summary["reason_detail"]
