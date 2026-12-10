"""update_position_sizing needs a `sizing` ARRAY, not a flat per-algorithm body.

2026-12-10 probe of the live API:
  {}                     -> HTTP 400 {"ok": false, "error": "Missing sizing data"}
  {"weights": {...}}     -> HTTP 400 same
  {"sizing": []}         -> HTTP 200 {"ok": true, "inserted": 0}
Row schema from action=get_position_sizing: algorithm_name, kelly_base, vol_scalar,
regime_modifier, decay_weight, final_size_pct, dollar_amount.
"""
from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _script_imports import load_script, restore  # noqa: E402

# garch_vol imports the GARCH stack at module scope; stub only that.
_arch = types.ModuleType("arch")
_arch.arch_model = object
sys.modules.setdefault("arch", _arch)

_GARCH, _U1, _S1 = load_script("garch_vol")
_KELLY, _U2, _S2 = load_script("kelly_sizer")


@pytest.fixture(autouse=True, scope="module")
def _restore_modules():
    yield
    restore(_S1)
    restore(_S2)


def test_garch_builder_wraps_the_row_in_a_sizing_array():
    payload = _GARCH.build_sizing_payload("Alpha Predator", 0.123456, 0.031)
    assert isinstance(payload.get("sizing"), list) and len(payload["sizing"]) == 1
    row = payload["sizing"][0]
    assert row["algorithm_name"] == "Alpha Predator"
    assert row["kelly_base"] == 0.1235
    assert row["vol_scalar"] == 0.031
    assert "algorithm_name" not in payload


def test_kelly_sizer_wraps_rows_in_a_sizing_array(monkeypatch):
    sent = {}

    def _post(action, payload):
        sent["action"] = action
        sent["payload"] = payload
        return {"ok": True}

    monkeypatch.setattr(_KELLY, "post_to_api", _post)
    monkeypatch.setattr(_KELLY, "call_api", lambda action, params="": {
        "ok": True,
        "stats": [{
            "algorithm_name": "Alpha Predator", "asset_class": "stocks",
            "sample_size": 40, "wins": 24, "avg_win_pct": 1.5, "avg_loss_pct": -1.0,
        }],
    })

    _KELLY.compute_kelly()
    payload = sent["payload"]
    assert sent["action"] == "update_position_sizing"
    assert isinstance(payload.get("sizing"), list) and payload["sizing"]
    row = payload["sizing"][0]
    assert row["algorithm_name"] == "Alpha Predator"
    assert "kelly_base" in row
    assert "algorithm_name" not in payload
    # win 24/40 = 0.6, odds = 1.5/1.0 = 1.5 -> full 0.3333, half 0.1667.
    # A negative avg_loss_pct clamped to 0.01 would give ~0.25 instead.
    assert row["kelly_base"] == pytest.approx(0.1667, abs=1e-3)


def test_kelly_sizer_handles_an_empty_algo_list(monkeypatch):
    monkeypatch.setattr(_KELLY, "post_to_api", lambda a, p: {"ok": True})
    monkeypatch.setattr(_KELLY, "call_api", lambda action, params="": {"ok": True, "stats": []})
    assert _KELLY.compute_kelly() == 0
