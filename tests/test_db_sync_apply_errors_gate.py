"""The bidirectional sync must fail the job when an apply returns errors.

Why this exists
---------------
``.github/workflows/db-sync-bidirectional.yml`` accumulated
``stats['errors']`` from ``db_sync_apply.php`` into ``total_errors``, printed it
next to Applied/Skipped/Conflicts, and then never looked at it again. A response
with ``status: 'partial'`` and one or more errored rows therefore produced a
green job, and the mirror silently fell behind on exactly the rows that failed.

It also had a second silent-green path: a chunk whose apply attempts all raised
never reached a response, so it added no ``applied_ids``, no errors and no
failure - indistinguishable from a chunk that applied cleanly.

Both directions now gate: a non-zero errors count prints an ``::error`` naming
the count and the errored rows and exits non-zero, and a chunk that never
answers raises out of ``call_json`` (after waiting out a host outage, see
``test_db_sync_fastcgi_outage_wait.py``) instead of being counted as clean.

These tests execute the workflow's own embedded python block against a stub
endpoint - not a paraphrase of it - so the assertions stay true if the block is
edited.
"""
from __future__ import annotations

import io
import json
import re
import textwrap
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "db-sync-bidirectional.yml"

A_TO_B = "Sync findtorontoevents.ca  torontoevent.net"
B_TO_A = "Sync torontoevent.net  findtorontoevents.ca"

ENTRIES = [
    {"id": 1, "table_name": "creators", "operation": "UPDATE", "row_key": "id=1"},
    {"id": 2, "table_name": "creators", "operation": "UPDATE", "row_key": "id=2"},
]


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _step_code(step_name: str) -> str:
    text = WORKFLOW.read_text(encoding="utf-8")
    start = text.index(step_name)
    block = text[start:]
    m = re.search(r"<<'PYEOF'\n(.*?)\n[ \t]*PYEOF", block, re.S)
    assert m, f"{step_name} no longer runs a <<'PYEOF' python block"
    return textwrap.dedent(m.group(1))


def _run(monkeypatch, *, errors: int = 0, error_details=None,
         apply_raises: bool = False, step_name: str = A_TO_B):
    """Run one direction against a stub host; return (stdout, exit_code)."""
    calls: list[str] = []

    def fake_urlopen(req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else req
        path = urllib.parse.urlparse(url).path.rsplit("/", 1)[-1]
        calls.append(path)
        if path == "db_sync_export.php":
            body = {
                "entries": ENTRIES,
                "row_counts": {},
                "total_unsynced": len(ENTRIES),
                "truncated": False,
            }
            return _Resp(json.dumps(body).encode())
        if path == "db_sync_apply.php":
            if apply_raises:
                raise urllib.error.HTTPError(url, 500, "Internal Server Error", {}, None)
            body = {
                "status": "ok" if errors == 0 else "partial",
                "stats": {
                    "applied": len(ENTRIES) - errors,
                    "skipped": 0,
                    "conflicts": 0,
                    "errors": errors,
                },
                "applied_ids": [e["id"] for e in ENTRIES[: len(ENTRIES) - errors]],
                "error_details": error_details or [],
            }
            return _Resp(json.dumps(body).encode())
        if path == "db_sync_mark.php":
            return _Resp(json.dumps({"marked": len(ENTRIES)}).encode())
        raise AssertionError(f"unexpected call to {path}")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr("time.sleep", lambda _s: None)
    monkeypatch.setenv("DB_SCRIPT_TOKEN", "fake-token")
    monkeypatch.delenv("DRY_RUN", raising=False)

    out = io.StringIO()
    exit_code = 0
    import contextlib

    try:
        with contextlib.redirect_stdout(out):
            exec(compile(_step_code(step_name), step_name, "exec"), {"__name__": "__main__"})
    except SystemExit as exc:
        # `raise SystemExit("msg")` makes the interpreter print msg to stderr and
        # exit 1, so the message is part of what the run shows.
        exit_code = 1 if exc.code not in (0, None) else 0
        if isinstance(exc.code, str):
            out.write(exc.code + "\n")
    _run.calls = calls  # type: ignore[attr-defined]
    return out.getvalue(), exit_code


@pytest.mark.parametrize("step_name", [A_TO_B, B_TO_A])
def test_a_non_zero_errors_response_fails_the_job(monkeypatch, step_name):
    text, exit_code = _run(
        monkeypatch, errors=2,
        error_details=["creators/id=1: error: UPDATE failed: boom",
                       "creators/id=2: error: UPDATE failed: boom"],
        step_name=step_name,
    )
    assert exit_code != 0, f"an errored apply still exited 0:\n{text}"
    # The count and the errored rows are both named on the run. The stub answers
    # both databases the same way, so the direction totals 4 (2 per database).
    assert "::error title=db-sync apply errors::2 entries" in text, text
    assert "creators/id=1: error: UPDATE failed: boom" in text, text
    assert "4 errored entr(ies)" in text, text


@pytest.mark.parametrize("step_name", [A_TO_B, B_TO_A])
def test_a_zero_errors_response_does_not_fail_the_job(monkeypatch, step_name):
    text, exit_code = _run(monkeypatch, errors=0, step_name=step_name)
    assert exit_code == 0, f"a clean apply failed the job:\n{text}"
    assert "::error" not in text, text
    assert "sync complete" in text, text


@pytest.mark.parametrize("step_name", [A_TO_B, B_TO_A])
def test_a_chunk_that_never_answers_fails_the_job(monkeypatch, step_name):
    """A 500 from apply that never clears must fail the direction, not look clean.

    This used to look exactly like a clean chunk from the outside. It now waits
    out the outage budget first (sleeps are stubbed here, so the attempt cap is
    what ends it) and then raises with the host named.
    """
    text, exit_code = _run(monkeypatch, apply_raises=True, step_name=step_name)
    assert exit_code != 0, f"an unanswered apply still exited 0:\n{text}"
    assert "Apply chunk 1/1" in text, text
    assert "refusing to report it as nothing to sync" in text, text
