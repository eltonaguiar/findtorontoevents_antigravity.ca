"""Tests for tools/coverage_ratchet.py.

The ratchet replaced a fixed `--cov-fail-under=10` that measured 8.22% on a
446,638-line base. These tests pin the two properties that make it safe as a
gate: it passes AT the measured level, and it fails only on a real DROP — plus
that `--update` can never lower the bar.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
_MODULE_PATH = REPO_ROOT / "tools" / "coverage_ratchet.py"


def _load():
    spec = importlib.util.spec_from_file_location("coverage_ratchet", _MODULE_PATH)
    mod = importlib.util.module_from_spec(spec)
    sys.modules.setdefault("coverage_ratchet", mod)
    spec.loader.exec_module(mod)
    return mod


cr = _load()

COBERTURA = """<?xml version="1.0" ?>
<coverage version="7.4" line-rate="{rate}" lines-covered="{covered}" lines-valid="{valid}">
  <packages/>
</coverage>
"""


def write_xml(tmp_path: Path, rate: float, covered: int = 0, valid: int = 0) -> Path:
    p = tmp_path / "coverage.xml"
    p.write_text(COBERTURA.format(rate=rate, covered=covered, valid=valid), encoding="utf-8")
    return p


def write_baseline(tmp_path: Path, total_pct=8.22, tolerance=0.10, **extra) -> Path:
    p = tmp_path / "baseline.json"
    p.write_text(json.dumps({"total_pct": total_pct, "tolerance_pp": tolerance, **extra}),
                 encoding="utf-8")
    return p


# --------------------------------------------------------------------------
# reading the report
# --------------------------------------------------------------------------
def test_line_rate_becomes_a_percentage(tmp_path):
    xml = write_xml(tmp_path, 0.0822, 36704, 446638)
    got = cr.read_coverage(xml)
    assert got["total_pct"] == pytest.approx(8.22)
    assert got["lines_covered"] == 36704
    assert got["lines_valid"] == 446638


def test_missing_report_is_an_error_not_a_zero(tmp_path):
    # A coverage file that was never written (suite failed, --no-cov-on-fail) must
    # not be read as "0% coverage" — that would fail a passing change for the wrong
    # reason, and hide the real cause of a red build.
    with pytest.raises(FileNotFoundError):
        cr.read_coverage(tmp_path / "nope.xml")


def test_report_without_line_rate_is_rejected(tmp_path):
    p = tmp_path / "coverage.xml"
    p.write_text('<?xml version="1.0" ?><coverage version="7.4"><packages/></coverage>',
                 encoding="utf-8")
    with pytest.raises(ValueError):
        cr.read_coverage(p)


# --------------------------------------------------------------------------
# the comparison
# --------------------------------------------------------------------------
def test_exactly_at_baseline_passes():
    v = cr.evaluate(8.22, 8.22, 0.10)
    assert v["ok"] is True
    assert v["delta_pp"] == pytest.approx(0.0)


def test_small_drop_inside_tolerance_passes():
    # Rounding noise: 8.15 vs 8.22 is a 0.07pp move, under the 0.10pp slack.
    assert cr.evaluate(8.15, 8.22, 0.10)["ok"] is True


def test_drop_beyond_tolerance_fails():
    v = cr.evaluate(8.05, 8.22, 0.10)
    assert v["ok"] is False
    assert v["delta_pp"] == pytest.approx(-0.17)


def test_improvement_passes_with_positive_delta():
    v = cr.evaluate(9.40, 8.22, 0.10)
    assert v["ok"] is True and v["delta_pp"] == pytest.approx(1.18)


def test_floor_is_baseline_minus_tolerance():
    assert cr.evaluate(8.12, 8.22, 0.10)["floor_pct"] == pytest.approx(8.12)


# --------------------------------------------------------------------------
# the gate
# --------------------------------------------------------------------------
def test_main_passes_at_the_measured_level(tmp_path, capsys):
    xml = write_xml(tmp_path, 0.0822, 36704, 446638)
    base = write_baseline(tmp_path)
    assert cr.main(["--xml", str(xml), "--baseline", str(base)]) == cr.PASS
    assert "PASS" in capsys.readouterr().out


def test_main_fails_on_a_regression(tmp_path, capsys):
    xml = write_xml(tmp_path, 0.0805, 35940, 446638)
    base = write_baseline(tmp_path)
    assert cr.main(["--xml", str(xml), "--baseline", str(base)]) == cr.REGRESSED
    err = capsys.readouterr().err
    assert "RATCHET FAILED" in err and "8.05" in err


def test_main_cannot_measure_without_a_report(tmp_path, capsys):
    base = write_baseline(tmp_path)
    assert cr.main(["--xml", str(tmp_path / "missing.xml"),
                    "--baseline", str(base)]) == cr.UNMEASURABLE
    assert "cannot measure" in capsys.readouterr().err


def test_tolerance_comes_from_the_baseline_file(tmp_path):
    xml = write_xml(tmp_path, 0.0810, 36173, 446638)   # 8.10, 0.12pp down
    base = write_baseline(tmp_path, tolerance=0.25)     # generous slack in the file
    assert cr.main(["--xml", str(xml), "--baseline", str(base)]) == cr.PASS


def test_cli_tolerance_overrides_the_file(tmp_path):
    xml = write_xml(tmp_path, 0.0810, 36173, 446638)
    base = write_baseline(tmp_path, tolerance=0.25)
    assert cr.main(["--xml", str(xml), "--baseline", str(base),
                    "--tolerance", "0.05"]) == cr.REGRESSED


def test_json_output_is_machine_readable(tmp_path, capsys):
    xml = write_xml(tmp_path, 0.0822, 36704, 446638)
    base = write_baseline(tmp_path)
    assert cr.main(["--xml", str(xml), "--baseline", str(base), "--json"]) == cr.PASS
    payload = json.loads(capsys.readouterr().out)
    assert payload["measured_pct"] == pytest.approx(8.22)
    assert payload["ok"] is True


# --------------------------------------------------------------------------
# raising the baseline
# --------------------------------------------------------------------------
def test_update_raises_the_baseline(tmp_path):
    xml = write_xml(tmp_path, 0.0900, 40197, 446638)
    base = write_baseline(tmp_path)
    assert cr.main(["--xml", str(xml), "--baseline", str(base),
                    "--update", "--sha", "abc123"]) == cr.PASS
    saved = json.loads(base.read_text())
    assert saved["total_pct"] == pytest.approx(9.00)
    assert saved["measured_sha"] == "abc123"


def test_update_never_lowers_the_baseline(tmp_path):
    # A suite that collected less must not be able to lower the bar for everyone
    # after it — that is how a ratchet silently becomes a rubber stamp.
    xml = write_xml(tmp_path, 0.0500, 22332, 446638)
    base = write_baseline(tmp_path, total_pct=8.22, tolerance=10.0)
    cr.main(["--xml", str(xml), "--baseline", str(base), "--update"])
    assert json.loads(base.read_text())["total_pct"] == pytest.approx(8.22)


def test_update_reports_when_nothing_changed(tmp_path, capsys):
    xml = write_xml(tmp_path, 0.0822, 36704, 446638)
    base = write_baseline(tmp_path)
    cr.main(["--xml", str(xml), "--baseline", str(base), "--update"])
    assert "baseline unchanged" in capsys.readouterr().out


def test_baseline_without_total_pct_is_rejected(tmp_path, capsys):
    p = tmp_path / "baseline.json"
    p.write_text(json.dumps({"tolerance_pp": 0.1}), encoding="utf-8")
    xml = write_xml(tmp_path, 0.0822)
    assert cr.main(["--xml", str(xml), "--baseline", str(p)]) == cr.UNMEASURABLE
    assert "total_pct" in capsys.readouterr().err


def test_the_committed_baseline_is_well_formed():
    committed = json.loads((REPO_ROOT / "ci" / "coverage_baseline.json").read_text())
    assert 0 < committed["total_pct"] < 100
    assert committed["tolerance_pp"] <= 1.0, "slack above 1pp would hide a real regression"
    assert committed["lines_valid"] > committed["lines_covered"]
