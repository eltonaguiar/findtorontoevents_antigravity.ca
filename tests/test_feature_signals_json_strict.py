"""The feature-signals writer must never emit NaN or Infinity.

On 2026-12-01 the deployable-static-tree check failed four times with:

    audit_dashboard/data/feature_signals_latest.json: not strict JSON (NaN)

The cause was `json.dumps(payload, indent=2)` with its default `allow_nan=True`,
which emits the bare tokens `NaN`, `Infinity` and `-Infinity`. Python reads them
back happily, so the bug is invisible locally and only shows up in a strict
parser — which is exactly what CI uses.

These tests pin the contract: whatever goes in, the bytes on disk parse under a
strict JSON parser that rejects NaN/Infinity constants.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from tools.feature_signals.orchestrator import _json_safe, _write_json


def _strict_loads(text: str):
    """json.loads that raises on NaN/Infinity instead of accepting them."""

    def _reject(token: str):
        raise ValueError(f"non-strict JSON constant: {token}")

    return json.loads(text, parse_constant=_reject)


def test_nan_becomes_none():
    assert _json_safe(float("nan")) is None


@pytest.mark.parametrize("value", [float("inf"), float("-inf")])
def test_infinity_becomes_none(value):
    assert _json_safe(value) is None


def test_nested_structures_are_sanitised():
    payload = {
        "top": float("nan"),
        "list": [1.0, float("inf"), {"inner": float("-inf")}],
        "keep": "text",
        "num": 3.5,
    }
    out = _json_safe(payload)
    assert out == {
        "top": None,
        "list": [1.0, None, {"inner": None}],
        "keep": "text",
        "num": 3.5,
    }


def test_finite_floats_are_untouched():
    assert _json_safe(0.0) == 0.0
    assert _json_safe(-12.75) == -12.75


def test_written_file_parses_strictly(tmp_path: Path):
    payload = {"a": float("nan"), "b": [float("inf"), 2.0], "c": {"d": float("-inf")}}
    target = tmp_path / "nested" / "out.json"
    _write_json(target, payload)

    text = target.read_text(encoding="utf-8")
    assert "NaN" not in text
    assert "Infinity" not in text
    # Must survive a parser that rejects non-strict constants.
    assert _strict_loads(text) == {"a": None, "b": [None, 2.0], "c": {"d": None}}


def test_written_file_creates_parent_dirs(tmp_path: Path):
    target = tmp_path / "a" / "b" / "c.json"
    _write_json(target, {"ok": True})
    assert target.exists()


def test_plain_json_dumps_would_have_failed():
    """Guard the reason this exists: the old call shape is not strict JSON."""
    old = json.dumps({"x": float("nan")})
    assert "NaN" in old
    with pytest.raises(ValueError):
        _strict_loads(old)
