"""Guard tests for tools/real30.py, the reproducible form of the TIME_EXIT measurement.

The measurement itself needs the live MySQL host and the stocks password, so it
cannot run in CI. These tests pin the parts that made the original throwaway
script unusable as evidence: that the source list is recorded in the file (not
read from /tmp), that no credentials are read from the home directory, and that
the module keeps its "as shipped" gate when it is imported rather than patching
auto_shutdown_monitor's globals at import time.
"""
from __future__ import annotations

import ast
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "tools" / "real30.py"


def _tree() -> ast.Module:
    assert SCRIPT.exists(), f"missing {SCRIPT}"
    return ast.parse(SCRIPT.read_text(encoding="utf-8"))


def test_the_source_list_is_recorded_in_the_file():
    """The 2026-12-24 run read /tmp/w2/top30.txt, which does not survive a checkout."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("real30_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    assert len(module.SOURCES_30) == 30, module.SOURCES_30
    assert len(set(module.SOURCES_30)) == 30, "the list has duplicates"
    assert module.SOURCES_30[0] == "multi_asset_copytrader"
    # The size slices the finding is corroborated at must nest inside the list.
    for size in module.SENSITIVITY_SIZES:
        assert 0 < size < len(module.SOURCES_30)


def test_it_never_reads_credentials_from_the_home_directory():
    """The throwaway script parsed a password file in $HOME; the repo loader does not.

    Checked on the module's code rather than its prose: the docstring explains the
    old behaviour and names the file, so a whole-file grep would fail on the
    explanation rather than on a real access.
    """
    tree = _tree()
    code_strings = [
        node.value for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
        and node is not tree.body[0].value  # skip the module docstring
    ]
    joined = "\n".join(code_strings)
    assert "dbpasses" not in joined, (
        "the credential file must go through tools.db_env, not be parsed here")
    assert "Path.home()" not in joined
    text = SCRIPT.read_text(encoding="utf-8")
    assert "monitor.connect()" in text, "the connection must come from the monitor"
    # The password must reach the loader through the environment, never a literal.
    assert not any(s.isdigit() and len(s) > 12 for s in code_strings), (
        "a long numeric literal looks like an embedded secret")


def test_the_shipped_gate_is_not_patched_at_import_time():
    """Importing this module must not change auto_shutdown_monitor's verdict inputs.

    The TIME_EXIT patch is global by nature (that is how the shipped query gets
    rebuilt), so it is done inside _measure() and restored in a finally. If it
    happened at module import, anything importing real30.py would silently grade
    every source under the widened gate.
    """
    tree = _tree()
    top_level_assignments = [
        node for node in tree.body
        if isinstance(node, ast.Assign)
        and any(isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name)
                and t.value.id == "monitor" for t in node.targets)
    ]
    assert not top_level_assignments, (
        "module-level assignment to a monitor attribute: the patch would leak")


def test_read_only_verbs_only():
    """A reproduction script must not be able to write: no DML/DDL in any string."""
    text = SCRIPT.read_text(encoding="utf-8").upper()
    for verb in ("INSERT ", "UPDATE ", "DELETE ", "DROP ", "ALTER ", "TRUNCATE "):
        assert verb not in text, f"{verb.strip()} appears - this script must be read-only"
