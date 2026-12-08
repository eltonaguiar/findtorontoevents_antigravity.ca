"""Gate 7c (COMMODITY confidence floor) must exist in the Python port.

The weekly `hc-parity` workflow diffs the JS evaluator (`audit_dashboard/
hc_filter.js`) against the Python port (`tools/hc_gates_python.py`) over 3,500
closed picks. On 2026-12-07 it reported `divergent=1`:

    commodity_rsi_divergence::BZ=F::2026-12-01   js=None   py=grade-a

`hc_filter.js` has carried Gate 7c since 2026-05-17: a COMMODITY pick below
`commodityConfidenceMin` (0.55) is rejected, because COT strategies — the best
COMMODITY edge — emit at 0.55-0.67. The Python port never implemented it, so a
BZ=F pick at confidence 0.52 passed in Python and failed in JS.

These tests pin the gate on both sides of the floor.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools.hc_gates_python import (  # noqa: E402
    evaluate_hc_gates_1to9,
    get_hc_gate_params,
)


def commodity_pick(confidence: float) -> dict:
    """A pick that clears every other gate, from the real divergent row."""
    return {
        "symbol": "BZ=F",
        "direction": "LONG",
        "strategy": "commodity_rsi_divergence",
        "asset_class": "COMMODITY",
        "score": 53.0,
        "trust_score": 6,
        "trust_tier": "RELIABLE",
        "strat_fwd_wr": 73.3,
        "strat_fwd_trades": 15,
        "confidence": confidence,
        "wf_verdict": "VIABLE",
    }


def test_live_config_declares_the_floor():
    # If the key disappears, both implementations silently disable the gate
    # (`commConfMin > 0` is false) and this parity bug returns unnoticed.
    params = get_hc_gate_params()
    assert "commodityConfidenceMin" in params
    assert float(params["commodityConfidenceMin"]) == pytest.approx(0.55)


def test_commodity_below_floor_is_rejected():
    # The exact case that failed parity: 0.52 < 0.55.
    assert evaluate_hc_gates_1to9(commodity_pick(0.52)) is False


def test_commodity_at_or_above_floor_passes():
    assert evaluate_hc_gates_1to9(commodity_pick(0.56)) is True
    assert evaluate_hc_gates_1to9(commodity_pick(0.55)) is True


def test_floor_does_not_apply_to_other_asset_classes():
    pick = commodity_pick(0.52)
    pick["asset_class"] = "CRYPTO"
    pick["symbol"] = "BTCUSDT"
    # CRYPTO has its own higher score floor (55), independent of Gate 7c.
    pick["score"] = 60.0
    assert evaluate_hc_gates_1to9(pick) is True


def test_floor_is_disabled_when_param_absent():
    params = dict(get_hc_gate_params())
    params.pop("commodityConfidenceMin", None)
    assert evaluate_hc_gates_1to9(commodity_pick(0.52), params=params) is True
