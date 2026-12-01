"""Tests for tools/check_json_strict.py.

These drive the real `git grep` path in a throwaway repository, because the two
bugs this file guards against were both pattern bugs that made the scan return a
confident empty result:

  * `\\s` is not POSIX ERE, so `git grep -E` matched nothing; and
  * `[,}]]` closes the bracket expression at the first `]`, so the pattern
    silently meant "comma-or-brace followed by a literal ]".

Neither shows up in a Python `re` test, because Python's `re` does not implement
POSIX character classes the same way. So the tests shell out to git for real.
"""
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import check_json_strict as cjs  # noqa: E402


def _repo(tmp_path: Path, files: dict[str, str]) -> Path:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=tmp_path, check=True)
    for name, content in files.items():
        p = tmp_path / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    return tmp_path


def test_detects_bare_nan(tmp_path):
    repo = _repo(tmp_path, {"a.json": '{"x": 1, "dsr": NaN}'})
    assert cjs.offenders(repo) == ["a.json"]


def test_detects_negative_nan_variant(tmp_path):
    repo = _repo(tmp_path, {"a.json": '{"x": -Infinity}'})
    assert cjs.offenders(repo) == ["a.json"]


def test_detects_infinity_inside_array(tmp_path):
    repo = _repo(tmp_path, {"a.json": '{"xs": [1.0, Infinity, 2.0]}'})
    assert cjs.offenders(repo) == ["a.json"]


def test_ignores_nan_inside_a_string(tmp_path):
    """"NaN" as a label is not a non-finite float — the strict parse decides."""
    repo = _repo(tmp_path, {"a.json": '{"label": "NaN", "note": "Infinity"}'})
    assert cjs.offenders(repo) == []


def test_ignores_clean_file(tmp_path):
    repo = _repo(tmp_path, {"a.json": '{"x": 1.5, "y": null}'})
    assert cjs.offenders(repo) == []


def test_null_fixed_file_passes(tmp_path):
    """The exact repair: non-finite values become null, not 0."""
    repo = _repo(tmp_path, {"a.json": '{"x": null}'})
    assert cjs.offenders(repo) == []


def test_reports_every_offending_file(tmp_path):
    repo = _repo(tmp_path, {
        "a.json": '{"x": NaN}',
        "nested/b.json": '{"y": [Infinity]}',
        "c.json": '{"z": 1}',
    })
    assert cjs.offenders(repo) == ["a.json", "nested/b.json"]


def test_scan_failure_returns_none_not_empty(tmp_path):
    """A tree that cannot be scanned must not look clean."""
    (tmp_path / "a.json").write_text('{"x": NaN}', encoding="utf-8")
    assert cjs.offenders(tmp_path) is None


def test_baseline_roundtrip(tmp_path):
    repo = _repo(tmp_path, {"a.json": '{"x": NaN}'})
    (repo / "tools").mkdir(exist_ok=True)
    cjs.baseline_path(repo).write_text(
        '{"baselined": {"a.json": "pre-existing"}}', encoding="utf-8"
    )
    assert cjs.load_baseline(repo) == {"a.json": "pre-existing"}


def test_missing_baseline_is_empty(tmp_path):
    repo = _repo(tmp_path, {"a.json": '{"x": 1}'})
    assert cjs.load_baseline(repo) == {}
