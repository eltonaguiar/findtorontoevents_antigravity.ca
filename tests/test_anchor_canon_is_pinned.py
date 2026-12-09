"""The anchor canon is pinned, so a canon move is deliberate.

2026-12-08: ``ci_anchor_gate.py`` existed twice - here and in the review repo's
``PLAN/tools/`` - and nothing compared them. The review copy kept the superseded
PC-09 stamp, was first on ``sys.path``, and inverted that repo's gate. The review
side now vendors this file byte-for-byte with a pinned sha256
(``tools/shared_modules_authority.json`` there); this test is the authority-side
ratchet: the canon and the table in ``tools/anchor_canon.pin.json`` must agree,
so editing one without the other fails here before it can ship.

Changing the canon is still one edit plus one pin - that is the point. What the
pin forbids is a silent edit that leaves every consumer quoting the old value,
which is exactly how PC-09 11.9 LAGS survived a correction.
"""
from __future__ import annotations

import json
import pathlib
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools import ci_anchor_gate as gate  # noqa: E402

PIN = REPO_ROOT / "tools" / "anchor_canon.pin.json"


def _pin():
    return json.loads(PIN.read_text(encoding="utf-8"))


def _live():
    return {aid: {"bench": float(spec["bench"]), "verdict": spec["verdict"]}
            for aid, spec in gate.CANONICAL.items()}


def test_pin_exists_and_names_the_authority():
    pin = _pin()
    assert pin["authority"] == "tools/ci_anchor_gate.py"
    assert pin["vendored_in"]["manifest"] == "tools/shared_modules_authority.json"


def test_anchor_table_equals_the_pin():
    pin = _pin()
    assert _live() == pin["anchors"], (
        "CANONICAL moved without updating tools/anchor_canon.pin.json - and the review repo "
        "vendors this table, so re-vendor + re-pin in the same change")


def test_authority_changed_and_tolerance_are_pinned():
    pin = _pin()
    assert gate.AUTHORITY_CHANGED == pin["authority_changed"]
    assert float(gate.TOLERANCE) == float(pin["tolerance_pp"])


def test_no_other_module_defines_the_anchor_table():
    """A second CANONICAL assignment is the defect; only the gate may have one."""
    import ast

    offenders = []
    for path in sorted((REPO_ROOT / "tools").glob("*.py")):
        if path.name == "ci_anchor_gate.py":
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Dict):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id == "CANONICAL":
                        offenders.append("%s:%d" % (path.name, node.lineno))
    assert offenders == [], offenders


def test_pc09_is_the_corrected_anchor():
<<<<<<< HEAD
    """The value the whole 2026-12-08 correction was about, stated once."""
    anchors = _live()
    assert anchors["PC-09"] == {"bench": 10.7, "verdict": "BEATS_BENCHMARK"}
=======
    """The value the whole 2026-12-08/09 correction was about, stated once.

    PC-09 benchmarks PENNY against IWC. The number is BASIS-dependent: 10.72 is IWC
    total return (dividends reinvested, yfinance auto_adjust=True) and 9.41 is the
    price-only close series the class-panel refresh actually fetches, which is the
    basis every other published class panel uses. The canon holds the price-only
    value because the pipeline must be able to reproduce it; pinning the adjusted
    one made every regen fail the anchor gate and froze the hub (2026-12-09).
    """
    anchors = _live()
    assert anchors["PC-09"] == {"bench": 9.4, "verdict": "BEATS_BENCHMARK"}
>>>>>>> origin/main
    assert anchors["HERMES-N07"] == {"bench": 8.6, "verdict": "LAGS_BENCHMARK"}
