"""Tests for the append-only registry check (the 2026-12-04 stale-tree revert)."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import importlib.util

_SPEC = importlib.util.spec_from_file_location(
    "check_registry_append_only",
    os.path.join(os.path.dirname(__file__), "..", "tools", "check_registry_append_only.py"))
mod = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(mod)


def _w(path, ids):
    path.write_text(json.dumps({"hypotheses": [
        {"id": i, "asset_class": "CRYPTO", "status": "PRE_REGISTERED"} for i in ids]}),
        encoding="utf-8")
    return str(path)


def test_append_only_passes_when_nothing_is_removed(tmp_path, capsys):
    before = _w(tmp_path / "before.json", ["H-1", "H-2"])
    after = _w(tmp_path / "after.json", ["H-1", "H-2", "H-3"])
    assert mod.main([before, after]) == 0
    assert "none removed" in capsys.readouterr().out


def test_append_only_fails_on_the_2026_12_04_revert(tmp_path, capsys):
    before = _w(tmp_path / "before.json", ["H-243", "IH-01", "H-306", "H-315"])
    after = _w(tmp_path / "after.json", ["H-243", "H-243"])
    assert mod.main([before, after]) == 1
    err = capsys.readouterr().err
    for gone in ("IH-01", "H-306", "H-315"):
        assert gone in err, err


def test_removal_is_allowed_only_when_named(tmp_path):
    before = _w(tmp_path / "before.json", ["H-1", "H-2"])
    after = _w(tmp_path / "after.json", ["H-1"])
    assert mod.main([before, after]) == 1
    assert mod.main([before, after, "--allow", "H-2"]) == 0


def test_empty_previous_registry_is_not_a_failure(tmp_path, capsys):
    before = tmp_path / "before.json"
    before.write_text("", encoding="utf-8")
    after = _w(tmp_path / "after.json", ["H-1"])
    assert mod.main([str(before), after]) == 0
    assert "first landing" in capsys.readouterr().out


def test_duplicate_ids_in_the_new_file_do_not_count_as_removal(tmp_path):
    """The 2026-12-04 revert re-introduced five duplicate pairs; a dup is a separate
    failure (test_hypothesis_registry_ids) and must not be reported as a deletion."""
    before = _w(tmp_path / "before.json", ["H-243", "IH-01"])
    after = _w(tmp_path / "after.json", ["H-243", "H-243", "IH-01"])
    assert mod.main([before, after]) == 0
