"""Every class the book tests must have a real trial-count baseline.

A DSR baseline of 1 applies no multiple-testing correction; a baseline larger
than the number of strategy cells actually tested invents trials that were never
run. Both are wrong, in opposite directions, so the map is checked against the
measured search space: the policy-UNFILTERED strategy book union the audit3
search-space ledger.

Regression pinned here (2026-12-08). The first measurement read the canonical
``by_asset_class_strategy_policy_clean_net`` view. That view drops a strategy's
rows for policy reasons and only holds cells with a surviving closed pick, so
the trial denominator shrank as the book moved: BOND read 3 cells on
2026-11-21 and 1 on 2026-12-08, ETF 12 then 9, and the map was reported OVER for
both. A banned strategy was still tested; a shrinking performance book is not a
narrower search.
"""
import json
from pathlib import Path

import pytest

from alpha_engine.money_ready_verdict import NB_TRIALS_BY_CLASS, _dsr_gate
from tools import dsr_trial_baseline_report as baseline_report
from tools.dsr_trial_baseline_report import (
    LEGACY_SHRUNK_CLASSES, audit, measure,
)

REGISTRY = Path(__file__).resolve().parents[1] / "audit_dashboard" / "data" / "pf_registry.json"
# Alternating, non-degenerate-variance fixture (n=80).
RETURNS = [0.4, -0.2] * 40


def test_previously_skipped_classes_now_have_baselines():
    # These four were absent from the map, so their DSR was skipped entirely.
    for cls in ("EQUITY", "ETF", "BOND", "FUTURES"):
        assert NB_TRIALS_BY_CLASS.get(cls, 0) >= 2, f"{cls} still has no baseline"


def test_baseline_never_exceeds_the_search_space_actually_tested():
    if not REGISTRY.exists():
        pytest.skip("pf_registry.json not present")
    registry = json.loads(REGISTRY.read_text())
    bad = [r for r in audit(measure(registry))
           if r["state"] in ("MISSING", "UNDER", "OVER")]
    assert not bad, bad


def test_equity_dsr_is_computed_with_its_baseline():
    r = _dsr_gate(RETURNS, "EQUITY")
    assert r.get("skipped") is not True
    assert r["nb_trials"] == NB_TRIALS_BY_CLASS["EQUITY"]


def test_penny_stock_dsr_is_deflated_with_its_measured_baseline():
    assert NB_TRIALS_BY_CLASS["PENNY_STOCK"] == 2
    r = _dsr_gate(RETURNS, "PENNY_STOCK")
    assert r.get("skipped") is not True
    assert r["nb_trials"] == 2


def test_a_class_with_no_tested_cell_still_skips():
    # MUTUAL_FUND has zero strategy cells in the canonical registry: there is
    # nothing to deflate, so skipping is the honest answer, not a pass.
    r = _dsr_gate(RETURNS, "MUTUAL_FUND")
    assert r["ok"] is None and r["skipped"] is True
    assert r["nb_trials"] is None


# --------------------------------------------------------- measurement sources
def _row(cls, strategy, n=1):
    return {"asset_class": cls, "strategy": strategy, "n": n}


def test_measurement_does_not_read_the_policy_clean_book():
    """A policy-hidden cell is still a trial: the denominator must not shrink."""
    registry = {
        "by_asset_class_strategy": [_row("BOND", "a"), _row("BOND", "b"),
                                    _row("BOND", "c")],
        # The canonical performance view hides two of the three.
        "by_asset_class_strategy_policy_clean_net": [_row("BOND", "a")],
    }
    m = measure(registry, ledger={})
    assert m["BOND"]["cells"] == 3
    assert [r["state"] for r in audit(m) if r["class"] == "BOND"] == ["ok"]


def test_search_ledger_cells_count_when_no_closed_pick_survived():
    """Cells the battery evaluated but that never entered the book were still run."""
    ledger = {"cells": [_row("ETF", "s%d" % i) for i in range(12)]}
    m = measure({"by_asset_class_strategy": []}, ledger=ledger)
    assert m["ETF"]["cells"] == 12
    assert m["ETF"]["ledger_cells"] == 12


def test_over_still_fires_when_the_baseline_exceeds_every_evidence():
    """The gate keeps its teeth: 12 > the one cell anything evidences."""
    m = measure({"by_asset_class_strategy": [_row("ETF", "only-one")]},
                ledger={"cells": []})
    bad = {r["class"]: r for r in audit(m) if r["state"] == "OVER"}
    assert "ETF" in bad
    assert "exceeds 1 tested strategy cells" in bad["ETF"]["problems"][0]


def test_only_allowlisted_legacy_classes_report_shrunk():
    """The SHRUNK carve-out must stay exactly LEGACY_SHRUNK_CLASSES.

    If a new class starts reporting SHRUNK (a newly invented label, an
    over-counted baseline, a dropped cell), this fails instead of passing CI
    silently. The shipped registry currently carries both allowlisted labels.
    """
    if not REGISTRY.exists():
        pytest.skip("pf_registry.json not present")
    registry = json.loads(REGISTRY.read_text())
    shrunk = {r["class"] for r in audit(measure(registry))
              if r["state"] == "SHRUNK"}
    assert shrunk == set(LEGACY_SHRUNK_CLASSES), shrunk


def test_a_new_noncanonical_label_is_over_not_shrunk(monkeypatch):
    """An allowlist, not 'everything non-canonical': MEMECOIN stays OVER.

    Reproduces the hole MausBot-EltonsDesktop reported: a class outside
    CANONICAL_ASSET_CLASSES with an over-counted baseline used to audit as
    SHRUNK and pass the CI test. Only MEME and PENNY_STOCK may be SHRUNK.
    """
    monkeypatch.setitem(baseline_report.NB_TRIALS_BY_CLASS, "MEMECOIN", 5)
    m = measure({"by_asset_class_strategy": [_row("MEMECOIN", "only-one")]},
                ledger={"cells": []})
    rows = {r["class"]: r for r in audit(m)}
    assert rows["MEMECOIN"]["state"] == "OVER", rows["MEMECOIN"]
    assert "exceeds 1 tested strategy cells" in rows["MEMECOIN"]["problems"][0]


def test_shipped_registry_evidences_the_bond_and_etf_baselines():
    """The exact classes CI red on: their baselines are inside the measured space."""
    registry = json.loads(REGISTRY.read_text())
    m = measure(registry)
    for cls in ("BOND", "ETF"):
        assert NB_TRIALS_BY_CLASS[cls] >= 2
        assert m[cls]["cells"] >= NB_TRIALS_BY_CLASS[cls], (cls, m[cls])
    # Proof the fixture still exercises the defect: the policy-clean view of the
    # shipped registry holds fewer BOND cells than the unfiltered book.
    bond_book = {str(r.get("strategy")).lower()
                 for r in registry["by_asset_class_strategy"]
                 if str(r.get("asset_class")).upper() == "BOND"}
    bond_clean = {str(r.get("strategy")).lower()
                  for r in registry["by_asset_class_strategy_policy_clean_net"]
                  if str(r.get("asset_class")).upper() == "BOND"}
    assert bond_book - bond_clean, "no policy-hidden BOND cell left to regress on"
    assert m["BOND"]["cells"] >= len(bond_book)
