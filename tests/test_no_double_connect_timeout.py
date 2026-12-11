"""Issue #2123: `get_stocks_creds()` already returns connect_timeout / read_timeout.

Re-passing either as a keyword raises

    TypeError: Connection() got multiple values for keyword argument 'connect_timeout'

and in `auto-shutdown-monitor` that TypeError was swallowed by `|| true`, so a green workflow
never connected to the database. This pins the failure mode and stops the anti-pattern returning.

Note it is only the TIMEOUT keys that collide: passing `cursorclass` or `charset` alongside
`**get_stocks_creds()` is correct and is used in ~25 places, so those must not be flagged.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from tools import db_env  # noqa: E402

SPREAD = re.compile(r"\*\*\s*get_(?:stocks|backtests)_creds\(\)\s*,")
TIMEOUT_KEY = re.compile(r"\b(connect_timeout|read_timeout)\s*=")
SKIP_DIRS = {".git", "node_modules", "venv", ".venv", "__pycache__"}
SELF = Path(__file__).resolve()


def _call_after(text: str, pos: int) -> str:
    """Return the argument text of the call starting just before `pos`, paren-balanced."""
    depth, out = 1, []
    for ch in text[pos:pos + 800]:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                break
        out.append(ch)
    return "".join(out)


def test_creds_really_contain_connect_timeout():
    assert "connect_timeout" in db_env.get_stocks_creds(raise_on_missing=False)
    assert "read_timeout" in db_env.get_stocks_creds(raise_on_missing=False)


def test_double_pass_is_a_typeerror():
    creds = db_env.get_stocks_creds(raise_on_missing=False)
    with pytest.raises(TypeError):
        (lambda **kw: kw)(**creds, connect_timeout=15)


def test_no_module_passes_a_timeout_twice():
    offenders = []
    for path in REPO.rglob("*.py"):
        if any(part in SKIP_DIRS for part in path.parts) or path.resolve() == SELF:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for m in SPREAD.finditer(text):
            if TIMEOUT_KEY.search(_call_after(text, m.end())):
                line = text[:m.start()].count("\n") + 1
                offenders.append(f"{path.relative_to(REPO)}:{line}")
    assert offenders == [], "connect_timeout/read_timeout passed twice: " + ", ".join(offenders)
