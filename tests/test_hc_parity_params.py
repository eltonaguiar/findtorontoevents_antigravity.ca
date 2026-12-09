"""Parity of HC gate EMBEDDED defaults between audit_dashboard/hc_filter.js and tools/hc_gates_python.py.

The two embedded dicts are the fallback used when config/hc_gate_params.json is absent or
unreadable (deployed dashboards, partial checkouts, worker images). They were allowed to drift:
js kept 45/6/0.80 while the python mirror still carried 50/5/0.90, so a missing config silently
changed gate outcomes between the two runtimes. This test fails the build on any future drift.
"""
from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
JS = REPO / "audit_dashboard" / "hc_filter.js"
PY = REPO / "tools" / "hc_gates_python.py"

KEYS = (
    "scoreAbsoluteFloor",
    "scoreCompoundFloor",
    "scoreCompoundTrustMin",
    "scoreFloorEquity",
    "trustScoreMinCrypto",
    "trustScoreMinOther",
    "confidenceMax",
    "confidenceFwdTradesMax",
    "confidenceExtremeMax",
    "forwardTradesMin",
)


def _js_embedded() -> dict:
    src = JS.read_text(encoding="utf-8")
    start = src.index("HC_GATE_PARAMS_EMBEDDED")
    end = src.index("};", start)
    block = src[start:end]
    out = {}
    for key in KEYS:
        m = re.search(rf"{key}\s*:\s*([0-9.]+)", block)
        if m:
            out[key] = float(m.group(1))
    return out


def _py_embedded() -> dict:
    from tools import hc_gates_python as h

    return {k: float(h.HC_GATE_PARAMS_EMBEDDED[k]) for k in KEYS if k in h.HC_GATE_PARAMS_EMBEDDED}


def test_embedded_defaults_match_js():
    js, py = _js_embedded(), _py_embedded()
    assert js, "could not parse JS embedded gate params"
    diffs = {k: (js[k], py.get(k)) for k in js if k in py and js[k] != py[k]}
    assert not diffs, f"embedded HC gate defaults drifted (js, py): {diffs}"
