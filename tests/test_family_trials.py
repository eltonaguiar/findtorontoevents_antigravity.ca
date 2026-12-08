"""The computed Bonferroni denominator must equal the declared one.

`multiple_testing.family_trials` is published in the registry; this tool computes the
same number from visible rows plus `retired_trials_counted`. Two derivations of one
quantity, and nothing else in the tree read the declared field - so a divergence was
silent. These tests pin the binding.
"""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from tools.hub_prereg_forward import check_family_trials  # noqa: E402


def test_agreement_passes():
    check_family_trials({"z_fade": 5, "kyt_breakout": 4},
                        {"z_fade": 5, "kyt_breakout": 4})


def test_declared_below_computed_fails():
    with pytest.raises(SystemExit) as exc:
        check_family_trials({"z_fade": 5}, {"z_fade": 4})
    msg = str(exc.value)
    assert "z_fade" in msg and "family_trials=4" in msg and "= 5" in msg


def test_declared_above_computed_fails():
    with pytest.raises(SystemExit) as exc:
        check_family_trials({"z_fade": 4}, {"z_fade": 5})
    assert "z_fade" in str(exc.value)


def test_family_missing_from_declaration_fails():
    with pytest.raises(SystemExit) as exc:
        check_family_trials({"z_fade": 5, "kyt_breakout": 4}, {"z_fade": 5})
    assert "kyt_breakout" in str(exc.value)
    assert "declares no family_trials entry" in str(exc.value)


def test_declared_family_with_no_live_rows_fails():
    with pytest.raises(SystemExit) as exc:
        check_family_trials({"z_fade": 5}, {"z_fade": 5, "retired_family": 2})
    assert "retired_family" in str(exc.value)


def test_the_real_registry_agrees():
    """Integration: recompute from the committed registry and expect agreement."""
    path = os.path.join(ROOT, "docs", "strategy_hub", "kyt_preregistrations.json")
    if not os.path.exists(path):
        pytest.skip("registry not present in this checkout")
    reg = json.load(open(path, encoding="utf-8"))
    mt = reg.get("multiple_testing") or {}
    declared = mt.get("family_trials") or {}
    if not declared:
        pytest.skip("registry declares no family_trials")
    counts = {}
    for t in reg.get("tests") or []:
        counts[t["family"]] = counts.get(t["family"], 0) + 1
    live_ids = {t.get("id") for t in reg.get("tests") or []}
    for rid, fam in (mt.get("retired_trials_counted") or {}).items():
        if rid not in live_ids:
            counts[fam] = counts.get(fam, 0) + 1
    # must not raise
    check_family_trials(counts, declared)
