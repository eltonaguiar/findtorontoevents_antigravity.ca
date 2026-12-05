#!/usr/bin/env python3
"""Strict-JSON tests for tools/strategy_hub.py.

The generated docs/strategy_hub/strategies_hub.json must be *strict* JSON: a
bare Infinity/NaN token (e.g. an infinite profit factor on a zero-loss ledger,
or Infinity vol_ratio values inside a trade ledger) makes the whole file
unparseable in browsers. These tests pin the guarantee: _json_finite() replaces
non-finite floats with null recursively, and the hub writes with allow_nan=False
so any missed value fails loudly instead of shipping an invalid token.

Run:
  python3 -m pytest tests/test_strategy_hub_strict_json.py -q
"""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (ROOT, os.path.join(ROOT, "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import strategy_hub as H  # noqa: E402


def _strict_loads(text):
    """Parse JSON the way a browser does: reject bare Infinity/NaN tokens."""
    def _reject(const):
        raise ValueError("bare JSON constant %r" % const)
    return json.loads(text, parse_constant=_reject)


def _no_constant_tokens(text):
    assert "Infinity" not in text
    assert "-Infinity" not in text
    assert "NaN" not in text


# --------------------------------------------------------------------------
# strict JSON: non-finite -> null, and allow_nan=False refuses leftovers
# --------------------------------------------------------------------------
def test_json_finite_converts_nonfinite_to_none():
    payload = {
        "pf": float("inf"), "mean": float("nan"), "neg": float("-inf"),
        "trades": [{"net_pct": -1.5, "vol_ratio": float("inf")}],
        "ok": 1.0, "none": None, "text": "x", "flag": True,
    }
    safe = H._json_finite(payload)
    assert safe["pf"] is None
    assert safe["mean"] is None
    assert safe["neg"] is None
    assert safe["trades"][0]["vol_ratio"] is None
    assert safe["trades"][0]["net_pct"] == -1.5
    assert safe["ok"] == 1.0
    assert safe["none"] is None
    assert safe["text"] == "x"
    assert safe["flag"] is True


def test_json_finite_leaves_finite_numbers_and_structures_untouched():
    payload = {"a": [1.0, 2, "3"], "b": {"c": 0.0, "d": -0.5}}
    assert H._json_finite(payload) == payload


def test_sanitized_dump_is_strict_json_without_bare_tokens():
    payload = {
        "pf": float("inf"), "stats": {"sharpe": float("nan")},
        "trades": [{"vol_ratio": float("inf"), "net_pct": 0.5}],
    }
    blob = json.dumps(H._json_finite(payload), allow_nan=False)
    _no_constant_tokens(blob)
    data = _strict_loads(blob)
    assert data["pf"] is None
    assert data["stats"]["sharpe"] is None
    assert data["trades"][0]["vol_ratio"] is None
    assert data["trades"][0]["net_pct"] == 0.5


def test_dump_with_allow_nan_false_raises_on_unsanitized_inf():
    with pytest.raises(ValueError):
        json.dumps({"pf": float("inf")}, allow_nan=False)


