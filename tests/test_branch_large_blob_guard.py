"""Unit test for the branch large-blob guard's decision logic (no network, no clone).

Pins the three behaviours that matter:
  * a blob on >= N branches is a finding, ranked by WASTED bytes (size x copies-1);
  * the same blob already present on main is NOT a finding (it is normal content);
  * a blob below the size threshold is ignored however many branches carry it.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import branch_large_blob_guard as guard  # noqa: E402

MB = 1024 * 1024


def entry(sha, size_mb, path="big.bin"):
    return {"type": "blob", "sha": sha, "size": int(size_mb * MB), "path": path}


def test_duplicate_across_branches_is_a_finding_ranked_by_waste():
    entries = {
        "b1": [entry("aaa", 30, "a.bin"), entry("bbb", 25, "b.bin")],
        "b2": [entry("aaa", 30, "a.bin"), entry("bbb", 25, "b.bin")],
        "b3": [entry("aaa", 30, "a.bin")],
    }
    res = guard.scan(entries, main_shas=set(), min_bytes=20 * MB, min_copies=3)
    assert len(res["findings"]) == 1
    row = res["findings"][0]
    assert row["blob"] == "aaa"
    assert row["branch_count"] == 3
    assert row["wasted_bytes"] == 30 * MB * 2      # size x (copies - 1)


def test_blob_already_on_main_is_not_a_finding():
    entries = {"b1": [entry("aaa", 30)], "b2": [entry("aaa", 30)], "b3": [entry("aaa", 30)]}
    res = guard.scan(entries, main_shas={"aaa"}, min_bytes=20 * MB, min_copies=3)
    assert res["findings"] == []
    assert len(res["on_main_only"]) == 1


def test_small_blob_is_ignored_however_many_branches():
    entries = {f"b{i}": [entry("small", 5)] for i in range(10)}
    res = guard.scan(entries, main_shas=set(), min_bytes=20 * MB, min_copies=3)
    assert res["findings"] == []


def test_two_copies_below_min_branch_copies_is_not_a_finding():
    entries = {"b1": [entry("aaa", 30)], "b2": [entry("aaa", 30)]}
    res = guard.scan(entries, main_shas=set(), min_bytes=20 * MB, min_copies=3)
    assert res["findings"] == []


def test_paths_are_capped_and_deduped():
    entries = {f"b{i}": [entry("aaa", 30, "x.bin")] for i in range(3)}
    res = guard.scan(entries, main_shas=set(), min_bytes=20 * MB, min_copies=3)
    assert res["findings"][0]["sample_paths"] == ["x.bin"]
