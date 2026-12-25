"""Every inline ``python3 - <<'PYEOF'`` block in db-sync-to-mirror.yml must compile.

Why this exists
-----------------
Run 51744465525 (2026-12-25 07:05Z) was the first scheduled run of the #2747
workflow. The export ran, the upload ran, and then the Import step died at
Python parse time:

    File "<stdin>", line 62
      result = json.loads(raw)
  IndentationError: unexpected indent

The cause was a botched edit in #2709 (``fa56df4d20a97``) which left three lines
of the Import step's heredoc indented four spaces deeper than their neighbours:
the old ``with urllib.request.urlopen(...) as resp:`` block was replaced by
``status, raw = call(url, timeout=300)`` at one indent level while the body lines
below it kept the deeper indentation. Nothing in CI parsed the heredoc, so the
syntax error shipped to production.

This test compiles every ``python3 - <<'PYEOF'`` block of the workflow (the same
dedent the shell does when the heredoc starts at the first content line) and
fails with the file, step and line number if any block does not compile.
"""
from __future__ import annotations

import re
import textwrap
from pathlib import Path

import pytest
import yaml

WORKFLOW = (
    Path(__file__).resolve().parents[1]
    / ".github"
    / "workflows"
    / "db-sync-to-mirror.yml"
)

START_RE = re.compile(r"^\s*python3?\s+-\s+<<-?\s*['\"]?([A-Za-z_][A-Za-z0-9_]*)['\"]?\s*$")


def _python_blocks() -> list[tuple[str, int, str]]:
    doc = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    out: list[tuple[str, int, str]] = []
    for job in doc.get("jobs", {}).values():
        for step in job.get("steps", []):
            run = step.get("run") or ""
            if not isinstance(run, str):
                continue
            lines = run.splitlines()
            i = 0
            while i < len(lines):
                m = START_RE.match(lines[i])
                if not m:
                    i += 1
                    continue
                tag = m.group(1)
                j = i + 1
                while j < len(lines) and lines[j].strip() != tag:
                    j += 1
                if j >= len(lines):
                    out.append((step.get("name", "<unnamed>"), i + 1, "UNTERMINATED"))
                    i += 1
                    continue
                body = textwrap.dedent("\n".join(lines[i + 1:j]))
                out.append((step.get("name", "<unnamed>"), i + 1, body))
                i = j + 1
    return out


def test_the_workflow_has_python_heredocs() -> None:
    blocks = _python_blocks()
    assert blocks, "db-sync-to-mirror.yml no longer has any python3 heredoc"
    assert any(name == "Import databases into torontoevent.net" for name, _, _ in blocks), (
        "the Import step heredoc was not found"
    )


@pytest.mark.parametrize("step,line,body", _python_blocks(),
                         ids=lambda v: str(v) if isinstance(v, int) else "")
def test_every_python_heredoc_in_db_sync_compiles(step: str, line: int, body: str) -> None:
    if body == "UNTERMINATED":
        pytest.fail(f"step {step!r} heredoc starting at run line {line} has no closing tag")
    try:
        compile(body, f"{WORKFLOW.name}:{step}:{line}", "exec")
    except SyntaxError as exc:
        pytest.fail(
            f"{step!r} heredoc (run line {line}) does not compile: "
            f"{type(exc).__name__}: {exc.msg} at heredoc line {exc.lineno}"
        )
