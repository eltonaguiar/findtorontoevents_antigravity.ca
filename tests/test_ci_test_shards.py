"""Tests for tools/ci_test_shards.py — the gate that keeps sharding honest.

The defect this file exists to prevent is silent under-testing: a shard split
that drops a test file (or duplicates one) still reports green. Every assertion
here is about partition completeness, determinism, and refusing to run empty.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools import ci_test_shards as shards


def _make(root: Path, names, sizes=None):
    """Create test_*.py files under root/tests with the given byte sizes."""
    sizes = sizes or {}
    (root / "tests").mkdir(parents=True, exist_ok=True)
    for n in names:
        p = root / "tests" / n
        p.write_text("x" * sizes.get(n, 10), encoding="utf-8")


def test_discover_only_test_files_sorted(tmp_path):
    _make(tmp_path, ["test_b.py", "test_a.py", "helper.py", "notes.txt"])
    found = [p.as_posix() for p in shards.discover(tmp_path)]
    assert found == ["tests/test_a.py", "tests/test_b.py"]


def test_discover_ignores_pycache(tmp_path):
    _make(tmp_path, ["test_a.py"])
    cache = tmp_path / "tests" / "__pycache__"
    cache.mkdir()
    (cache / "test_cached.py").write_text("", encoding="utf-8")
    assert [p.name for p in shards.discover(tmp_path)] == ["test_a.py"]


def test_split_covers_every_file_exactly_once(tmp_path):
    names = [f"test_{i:03d}.py" for i in range(37)]
    _make(tmp_path, names)
    files = shards.discover(tmp_path)
    parts = shards.split(files, 2, tmp_path)
    assert shards.verify(files, parts) == []
    flat = [f for shard in parts for f in shard]
    assert len(flat) == len(files)
    assert sorted(p.as_posix() for p in flat) == sorted(p.as_posix() for p in files)


def test_split_is_contiguous_in_sorted_order(tmp_path):
    """Adjacent files must stay together: that is what keeps coupled families
    (test_strategy_blocklist_*, test_money_ready_*) on one runner."""
    _make(tmp_path, [f"test_{i:02d}.py" for i in range(20)])
    files = shards.discover(tmp_path)
    parts = shards.split(files, 2, tmp_path)
    assert [p.as_posix() for p in parts[0]] == [p.as_posix() for p in files[: len(parts[0])]]
    assert [p.as_posix() for p in parts[1]] == [p.as_posix() for p in files[len(parts[0]) :]]


def test_split_balances_by_bytes_not_count(tmp_path):
    """One huge file must not land with all the small ones in a naive count split.

    A 5,000-byte file next to nine 10-byte ones is ~98% of the weight, so a
    byte-balanced cut isolates it. A count-balanced cut would put it with four
    others instead and leave the other shard nearly empty.
    """
    sizes = {"test_000.py": 5000}
    _make(tmp_path, ["test_000.py"] + [f"test_{i:03d}.py" for i in range(1, 10)], sizes)
    files = shards.discover(tmp_path)
    parts = shards.split(files, 2, tmp_path)
    assert shards.verify(files, parts) == []
    assert len(parts[0]) == 1 and parts[0][0].name == "test_000.py"
    assert len(parts[1]) == 9


def test_split_is_deterministic(tmp_path):
    _make(tmp_path, [f"test_{i:03d}.py" for i in range(25)])
    files = shards.discover(tmp_path)
    first = [[p.as_posix() for p in s] for s in shards.split(files, 3, tmp_path)]
    again = [[p.as_posix() for p in s] for s in shards.split(files, 3, tmp_path)]
    assert first == again


def test_every_shard_non_empty_when_files_outnumber_shards(tmp_path):
    _make(tmp_path, [f"test_{i}.py" for i in range(5)])
    files = shards.discover(tmp_path)
    for of in (1, 2, 3, 5):
        parts = shards.split(files, of, tmp_path)
        assert all(parts), f"a shard was empty for --of {of}"
        assert shards.verify(files, parts) == []


def test_verify_detects_a_dropped_file(tmp_path):
    _make(tmp_path, ["test_a.py", "test_b.py", "test_c.py"])
    files = shards.discover(tmp_path)
    parts = [[files[0]], [files[1]]]  # test_c.py dropped
    problems = shards.verify(files, parts)
    assert any("in no shard" in p for p in problems)


def test_verify_detects_a_duplicate(tmp_path):
    _make(tmp_path, ["test_a.py", "test_b.py"])
    files = shards.discover(tmp_path)
    parts = [[files[0]], [files[1], files[0]]]
    assert any("more than one shard" in p for p in shards.verify(files, parts))


def test_verify_detects_an_empty_shard(tmp_path):
    _make(tmp_path, ["test_a.py"])
    files = shards.discover(tmp_path)
    assert any("empty" in p for p in shards.verify(files, [files, []]))


def test_measured_weights_beat_byte_balance(tmp_path):
    """A small file that is slow must not be weighed by its size.

    Measured 2026-12-11: a byte-balanced cut produced 271 s vs 458 s legs because
    bytes do not predict a slow test. With durations supplied, the slow file is
    separated from the bulk even though it is tiny.
    """
    _make(tmp_path, ["test_fast_a.py", "test_fast_b.py", "test_slow.py"])
    files = shards.discover(tmp_path)
    durations = {"tests/test_slow.py": 300.0}
    parts = shards.split(files, 2, tmp_path, durations)
    assert shards.verify(files, parts) == []
    slow_shard = [p.name for p in parts[0] if p.name == "test_slow.py"] or [
        p.name for p in parts[1] if p.name == "test_slow.py"
    ]
    assert slow_shard == ["test_slow.py"]


def test_unmeasured_files_still_carry_a_small_weight(tmp_path):
    """A file with no timing must not weigh exactly 0, or runs of new files
    would silently pile onto one shard."""
    _make(tmp_path, ["test_new.py"], {"test_new.py": 400_000})
    files = shards.discover(tmp_path)
    assert shards.weights_for(files, tmp_path, {})[0] > 0


def test_load_weights_tolerates_missing_and_garbage(tmp_path):
    assert shards.load_weights(tmp_path / "absent.json") == {}
    bad = tmp_path / "bad.json"
    bad.write_text("not json", encoding="utf-8")
    assert shards.load_weights(bad) == {}
    mixed = tmp_path / "mixed.json"
    mixed.write_text('{"a.py": 1.5, "b.py": "x", "c.py": -2, "d.py": 0}', encoding="utf-8")
    assert shards.load_weights(mixed) == {"a.py": 1.5, "d.py": 0.0}


def test_load_weights_normalises_backslashes(tmp_path):
    p = tmp_path / "w.json"
    p.write_text('{"tests\\\\test_a.py": 2.0}', encoding="utf-8")
    assert shards.load_weights(p) == {"tests/test_a.py": 2.0}


def test_cli_print_emits_this_shards_files_only(tmp_path, capsys):
    _make(tmp_path, [f"test_{i:02d}.py" for i in range(10)])
    files = shards.discover(tmp_path)
    expected = shards.split(files, 2, tmp_path)[0]
    rc = shards.main(["--root", str(tmp_path), "--of", "2", "--no-weights", "--shard", "1", "--print"])
    out = capsys.readouterr().out.split()
    assert rc == 0
    assert out == [p.as_posix() for p in expected]


def test_cli_verify_fails_on_a_bad_assignment(tmp_path, monkeypatch, capsys):
    _make(tmp_path, ["test_a.py", "test_b.py"])
    monkeypatch.setattr(shards, "split", lambda files, of, root, durations=None: [[files[0]], []])
    rc = shards.main(["--root", str(tmp_path), "--of", "2", "--verify"])
    assert rc == 2
    assert "empty" in capsys.readouterr().err


def test_cli_rejects_zero_shards(tmp_path):
    _make(tmp_path, ["test_a.py"])
    with pytest.raises(ValueError):
        shards.split(shards.discover(tmp_path), 0, tmp_path)


def test_cli_rejects_out_of_range_shard(tmp_path):
    _make(tmp_path, ["test_a.py"])
    with pytest.raises(SystemExit):
        shards.main(["--root", str(tmp_path), "--of", "2", "--shard", "3", "--print"])


# --- the weights file must actually be used -------------------------------- #
# Measured weights from tools/measure_test_costs.py are nested:
#   {"_meta": {...}, "files": {"tests/test_a.py": 1.2}, "failed": {...}}
# load_weights first understood only the flat form, so it returned {} for the real
# file, the split fell back to bytes, and `--verify` still passed. The split looked
# unchanged and nothing said so. These pin both halves of the fix.


def test_load_weights_accepts_the_measure_tool_shape(tmp_path):
    import json

    p = tmp_path / "w.json"
    p.write_text(
        json.dumps({"_meta": {"mode": "merge"}, "files": {"tests/test_a.py": 4.0}, "failed": {}}),
        encoding="utf-8",
    )
    assert shards.load_weights(p) == {"tests/test_a.py": 4.0}


def test_load_weights_still_accepts_the_flat_shape(tmp_path):
    import json

    p = tmp_path / "w.json"
    p.write_text(json.dumps({"tests/test_a.py": 2.0}), encoding="utf-8")
    assert shards.load_weights(p) == {"tests/test_a.py": 2.0}


def test_require_weights_fails_when_nothing_usable_was_loaded(tmp_path, capsys):
    """A silent fallback to bytes is the defect; --require-weights makes it red."""
    import json

    _make(tmp_path, ["test_a.py", "test_b.py"])
    w = tmp_path / "w.json"
    # No usable entries: a non-numeric value is skipped by load_weights, so the
    # split would fall back to bytes without saying anything.
    w.write_text(json.dumps({"_meta": {"mode": "merge"}, "files": {"tests/test_a.py": "n/a"}}), encoding="utf-8")
    rc = shards.main(
        ["--root", str(tmp_path), "--of", "2", "--verify", "--weights", str(w), "--require-weights"]
    )
    assert rc == shards.EXIT_USAGE
    assert "yielded no usable per-file entries" in capsys.readouterr().err


def test_without_require_weights_it_warns_instead_of_failing(tmp_path, capsys):
    import json

    _make(tmp_path, ["test_a.py", "test_b.py"])
    w = tmp_path / "w.json"
    w.write_text(json.dumps({"_meta": {"mode": "merge"}, "files": {"tests/test_a.py": "n/a"}}), encoding="utf-8")
    rc = shards.main(["--root", str(tmp_path), "--of", "2", "--verify", "--weights", str(w)])
    assert rc == shards.EXIT_OK
    assert "::warning title=ci-shards::" in capsys.readouterr().err


def test_require_weights_without_weights_is_a_usage_error(tmp_path, capsys):
    _make(tmp_path, ["test_a.py", "test_b.py"])
    rc = shards.main(["--root", str(tmp_path), "--of", "2", "--verify", "--require-weights"])
    assert rc == shards.EXIT_USAGE
    assert "--require-weights needs --weights" in capsys.readouterr().err
