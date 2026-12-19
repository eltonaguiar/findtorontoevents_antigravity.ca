"""Forward-only gate (MEASUREMENT-LAYER P0, 2026-12-19).

A MONEY_READY verdict must rest on forward-only resolutions
(`at_pick_outcomes.forward_test_only`). The gate is monotone-conservative and
fail-open: only an explicit False (census ran, too few forward rows) downgrades;
None (CI mode / DB unavailable / no data) never blocks.

Run: python -m pytest tests/test_money_ready_forward_only_gate.py -q
"""

import pytest

import alpha_engine.money_ready_verdict as mrv


def _verdict(**overrides):
    """_verdict() with every other gate held in a passing, isolated state."""
    kwargs = dict(
        n=mrv.MIN_N_CLASS,
        wr=0.60,
        pf=1.50,
        dsr={"ok": True},
        pbo={"ok": True},
        spa={"ok": True},
        asset_class="CRYPTO",
        top_symbol_share=0.10,
        top_source_share=0.10,
        avg_win=0.02,
        avg_loss=0.02,
        published_pf=1.4,
        mdd_cvar_gate_ok=None,
        fdr_gate_ok=None,
        single_source_gate_ok=None,
        forward_only_ok=None,
        recency_ok=True,
    )
    kwargs.update(overrides)
    return mrv._verdict(**kwargs)  # pyright: ignore[reportArgumentType]


@pytest.fixture(autouse=True)
def _isolate_gates(monkeypatch):
    monkeypatch.setattr(mrv, "_FDR_GATE_ENFORCE", False)
    monkeypatch.setattr(mrv, "_SINGLE_SOURCE_GATE_ENFORCE", False)
    monkeypatch.setattr(mrv, "_MDD_GATE_ENFORCE", False)
    monkeypatch.setattr(mrv, "_SLIPPAGE_GATE_ENABLED", False)


def test_baseline_is_money_ready():
    assert _verdict() == "MONEY_READY"


def test_enforced_blocks_money_ready_without_forward_rows(monkeypatch):
    monkeypatch.setattr(mrv, "_FORWARD_ONLY_GATE_ENFORCE", True)
    assert _verdict(forward_only_ok=False) == "NOT_READY"


def test_shadow_mode_still_allows_money_ready(monkeypatch):
    monkeypatch.setattr(mrv, "_FORWARD_ONLY_GATE_ENFORCE", False)
    assert _verdict(forward_only_ok=False) == "MONEY_READY"


def test_unknown_census_fails_open(monkeypatch):
    # None = not measured (CI mode / DB unavailable): never blocks.
    monkeypatch.setattr(mrv, "_FORWARD_ONLY_GATE_ENFORCE", True)
    assert _verdict(forward_only_ok=None) == "MONEY_READY"


def test_enough_forward_rows_allows_money_ready(monkeypatch):
    monkeypatch.setattr(mrv, "_FORWARD_ONLY_GATE_ENFORCE", True)
    assert _verdict(forward_only_ok=True) == "MONEY_READY"


def test_census_returns_none_when_db_unavailable(monkeypatch):
    import tools.db_env

    def _boom():
        raise RuntimeError("no db")

    monkeypatch.setattr(tools.db_env, "get_stocks_creds", _boom)
    assert mrv._forward_only_census("CRYPTO") is None
