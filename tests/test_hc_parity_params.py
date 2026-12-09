"""Parity of HC gate EMBEDDED defaults between audit_dashboard/hc_filter.js and tools/hc_gates_python.py.

The two embedded dicts are the fallback used when config/hc_gate_params.json is absent or
unreadable (deployed dashboards, partial checkouts, worker images). They were allowed to drift:
js kept 45/6/0.80 while the python mirror still carried 50/5/0.90, so a missing config silently
changed gate outcomes between the two runtimes.

2026-12-09: the old version of this test compared a hard-coded tuple of TEN keys, and none of
them were the per-asset-class floors. Nine of those had quietly drifted, and one of them
(`scoreFloorETF` 40 in python vs 50 in js) was the single divergence in hc-parity run
47860290193: pick 1316, `kimi_riseoftheclaw_IWM_LONG_golden-cross-stocks_20261109T180759Z`,
score 49 — passed by python, rejected by js. The comparison below now parses EVERY numeric key
out of the JS embedded block, so a new floor cannot be added to one runtime and forgotten in
the other.
"""
from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
JS = REPO / "audit_dashboard" / "hc_filter.js"
PY = REPO / "tools" / "hc_gates_python.py"


def _js_block() -> str:
    src = JS.read_text(encoding="utf-8")
    start = src.index("HC_GATE_PARAMS_EMBEDDED")
    end = src.index("};", start)
    return src[start:end]


def _js_embedded() -> dict:
    """Every numeric key in HC_GATE_PARAMS_EMBEDDED - deliberately not a curated subset."""
    out = {}
    for m in re.finditer(
        r"([A-Za-z_][A-Za-z0-9_]*)\s*:\s*(-?[0-9]+(?:\.[0-9]+)?)\b",
        _js_block(),
    ):
        out[m.group(1)] = float(m.group(2))
    return out


def _py_embedded() -> dict:
    from tools import hc_gates_python as h

    out = {}
    for k, v in h.HC_GATE_PARAMS_EMBEDDED.items():
        try:
            out[k] = float(v)
        except (TypeError, ValueError):
            continue  # lists (trustTierBlacklist) are not numeric params
    return out


def test_embedded_defaults_match_js():
    js, py = _js_embedded(), _py_embedded()
    assert len(js) >= 30, f"only parsed {len(js)} numeric JS keys - the parser broke, not the parity"
    diffs = {k: (js[k], py.get(k)) for k in js if k in py and js[k] != py[k]}
    missing = sorted(set(js) - set(py))
    assert not diffs, f"embedded HC gate defaults drifted (js, py): {diffs}"
    assert not missing, f"numeric keys in the JS embedded block are absent from the python mirror: {missing}"


def test_class_floors_are_covered():
    """The nine floors that drifted in 2026-12 must be inside the compared set."""
    required = {
        "forexRelaxedWRMinPct",
        "forwardWRMinPctCommodity",
        "forwardWRMinPctCrypto",
        "forwardWRMinPctETF",
        "forwardWRMinPctForex",
        "forwardWRMinPctFutures",
        "scoreFloorCommodity",
        "scoreFloorETF",
        "scoreFloorForex",
    }
    covered = set(_js_embedded()) & set(_py_embedded())
    absent = sorted(required - covered)
    assert not absent, f"class floors no longer compared between runtimes: {absent}"
