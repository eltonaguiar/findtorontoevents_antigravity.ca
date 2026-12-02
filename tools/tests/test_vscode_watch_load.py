"""Tests for tools/vscode_watch_load.py.

The tool's only job is to tell the truth about watcher/search scope, so the
glob translation (which decides what gets pruned) is pinned here.
"""

import json
import os
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools import vscode_watch_load as vwl  # noqa: E402


@pytest.mark.parametrize(
    "pattern,path,expected",
    [
        (".venv/**", ".venv/lib/python3.13/site-packages", True),
        (".venv/**", ".venv", True),
        ("**/.venv/**", "pkg/.venv/lib", True),
        (".venv/**", "src/.venv/lib", False),  # anchored to the workspace root
        ("**/node_modules/**", "job_app_helper/node_modules/pkg", True),
        ("**/data/**", "alpha_engine/data", True),
        ("**/data/**", "metadata/report.md", False),
        ("**/*.log", "a/b/run.log", True),
        ("**/*.log", "a/b/run.log.gz", False),
        ("wt-*/**", "wt-llama3.1-8b__ollama__hermes/out", True),
        ("wt-*/**", "STOCKS/wt-foo/out", False),
        ("ZOOCODE/**", "ZOOCODE", True),
        ("ZOOCODE/**", "docs/ZOOCODE/x", False),
    ],
)
def test_glob_translation(pattern, path, expected):
    assert vwl.PathMatcher([pattern]).matches(path) is expected


def test_jsonc_comments_and_trailing_commas():
    text = """
    {
      // line comment
      "a": 1, /* block */
      "b": ["x", "y",],
    }
    """
    assert json.loads(vwl._strip_jsonc(text)) == {"a": 1, "b": ["x", "y"]}


def test_measure_prunes_excluded_directories(tmp_path):
    (tmp_path / ".venv" / "lib").mkdir(parents=True)
    (tmp_path / ".venv" / "lib" / "mod.py").write_text("x = 1\n")
    (tmp_path / "data" / "cache").mkdir(parents=True)
    (tmp_path / "data" / "cache" / "big.json").write_text("{}\n")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("print('hi')\n")

    settings = {"files.watcherExclude": {".venv/**": True, "**/data/**": True}}
    result = vwl.measure(str(tmp_path), settings, "watch")

    assert result["dirs"] == 2  # root + src
    assert result["files"] == 1
    assert result["py_files"] == 1
    assert result["pruned_dirs"] == 2


def test_search_scope_filters_files(tmp_path):
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / "run.log").write_text("noise\n")
    (tmp_path / "main.py").write_text("print(1)\n")

    settings = {"search.exclude": {"**/*.log": True}}
    watch = vwl.measure(str(tmp_path), settings, "watch")
    search = vwl.measure(str(tmp_path), settings, "search")

    assert watch["files"] == 2  # watcher ignores file-level patterns
    assert search["files"] == 1


def test_missing_settings_exits_nonzero(tmp_path):
    code = vwl.main(["--root", str(tmp_path), "--settings", str(tmp_path / "nope.json")])
    assert code == 2


def test_top_level_dir_crossing_budget_is_flagged(tmp_path, monkeypatch):
    """A single subtree that eats the inotify budget must be named, not averaged away."""
    monkeypatch.setattr(vwl, "_max_user_watches", lambda: 100)
    for i in range(3):
        (tmp_path / "big" / ("d%d" % i)).mkdir(parents=True)
    (tmp_path / "src").mkdir()
    (tmp_path / "main.py").write_text("x = 1\n")

    result = vwl.measure(str(tmp_path), {}, "watch")

    assert result["dir_budget_pct"] == 1.0
    assert result["dir_budget_watches"] == 1.0  # 1% of 100 watches
    # A subtree is charged for itself plus every in-scope directory beneath it.
    assert result["per_top_dirs"]["big"] == 4  # big + d0 + d1 + d2
    assert result["per_top_dirs"]["src"] == 1
    assert [item["dir"] for item in result["over_budget_dirs"]] == ["big"]
    assert result["over_budget_dirs"][0]["pct_of_budget"] == 4.0


def test_no_budget_flags_when_inotify_is_unreadable(tmp_path, monkeypatch):
    monkeypatch.setattr(vwl, "_max_user_watches", lambda: None)
    (tmp_path / "big").mkdir()
    result = vwl.measure(str(tmp_path), {})
    assert result["over_budget_dirs"] == []
    assert result["dir_budget_watches"] is None


def test_fail_on_budget_exit_code(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(vwl, "_max_user_watches", lambda: 10)
    (tmp_path / "big" / "sub").mkdir(parents=True)
    settings = tmp_path / "settings.json"
    settings.write_text('{"files.watcherExclude": {}}')

    code = vwl.main(["--root", str(tmp_path), "--settings", str(settings), "--fail-on-budget"])

    assert code == 3
    assert "BUDGET FLAG: big" in capsys.readouterr().out


def test_budget_not_flagged_when_below_threshold(tmp_path, monkeypatch):
    monkeypatch.setattr(vwl, "_max_user_watches", lambda: 65536)
    (tmp_path / "src" / "pkg").mkdir(parents=True)
    result = vwl.measure(str(tmp_path), {}, "watch", dir_budget_pct=1.0)
    assert result["over_budget_dirs"] == []
