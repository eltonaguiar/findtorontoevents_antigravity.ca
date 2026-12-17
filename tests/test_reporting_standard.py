"""Tests for tools/reporting_standard.py (R2 headline + R4 excess DSR)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.reporting_standard import (  # noqa: E402
    UnlabeledPFClaim,
    cost_model,
    dsr_gate,
    headline_pf,
)


def test_headline_requires_population_and_split():
    with pytest.raises(UnlabeledPFClaim):
        headline_pf("CRYPTO", 1.028, population="", split="60/40")
    with pytest.raises(UnlabeledPFClaim):
        headline_pf("CRYPTO", 1.028, population="ledger", split="")


def test_headline_prints_all_three_labels():
    line = headline_pf("CRYPTO", 1.028, population="ledger", split="60/40 purged", measured_bp=9.97, n=3999)
    assert "population:" in line and "cost:" in line and "split:" in line
    assert "2x measured 19.94bp" in line


def test_cost_model_both_figures():
    c = cost_model(measured_bp=7.533)
    assert c == {"uniform_5bp": 5.0, "measured": 7.533, "twice_measured": 15.066}
    assert cost_model(asset_class="commodity")["measured"] == 6.32


def test_dsr_gate_requires_excess():
    with pytest.raises(ValueError):
        dsr_gate(0.99, on="raw returns")
    assert dsr_gate(0.99, on="excess vs SPY") == "PASS"
    assert dsr_gate(0.90, on="excess vs SPY") == "TO DISCUSS"
    assert dsr_gate(0.12, on="excess vs hold") == "FAIL"
