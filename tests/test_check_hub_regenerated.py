"""Tests for tools/check_hub_regenerated.py.

The defect it closes: strategy_hub.py can exit before writing the hub, and the
exploration workflow then compares HEAD's hub with itself (freshness PASS,
anchor PASS) and reports a green run. Measured: the published hub stayed at
2026-12-08T12:15:39Z across two scheduled runs while each log read
`strategy_hub.py ... FAILED (exit 1)`.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import check_hub_regenerated as guard  # noqa: E402


def _hub(path, stamp, rows=2):
    payload = {"generated_at": stamp,
               "strategies": [{"id": "R%d" % i} for i in range(rows)]}
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_advanced_stamp_passes(tmp_path):
    cur = _hub(tmp_path / "cur.json", "2026-12-09T01:22:58+00:00")
    prev = _hub(tmp_path / "prev.json", "2026-12-08T12:15:39+00:00")
    assert guard.main(["--hub", str(cur), "--previous", str(prev)]) == 0


def test_same_stamp_fails(tmp_path):
    cur = _hub(tmp_path / "cur.json", "2026-12-08T12:15:39+00:00")
    prev = _hub(tmp_path / "prev.json", "2026-12-08T12:15:39+00:00")
    assert guard.main(["--hub", str(cur), "--previous", str(prev)]) == 1


def test_older_stamp_fails(tmp_path):
    cur = _hub(tmp_path / "cur.json", "2026-12-08T06:00:00+00:00")
    prev = _hub(tmp_path / "prev.json", "2026-12-08T12:15:39+00:00")
    assert guard.main(["--hub", str(cur), "--previous", str(prev)]) == 1


def test_allow_unchanged_reports_but_passes(tmp_path, capsys):
    cur = _hub(tmp_path / "cur.json", "2026-12-08T12:15:39+00:00")
    prev = _hub(tmp_path / "prev.json", "2026-12-08T12:15:39+00:00")
    assert guard.main(["--hub", str(cur), "--previous", str(prev),
                       "--allow-unchanged"]) == 0
    assert "NOT REGENERATED" in capsys.readouterr().out


def test_missing_stamp_cannot_evaluate(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"strategies": []}), encoding="utf-8")
    good = _hub(tmp_path / "prev.json", "2026-12-08T12:15:39+00:00")
    assert guard.main(["--hub", str(bad), "--previous", str(good)]) == 2


def test_git_ref_reads_committed_hub():
    """The production invocation: --previous git:HEAD:<path> must resolve."""
    try:
        proc = subprocess.run(["git", "rev-parse", "--verify", "HEAD"],
                              cwd=ROOT, capture_output=True, text=True)
    except OSError as exc:
        pytest.skip("git cannot be executed here: %s" % exc)
    if proc.returncode != 0:
        pytest.skip("not a git checkout")
    try:
        payload, source = guard.load_payload("git:HEAD:docs/strategy_hub/strategies_hub.json")
    except RuntimeError as exc:
        pytest.skip("git not runnable in this checkout: %s" % exc)
    assert source.endswith("docs/strategy_hub/strategies_hub.json")
    assert payload.get("strategies"), "committed hub carries no strategies"
