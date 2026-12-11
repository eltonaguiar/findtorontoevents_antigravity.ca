"""Unit tests for tools/measure_test_costs.py.

The measuring tool feeds tools/ci_test_shards.py, so its failure modes are subtle:
a merge that silently drops a file makes that file fall back to a byte floor, and
a merge that averages two measurements hides a slow runner. These tests pin the
merge arithmetic and the pytest invocation, not the (slow, CI-only) measurement.
"""
from __future__ import annotations

import json

from tools import measure_test_costs as mtc


def _write(path, payload):
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_merge_takes_the_max_of_two_measurements(tmp_path):
    a = _write(tmp_path / "a.json", {"files": {"tests/test_a.py": 3.0, "tests/test_b.py": 9.0}})
    b = _write(tmp_path / "b.json", {"files": {"tests/test_a.py": 5.0, "tests/test_c.py": 1.0}})
    files, failed, sources, startups = mtc.merge([a, b])
    assert files == {"tests/test_a.py": 5.0, "tests/test_b.py": 9.0, "tests/test_c.py": 1.0}
    assert failed == {}
    assert len(sources) == 2


def test_merge_unions_failures_instead_of_dropping_them(tmp_path):
    a = _write(tmp_path / "a.json", {"files": {"tests/test_a.py": 0.2}, "failed": {"tests/test_a.py": "pytest exit 1"}})
    b = _write(tmp_path / "b.json", {"files": {"tests/test_b.py": 0.3}, "failed": {"tests/test_b.py": "pytest exit 2"}})
    files, failed, _, _ = mtc.merge([a, b])
    assert failed == {"tests/test_a.py": "pytest exit 1", "tests/test_b.py": "pytest exit 2"}
    # A failed file keeps its (short) duration: it is then visible in the weights
    # file as a fast file with a failure note, not silently missing.
    assert files["tests/test_a.py"] == 0.2


def test_merge_mode_writes_a_consumable_weights_file(tmp_path):
    a = _write(tmp_path / "a.json", {"files": {"tests/test_a.py": 2.5}})
    out = tmp_path / "weights.json"
    assert mtc.main(["--merge", str(a), "--out", str(out)]) == 0
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["files"] == {"tests/test_a.py": 2.5}
    assert payload["_meta"]["mode"] == "merge"
    assert payload["_meta"]["files"] == 1


def test_the_measured_command_does_not_pay_for_coverage():
    cmd = mtc._pytest_command(__import__("pathlib").Path("tests/test_a.py"), cov_supported=True)
    assert "--no-cov" in cmd
    assert "no:cacheprovider" in cmd
    assert "tests/test_a.py" in cmd


def test_the_cov_flag_is_dropped_when_the_plugin_is_absent():
    """An unknown flag exits 4 before collecting, which reads as a 0.4 s test."""
    cmd = mtc._pytest_command(__import__("pathlib").Path("tests/test_a.py"), cov_supported=False)
    assert "--no-cov" not in cmd
    assert "-p" in cmd and "no:cacheprovider" in cmd


def test_bad_shard_arguments_are_rejected(tmp_path):
    import pytest

    with pytest.raises(SystemExit):
        mtc.main(["--shard", "3", "--of", "2", "--out", str(tmp_path / "x.json")])


def test_startup_is_subtracted_and_floored_at_zero():
    """A shard pays startup once; charging it per file over-weights tiny files.

    Observed 2026-12-11: predicted 363/363/364, actual 336/183/238.
    """
    assert mtc.adjust_for_startup(0.9, 0.4) == 0.5
    assert mtc.adjust_for_startup(0.2, 0.4) == 0.0
    assert mtc.adjust_for_startup(3.8, 0.0) == 3.8
    assert mtc.adjust_for_startup(1.0, 1.0) == 0.0


def test_merge_keeps_each_runners_startup_for_provenance(tmp_path):
    a = _write(tmp_path / "a.json", {"_meta": {"startup_s": 0.41}, "files": {"tests/test_a.py": 2.0}})
    b = _write(tmp_path / "b.json", {"_meta": {"startup_s": 0.37}, "files": {"tests/test_b.py": 3.0}})
    _, _, _, startups = mtc.merge([a, b])
    assert startups == {"a.json": 0.41, "b.json": 0.37}
