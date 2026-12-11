"""Static guard: no connect() may **-expand a creds helper AND pass its own timeouts.

`tools/db_env.get_stocks_creds()` / `get_backtests_creds()` / `get_backups_creds()`
already return `connect_timeout` and `read_timeout`. Adding either keyword again
raises

    TypeError: Connection() got multiple values for keyword argument 'connect_timeout'

*before* any socket opens. Issue #2123 reported five such sites; the one on a CI
path (`tools/daily_top_picks_filter.py`) was invisible because the call sat inside
`except Exception:` and fell back to a legacy password path, so the job stayed green.

The rule is deliberately narrow — flag only `connect(**some_creds(), timeout=...)`
where the expansion is the *call itself*. That is the actual defect. A caller that
copies the dict first (`creds = get_stocks_creds(); creds.pop("connect_timeout")`)
passes a Name, not a Call, and is correct, as is one that filters keys into a new
dict. Being narrow keeps this guard from flagging the six look-alikes the issue
verified as safe.
"""
from __future__ import annotations

import ast
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

TIMEOUT_KWARGS = {"connect_timeout", "read_timeout", "write_timeout"}


def _tracked_python_files() -> list[Path]:
    """Every git-tracked .py file, so vendored/.venv trees are never scanned."""
    try:
        out = subprocess.run(
            ["git", "ls-files", "*.py"],
            cwd=ROOT, capture_output=True, text=True, check=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        return sorted(p for p in ROOT.rglob("*.py") if ".venv" not in p.parts)
    return [ROOT / line for line in out.splitlines() if line]


def _callee_name(node: ast.AST) -> str:
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Name):
        return node.id
    return ""


def offending_sites(source: str) -> list[int]:
    """Line numbers of connect() calls that re-pass a timeout the creds already hold."""
    hits: list[int] = []
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return hits
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if not _callee_name(node.func).endswith("connect"):
            continue
        explicit = {kw.arg for kw in node.keywords if kw.arg in TIMEOUT_KWARGS}
        if not explicit:
            continue
        for kw in node.keywords:
            if kw.arg is not None:
                continue  # only the **expansion can collide
            value = kw.value
            if isinstance(value, ast.Call) and _callee_name(value.func).endswith("creds"):
                hits.append(node.lineno)
                break
    return hits


def test_no_connect_call_removes_its_own_timeout_by_collision():
    offenders: list[str] = []
    for path in _tracked_python_files():
        try:
            source = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for lineno in offending_sites(source):
            rel = path.relative_to(ROOT).as_posix()
            offenders.append(f"{rel}:{lineno}")
    assert not offenders, (
        "connect() re-passes a timeout that the creds dict already contains; "
        "copy the dict and pop the key first "
        "(see issue #2123):\n  " + "\n  ".join(offenders)
    )


def test_guard_detects_the_reported_defect():
    """The pattern the guard exists for is still recognised."""
    source = (
        "import pymysql\n"
        "from tools.db_env import get_stocks_creds\n"
        "def connect():\n"
        "    return pymysql.connect(**get_stocks_creds(), connect_timeout=20)\n"
    )
    assert offending_sites(source) == [4]


def test_guard_accepts_the_canonical_pop_pattern():
    source = (
        "import pymysql\n"
        "from tools.db_env import get_stocks_creds\n"
        "def connect():\n"
        "    creds = get_stocks_creds()\n"
        "    creds.pop('connect_timeout', None)\n"
        "    return pymysql.connect(**creds, connect_timeout=20)\n"
    )
    assert offending_sites(source) == []


def test_guard_ignores_a_connect_without_explicit_timeouts():
    source = (
        "import pymysql\n"
        "from tools.db_env import get_stocks_creds\n"
        "pymysql.connect(**get_stocks_creds())\n"
    )
    assert offending_sites(source) == []
