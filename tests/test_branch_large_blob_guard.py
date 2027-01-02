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


def test_scan_uses_owner_pat_before_workflow_token():
    """The 2026-12-27 scheduled scan died on GITHUB_TOKEN's installation rate
    limit (HTTP 403 on /git/trees). Prefer GH_PAT; keep the workflow token as
    the fallback when the secret is absent."""
    wf = (
        Path(__file__).resolve().parents[1]
        / ".github" / "workflows" / "branch-large-file-dup-guard.yml"
    ).read_text(encoding="utf-8")
    assert "secrets.GH_PAT || secrets.GITHUB_TOKEN" in wf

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


def test_rate_limit_wait_prefers_retry_after():
    h = {"Retry-After": "30", "x-ratelimit-remaining": "0", "x-ratelimit-reset": "9999999999"}
    assert guard.rate_limit_wait(h, backoff=8.0, now=1000.0) == 30.0


def test_rate_limit_wait_uses_reset_when_primary_limit_is_exhausted():
    # remaining=0: the reset (not the 8s backoff) is what makes the retry succeed.
    h = {"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1060"}
    assert guard.rate_limit_wait(h, backoff=8.0, now=1000.0) == 65.0


def test_rate_limit_wait_falls_back_to_backoff_for_secondary_limit():
    h = {"x-ratelimit-remaining": "4000", "x-ratelimit-reset": "1060"}
    assert guard.rate_limit_wait(h, backoff=8.0, now=1000.0) == 8.0


def test_rate_limit_wait_refuses_to_sleep_an_hour():
    h = {"x-ratelimit-remaining": "0", "x-ratelimit-reset": "10000"}
    try:
        guard.rate_limit_wait(h, backoff=8.0, now=1000.0)
    except RuntimeError as e:
        assert "rate limit resets" in str(e)
    else:
        raise AssertionError("a reset beyond the cap must raise, not sleep")
