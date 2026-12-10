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

import pytest

# garch_vol imports the GARCH stack at module scope; stub only that.
_arch = types.ModuleType("arch")
_arch.arch_model = object
sys.modules.setdefault("arch", _arch)

from scripts import garch_vol, kelly_sizer  # noqa: E402


def test_garch_builder_wraps_the_row_in_a_sizing_array():
    payload = garch_vol.build_sizing_payload("Alpha Predator", 0.123456, 0.031)
    assert isinstance(payload.get("sizing"), list) and len(payload["sizing"]) == 1
    row = payload["sizing"][0]
    assert row["algorithm_name"] == "Alpha Predator"
    assert row["kelly_base"] == 0.1235
    assert row["vol_scalar"] == 0.031
    # the flat shape the API rejected must not exist at the top level
    assert "algorithm_name" not in payload


def test_kelly_sizer_wraps_rows_in_a_sizing_array(monkeypatch):
    sent = {}

    def _post(action, payload):
        sent["action"] = action
        sent["payload"] = payload
        return {"ok": True}

    monkeypatch.setattr(kelly_sizer, "post_to_api", _post)
    monkeypatch.setattr(kelly_sizer, "call_api", lambda action, params="": {
        "ok": True,
        "stats": [{
            "algorithm_name": "Alpha Predator", "asset_class": "stocks",
            "sample_size": 40, "wins": 24, "avg_win_pct": 1.5, "avg_loss_pct": -1.0,
        }],
    })

    kelly_sizer.compute_kelly()
    payload = sent["payload"]
    assert sent["action"] == "update_position_sizing"
    assert isinstance(payload.get("sizing"), list) and payload["sizing"]
    assert payload["sizing"][0]["algorithm_name"] == "Alpha Predator"
    row = payload["sizing"][0]
    assert "kelly_base" in row
    assert "algorithm_name" not in payload
    # win_rate 24/40 = 0.6, odds = 1.5/1.0 = 1.5 -> full kelly = 0.6 - 0.4/1.5 = 0.3333,
    # half = 0.1667. A negative avg_loss_pct clamped to 0.01 would produce ~0.25 instead.
    assert row["kelly_base"] == pytest.approx(0.1667, abs=1e-3), row


def test_kelly_sizer_handles_an_empty_algo_list(monkeypatch):
    monkeypatch.setattr(kelly_sizer, "post_to_api", lambda a, p: {"ok": True})
    monkeypatch.setattr(kelly_sizer, "call_api", lambda action, params="": {"ok": True, "stats": []})
    assert kelly_sizer.compute_kelly() == 0
