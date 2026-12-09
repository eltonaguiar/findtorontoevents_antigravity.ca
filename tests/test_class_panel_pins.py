"""The class-panel basis pin must bite on a basis change, not only on the real tree.

Proven both ways: the shipped panels PASS their pins, and a panel whose first bar is
a dividend-adjusted value FAILS with a message naming the basis. The 2026-12-09 freeze
was exactly this defect (IWC adjusted while the fetch path is price-only), and the
anchor gate could only see it after a 30-minute regen; this test sees it in 50 ms.
"""

import csv
import json
import os
import shutil
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import check_class_panel_pins as pins  # noqa: E402


def _write_panel(path, rows):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        w = csv.writer(fh)
        w.writerow(["Date", "Close"])
        w.writerows(rows)


def test_shipped_panels_match_their_pins():
    reports, failures = pins.scan()
    assert reports, "no published class panels found"
    assert failures == [], failures


def test_adjusted_basis_change_fails(tmp_path):
    panel_dir = tmp_path / "class_benchmarks"
    panel_dir.mkdir()
    pin_doc = {"basis": "price_only_close", "tolerance_pct": 0.5,
               "panels": {"IWC_1d.csv": {"first_date": "2005-08-16",
                                         "first_close": 49.84, "rows": 3}}}
    # price-only (correct) passes first, so the failure below is attributable to basis
    _write_panel(panel_dir / "IWC_1d.csv",
                 [("2005-08-16", 49.84), ("2005-08-17", 49.9), ("2005-08-18", 50.1)])
    _, failures = pins.scan(str(panel_dir), pin_doc)
    assert failures == [], failures
    # dividend-adjusted first bar (39.467827) - the real 2026-12-09 value
    _write_panel(panel_dir / "IWC_1d.csv",
                 [("2005-08-16", 39.467827), ("2005-08-17", 39.5), ("2005-08-18", 39.7)])
    _, failures = pins.scan(str(panel_dir), pin_doc)
    assert len(failures) == 1, failures
    assert "BASIS" in failures[0].upper()


def test_unpinned_panel_fails(tmp_path):
    panel_dir = tmp_path / "class_benchmarks"
    panel_dir.mkdir()
    _write_panel(panel_dir / "NEW_1d.csv", [("2020-01-02", 1.0)])
    _, failures = pins.scan(str(panel_dir), {"panels": {}})
    assert any("unpinned" in f for f in failures), failures


def test_pinned_but_missing_fails(tmp_path):
    panel_dir = tmp_path / "class_benchmarks"
    panel_dir.mkdir()
    _, failures = pins.scan(str(panel_dir), {"panels": {"GONE_1d.csv": {
        "first_date": "2000-01-01", "first_close": 1.0, "rows": 1}}})
    assert any("missing" in f for f in failures), failures
