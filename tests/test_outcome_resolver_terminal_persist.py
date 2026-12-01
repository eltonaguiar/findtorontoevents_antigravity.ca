"""Terminal picks must leave the queue AND be written back.

Regression for the 2026-12-01 loop: the hourly resolver found 30 unresolved
picks, stamped 29 of them BLACKLISTED, and saved nothing because the write was
gated on `resolved` being non-empty. Every run repeated the identical report.

Covered:
  1. `_should_persist` is true when only terminal stamps changed.
  2. `is_unresolved` returns False for any pick carrying `_resolve_terminal`.
  3. `resolve_single_pick` stamps a corrupt-PnL pick terminal + a reason, so it
     stops being re-queued (used to retry forever with pnl_pct == 0.0).
  4. A blacklisted strategy is stamped terminal and dropped by is_unresolved.
"""

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from alpha_engine import outcome_resolver as r  # noqa: E402


def _pick(**kw):
    base = {
        "symbol": "SI=F",
        "strategy": "futures_momentum",
        "direction": "SHORT",
        "entry_price": 44.92,
        "exit_price": 44.92,
        "status": "CLOSED",
        "outcome": None,
        "pnl_pct": 0.0,
        "exit_reason": "FORCE_CLOSED_TOXIC",
        "asset_class": "COMMODITY",
        "entry_date": "2026-11-18",
    }
    base.update(kw)
    return base


@pytest.mark.parametrize(
    "resolved,terminal,dry_run,expected",
    [
        ([], 0, False, False),   # nothing changed
        ([], 29, False, True),   # only terminal stamps -> must be written
        ([{"id": "x"}], 0, False, True),
        ([], 29, True, False),   # dry run never writes
    ],
)
def test_should_persist(resolved, terminal, dry_run, expected):
    assert r._should_persist(resolved, terminal, dry_run) is expected


def test_is_unresolved_false_for_terminal_pick():
    pick = _pick()
    assert r.is_unresolved(pick) is True, "precondition: this shape used to be pending"
    pick["_resolve_terminal"] = True
    assert r.is_unresolved(pick) is False, (
        "a terminal pick must never re-enter the queue, otherwise the hourly "
        "resolver re-reports the same unresolved count forever"
    )


def test_implausible_pnl_is_quarantined_not_requeued():
    # LINKUSDT-shaped row: entry 0.1502, a spot of 9.32 makes PnL ~ -6100%.
    pick = _pick(
        symbol="LINKUSDT",
        strategy="luxalgo_confluence",
        asset_class="CRYPTO",
        entry_price=0.1502,
        exit_price=9.32,
        exit_reason="",
    )
    out = r.resolve_single_pick(dict(pick), 9.32)
    assert out.get("_pnl_implausible") is True
    assert out.get("_resolve_terminal") is True
    assert out.get("_resolve_terminal_reason") == "PNL_IMPLAUSIBLE"
    assert out.get("pnl_pct") in (0, 0.0), "corrupt PnL must not be written"
    assert r.is_unresolved(out) is False


def test_blacklisted_strategy_leaves_the_queue():
    out = r.resolve_single_pick(_pick(), None)
    assert out.get("exit_reason") == "BLACKLISTED"
    assert out.get("_resolve_terminal") is True
    assert r.is_unresolved(out) is False
