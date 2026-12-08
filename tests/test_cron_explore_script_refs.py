"""Tests for tools/cron_explore_strategies.py step 5 (the validation gauntlet).

Step 5 called tools/etf_momentum_validate.py, which has never existed on
origin/main (`git cat-file -e origin/main:tools/etf_momentum_validate.py` fails
and the GitHub commit listing for that path is empty), so every strategy-
exploration run logged python's exit-2 "can't open file" as a bare FAILED that
reads like a failed validation. These tests pin the replacement contract:

  * a `run([... "tools/<name>.py" ...])` literal must point at a file that
    exists, so the next phantom reference fails here instead of in the cron log;
  * a script that is allowed to be absent must be listed in OPTIONAL_SKIPS with
    a reason and must be invoked through run_optional(), which logs a named
    SKIPPED line;
  * run_optional() still fails loudly (MISSING) for a script nobody declared
    optional, and still runs the script when it is present.
"""
import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
SCRIPT = TOOLS / "cron_explore_strategies.py"

sys.path.insert(0, str(TOOLS))

import cron_explore_strategies as C  # noqa: E402

SOURCE = SCRIPT.read_text(encoding="utf-8")


def direct_tool_refs():
    """Every `"tools/<name>.py"` literal the pipeline hands to run()."""
    return sorted(set(re.findall(r'"tools/([A-Za-z0-9_.\-]+\.py)"', SOURCE)))


def optional_skips_from_source():
    """OPTIONAL_SKIPS as written, without importing (import-time side effects)."""
    tree = ast.parse(SOURCE)
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "OPTIONAL_SKIPS" for t in node.targets):
            return ast.literal_eval(node.value)
    raise AssertionError("OPTIONAL_SKIPS is not defined at module level")


# ------------------------------------------------------- no dangling references
def test_every_directly_invoked_tool_script_exists():
    missing = [n for n in direct_tool_refs() if not (TOOLS / n).is_file()]
    assert not missing, (
        f"cron_explore_strategies.py runs tools/{{{'|'.join(missing)}}} but the file(s) "
        "are not in the checkout; either commit the module or route it through "
        "run_optional() with an OPTIONAL_SKIPS reason")


def test_missing_scripts_are_never_run_directly():
    """A script declared optional (and absent) must not also be a direct run()."""
    declared = optional_skips_from_source()
    bad = [n for n in declared
           if not (TOOLS / n).is_file() and n in direct_tool_refs()]
    assert not bad, (
        f"{bad} are declared optional but still invoked as \"tools/<name>.py\" "
        "directly; use run_optional() so the absence is a named SKIPPED line")


def test_optional_skip_reasons_are_real():
    declared = optional_skips_from_source()
    assert "etf_momentum_validate.py" in declared
    for name, reason in declared.items():
        assert reason and len(reason) > 10, f"{name} has no usable reason: {reason!r}"


def test_step_five_goes_through_run_optional():
    assert 'run_optional("etf_momentum_validate.py"' in SOURCE


# --------------------------------------------------- run_optional() behaviour
def _capture_log(monkeypatch):
    lines = []
    monkeypatch.setattr(C, "log", lambda msg: lines.append(msg))
    return lines


def test_absent_optional_script_skips_with_the_reason(tmp_path, monkeypatch):
    (tmp_path / "tools").mkdir()
    monkeypatch.setattr(C, "ROOT", str(tmp_path))
    monkeypatch.setattr(C, "run", lambda *a, **k: (_ for _ in ()).throw(
        AssertionError("run() must not be called for an absent optional script")))
    lines = _capture_log(monkeypatch)

    assert C.run_optional("etf_momentum_validate.py", "etf_momentum_validate.py") is False
    joined = "\n".join(lines)
    assert "SKIPPED etf_momentum_validate.py" in joined
    assert C.OPTIONAL_SKIPS["etf_momentum_validate.py"] in joined
    assert "FAILED" not in joined


def test_present_optional_script_is_still_run(tmp_path, monkeypatch):
    tools = tmp_path / "tools"
    tools.mkdir()
    (tools / "etf_momentum_validate.py").write_text("print('ok')\n", encoding="utf-8")
    monkeypatch.setattr(C, "ROOT", str(tmp_path))
    calls = []

    def fake_run(cmd, desc, **kw):
        calls.append((cmd, desc))
        return True

    monkeypatch.setattr(C, "run", fake_run)
    _capture_log(monkeypatch)

    assert C.run_optional("etf_momentum_validate.py", "etf_momentum_validate.py") is True
    assert calls == [([sys.executable, "tools/etf_momentum_validate.py"],
                      "etf_momentum_validate.py")]


def test_undeclared_missing_script_fails_loudly(tmp_path, monkeypatch):
    (tmp_path / "tools").mkdir()
    monkeypatch.setattr(C, "ROOT", str(tmp_path))
    monkeypatch.setattr(C, "run", lambda *a, **k: (_ for _ in ()).throw(
        AssertionError("run() must not be called for a missing script")))
    lines = _capture_log(monkeypatch)

    assert C.run_optional("not_a_real_tool.py", "not_a_real_tool.py") is False
    assert "MISSING: tools/not_a_real_tool.py" in "\n".join(lines)
