"""ingest_regime needs a nested market object, not a flat payload.

2026-12-10: worldclass-intelligence logged "[utils] ERROR: POST ingest_regime: Error —
Missing market data" on every run while reporting success. Live probe: a flat payload gets
HTTP 400 {"ok": false, "error": "Missing market data"}; {"market": {...}} returns
{"ok": true, "regime": "bull", ...}.
"""
from __future__ import annotations

import sys
import types

import pytest

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
from _script_imports import load_script, restore  # noqa: E402

for _name in ("hmmlearn", "hmmlearn.hmm"):
    if _name not in sys.modules:
        _m = types.ModuleType(_name)
        _m.GaussianHMM = object
        sys.modules[_name] = _m

_MOD, _UTILS, _SAVED = load_script("hmm_regime")


@pytest.fixture(autouse=True, scope="module")
def _restore_modules():
    yield
    restore(_SAVED)


LIVE_REGIME = {
    "ok": True,
    "regime": {
        "market": {
            "hmm_regime": "bull",
            "hmm_confidence": 0.8845,
            "hmm_persistence": 0.0086,
            "hurst": 0.5894,
            "hurst_regime": "trending",
            "composite_score": 68,
            "strategy_toggles": {"momentum": 1, "reversion": 0.2},
        },
        "macro": {"vix_level": None, "vix_regime": "normal", "macro_score": 60},
    },
}


@pytest.fixture()
def captured(monkeypatch):
    sent = {}

    def _post(action, payload):
        sent["action"] = action
        sent["payload"] = payload
        return {"ok": True}

    monkeypatch.setattr(_MOD, "post_to_api", _post)
    monkeypatch.setattr(_MOD, "call_api", lambda action, params="": LIVE_REGIME)
    return sent


def test_payload_is_nested_and_merges_into_the_live_regime(captured):
    _MOD.insert_regime("bear", 0.0012, 22.5, 0.7)
    payload = captured["payload"]
    assert captured["action"] == "ingest_regime"
    assert isinstance(payload.get("market"), dict)
    assert "hmm_regime" not in payload and "vix_level" not in payload
    assert payload["market"]["hmm_regime"] == "bear"
    assert payload["market"]["hmm_confidence"] == 0.7
    assert payload["macro"]["vix_level"] == 22.5
    assert payload["market"]["hurst"] == 0.5894
    assert payload["market"]["composite_score"] == 68
    assert payload["market"]["strategy_toggles"] == {"momentum": 1, "reversion": 0.2}
    assert payload["macro"]["macro_score"] == 60
    assert payload["spy_return"] == 0.0012
    assert payload["source"] == "hmm_regime"


def test_get_regime_failure_still_posts_a_market_object(monkeypatch):
    sent = {}
    monkeypatch.setattr(_MOD, "post_to_api", lambda a, p: sent.setdefault("p", p) or {"ok": True})
    monkeypatch.setattr(_MOD, "call_api", lambda a, params="": {"ok": False, "error": "boom"})
    _MOD.insert_regime("bull", 0.0, 15.0, 0.5)
    assert sent["p"]["market"]["hmm_regime"] == "bull"
    assert sent["p"]["market"]["hmm_confidence"] == 0.5


def test_none_vix_does_not_erase_the_existing_level(captured):
    _MOD.insert_regime("bull", 0.0, None, 0.5)
    assert "vix_level" in captured["payload"]["macro"]
