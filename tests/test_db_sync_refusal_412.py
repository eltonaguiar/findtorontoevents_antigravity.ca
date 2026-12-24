"""The export ladder must read a modsecurity 412 as the host refusing.

Why this exists
---------------
Run 51657091584 (2026-12-24 19:59Z) exported six databases in 20 s - about 177
table requests - and then the 50webs WAF started answering ``412 Precondition
Failed <- denied by modsecurity`` to ``db_export_tmp.php``. stocks' *first* table
request 412'd, so no table was at fault: the host had begun refusing our request
rate. ``_server_code`` recognised only 5xx and returned 0, which the callers read
as "not the host refusing", so the refusal ladder waited zero seconds. 442
requests 412'd, stocks ended 40 tables of 477, tvmoviestrailers never got its
table list, and the run finished with the mirror synced from an incomplete
export.

Both halves of that rule are pinned here, by driving the real heredoc from the
workflow against a local server:

* a 412 must reach the ladder (the log says the request was refused and names
  the wait it would have spent);
* a 403 must NOT - the runner answers a bad token with its own 403 JSON, and
  waiting out a wrong token would burn the ladder on every database instead of
  failing on the one misconfiguration.

Invocation: ``python -m pytest tests/test_db_sync_refusal_412.py -v``
"""

from __future__ import annotations

import http.server
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import threading
from pathlib import Path
from typing import Any

import pytest
import yaml

WORKFLOW = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "db-sync-to-mirror.yml"

EXPORT_STEP = "Export databases from findtorontoevents.ca"
#: Only ever a made-up value: the heredoc scrubs the real token's shape from
#: error text, and nothing here talks to the live host.
FAKE_TOKEN = "test-token-not-real"


@pytest.fixture(scope="module")
def workflow() -> dict[str, Any]:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def _step(workflow: dict[str, Any], name: str) -> dict[str, Any]:
    for job in workflow["jobs"].values():
        for step in job.get("steps", []):
            if step.get("name") == name:
                return step
    raise AssertionError(f"step {name!r} is missing from {WORKFLOW.name}")


def _python_heredoc(run: str) -> str:
    """Return the dedented body of the step's first ``python3 - <<'PYEOF'`` heredoc."""
    marker = "python3 - <<'PYEOF'"
    start = run.index(marker) + len(marker)
    end = run.index("PYEOF", start)
    return textwrap.dedent(run[start:end].strip("\n"))


class _Refusing(http.server.BaseHTTPRequestHandler):
    """Answer every request with one configured status, like the host's WAF."""

    status = 412
    body = b"<!DOCTYPE html><p>denied by modsecurity"

    def do_GET(self) -> None:  # noqa: N802 - http.server's own spelling
        self.send_response(self.status)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(self.body)))
        self.end_headers()
        self.wfile.write(self.body)

    def log_message(self, *args: Any) -> None:
        """Silence the per-request stderr line; the test reads the exporter's log."""


def _serve(status: int) -> tuple[http.server.ThreadingHTTPServer, str]:
    handler = type("_H", (_Refusing,), {"status": status})
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}/db_export_tmp.php"


def _run_export(heredoc: str, url: str) -> subprocess.CompletedProcess[str]:
    """Run the export heredoc against ``url`` with a budget too small to wait out.

    The budget is what keeps this fast: at 20 s the ladder's first rung (30 s)
    does not fit, so it reports the wait it would have spent instead of sleeping
    it. With the pre-fix code that line never appears at all, because the ladder
    is not entered - which is the regression this pins.
    """
    script = re.sub(r'^.*?base_url = ".*?"$', f'base_url = "{url}"', heredoc, count=1, flags=re.MULTILINE)
    assert script != heredoc, "the export step no longer sets base_url as expected"
    script = re.sub(
        r"^\s*databases = \[.*?\]$", "databases = ['ejaguiar1_news']", script, count=1, flags=re.MULTILINE | re.DOTALL
    )
    assert "databases = ['ejaguiar1_news']" in script, "the export step no longer builds its database list as a literal"

    env = {k: v for k, v in os.environ.items() if not k.startswith("DB_")}
    env.update(
        DB_SCRIPT_TOKEN=FAKE_TOKEN,
        EXPORT_BUDGET_S="20",
        EXPORT_SITE_PROBE_URL="http://127.0.0.1:9/unreachable",
        # Probed once, and a probe that cannot answer is not "busy" - the export
        # must reach the ladder rather than idle in the site gate.
        EXPORT_SITE_PROBE_TTL_S="9999",
        EXPORT_TABLE_TIMEOUT_S="20",
    )
    with tempfile.TemporaryDirectory() as tmp:
        return subprocess.run(
            [sys.executable, "-c", script],
            cwd=tmp,
            env=env,
            capture_output=True,
            text=True,
            timeout=90,
        )


def test_412_enters_the_refusal_ladder(workflow: dict[str, Any]) -> None:
    """A modsecurity 412 is the host refusing, so it must be waited out."""
    heredoc = _python_heredoc(_step(workflow, EXPORT_STEP)["run"])
    server, url = _serve(412)
    try:
        result = _run_export(heredoc, url)
    finally:
        server.shutdown()
        server.server_close()

    log = result.stdout + result.stderr
    # The reason must still name what the host said, or a refusal reads as a
    # generic failure in the Summary.
    assert "denied by modsecurity" in log, log[-2000:]
    assert "table list refused" in log, (
        "a 412 did not reach the refusal ladder - _server_code is not treating "
        "412 as a host refusal again\n" + log[-3000:]
    )
    # It reaches the ladder AND knows how long it would wait; with a 20 s budget
    # the 30 s first rung does not fit, so it says so instead of sleeping.
    assert re.search(r"cannot cover another 30s wait", log), log[-3000:]


def test_403_is_not_waited_out(workflow: dict[str, Any]) -> None:
    """The runner refuses a bad token with its own 403; patience cannot fix that.

    Waiting on a 403 would spend the whole ladder on a misconfiguration that
    every database shares, so this one stays a hard failure.
    """
    heredoc = _python_heredoc(_step(workflow, EXPORT_STEP)["run"])
    server, url = _serve(403)
    try:
        result = _run_export(heredoc, url)
    finally:
        server.shutdown()
        server.server_close()

    log = result.stdout + result.stderr
    assert "table list refused" not in log, (
        "a 403 was treated as a refusal window, which burns the ladder on a wrong token\n" + log[-3000:]
    )
    assert "table list failed" in log, log[-3000:]
