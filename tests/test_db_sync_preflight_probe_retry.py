"""Regression guard for the db-sync preflight probe retry in ``db-sync-to-mirror.yml``.

Why this exists
-----------------
Run 51773891102 (2026-12-25 10:56:01Z, main ``fa10c9a0``) failed 2 seconds into
the "Preflight import permissions on torontoevent.net" step:

    attempt 1: HTTP 403, 107 bytes
    ##[error]Probe returned no per-database results. Is the import runner deployed?

The preflight loop was written to retry a non-JSON / anti-bot answer up to 4
times, but it accepted *any* body that parsed as JSON, even on an HTTP 4xx.
An HTTP 403 whose 107-byte body is JSON (a host/firewall refusal, not the
runner: a nonce mismatch answers HTTP 404 with an empty body) therefore broke
out on attempt 1 with ``data`` without a ``probe`` key and exited immediately,
spending none of the 3 remaining retries. The very next run (51774908476,
11:04:21Z) got HTTP 200 on attempt 1 and succeeded, so the refusal was
transient.

The tests below execute the step's ``python3 - <<'PYEOF'`` heredoc with a fake
``urllib.request.build_opener`` and pin:

* an HTTP 403 JSON refusal on attempt 1 followed by a valid probe on attempt 2
  is retried and succeeds;
* an HTTP 403 JSON refusal on all 4 attempts tries all 4 and fails naming the
  HTTP status and firewall/blocking cause;
* a non-JSON "One moment, please..." challenge is still retried and reported as
  the anti-bot interstitial;
* a valid probe on attempt 1 succeeds on the first call (no behaviour change).

Invocation: ``python -m pytest tests/test_db_sync_preflight_probe_retry.py -v``
"""
from __future__ import annotations

import json
import textwrap
from pathlib import Path
from typing import Any

import pytest
import yaml

WORKFLOW = (
    Path(__file__).resolve().parent.parent
    / ".github"
    / "workflows"
    / "db-sync-to-mirror.yml"
)

PREFLIGHT_STEP = "Preflight import permissions on torontoevent.net"

REQUIRED = [
    "ejaguiar1_deals",
    "ejaguiar1_events",
    "ejaguiar1_favcreators",
    "ejaguiar1_memecoin",
    "ejaguiar1_news",
    "ejaguiar1_sportsbet",
    "ejaguiar1_stocks",
    "ejaguiar1_tvmoviestrailers",
]
OPTIONAL = ["ejaguiar1_backtests", "ejaguiar1_backups"]

# Synthetic JSON refusal body of the same length as the response recorded in run
# 51773891102 ("attempt 1: HTTP 403, 107 bytes"). The log only printed the status
# and length, never the body text, so the wording here is illustrative; what
# matters is that it is a JSON object with no `probe` key on an HTTP 403.
WAF_403_BODY = json.dumps(
    {"error": "Forbidden", "message": "Request blocked by the web application firewall security policy. Wait."}
).encode()
assert len(WAF_403_BODY) == 107

VALID_PROBE_BODY = json.dumps(
    {
        "status": "ok",
        "diag": True,
        "probe": [{"db": db, "writable": True, "error": None} for db in REQUIRED + OPTIONAL],
    }
).encode()

CHALLENGE_BODY = (
    b"<!DOCTYPE html><html><head><title>One moment, please...</title></head>"
    b"<body>Please wait while we verify your browser.</body></html>"
)


class FakeResponse:
    def __init__(self, status: int, body: bytes) -> None:
        self.status = status
        self._body = body

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *exc: object) -> None:
        return None


class FakeOpener:
    """Answers a scripted sequence of (status, body) responses."""

    def __init__(self, script: list[tuple[int, bytes]]) -> None:
        self.script = list(script)
        self.calls = 0

    def __call__(self, request: Any, timeout: float | None = None) -> FakeResponse:
        self.calls += 1
        status, body = self.script.pop(0) if self.script else self.script[-1]
        if status >= 400:
            import io
            import urllib.error

            raise urllib.error.HTTPError(request.full_url, status, "err", {}, io.BytesIO(body))
        return FakeResponse(status, body)

    def open(self, request: Any, timeout: float | None = None) -> FakeResponse:
        return self(request, timeout=timeout)


def _heredoc() -> str:
    doc = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    for job in doc["jobs"].values():
        for step in job.get("steps", []):
            if step.get("name") == PREFLIGHT_STEP:
                run = step["run"]
                marker = "python3 - <<'PYEOF'"
                start = run.index(marker) + len(marker)
                end = run.index("PYEOF", start)
                return textwrap.dedent(run[start:end].strip("\n"))
    raise AssertionError(f"step {PREFLIGHT_STEP!r} is missing from {WORKFLOW.name}")


def _run_preflight(monkeypatch: pytest.MonkeyPatch, script: list[tuple[int, bytes]]) -> tuple[int, str, int]:
    """Execute the preflight heredoc against a fake opener.

    Returns (exit code, captured stdout, number of HTTP calls made).
    """
    import urllib.request

    opener = FakeOpener(script)
    monkeypatch.setattr(urllib.request, "build_opener", lambda *a, **k: opener)
    monkeypatch.setenv("URL", "https://torontoevent.net/_db_import_tmp.php")
    monkeypatch.setenv("DBS", ",".join(REQUIRED + OPTIONAL))
    monkeypatch.setenv("REQUIRED_DBS", ",".join(REQUIRED))
    monkeypatch.setenv("DST_DB_USER", "u")
    monkeypatch.setenv("DST_DB_PASS", "p")
    monkeypatch.setenv("DB_SCRIPT_TOKEN", "t")
    monkeypatch.setenv("PROBE_RETRY_DELAY", "0")

    import io
    from contextlib import redirect_stdout

    buf = io.StringIO()
    code = 0
    with redirect_stdout(buf):
        try:
            exec(compile(_heredoc(), "<db-sync-preflight>", "exec"), {"__name__": "__main__"})  # noqa: S102
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else 1
    return code, buf.getvalue(), opener.calls


def test_http_403_json_refusal_is_retried_and_then_succeeds(monkeypatch: pytest.MonkeyPatch) -> None:
    """Run 51773891102: a 403 JSON refusal must not end the preflight on attempt 1."""
    code, out, calls = _run_preflight(
        monkeypatch,
        [(403, WAF_403_BODY), (200, VALID_PROBE_BODY)],
    )
    assert code == 0, out
    assert calls == 2, f"expected a retry after the 403, made {calls} call(s):\n{out}"
    assert "All 8 exported databases writable by the import user." in out


def test_all_four_attempts_403_try_all_attempts_and_name_the_cause(monkeypatch: pytest.MonkeyPatch) -> None:
    code, out, calls = _run_preflight(
        monkeypatch,
        [(403, WAF_403_BODY)] * 4,
    )
    assert code == 1
    assert calls == 4, f"expected all 4 attempts to be used, made {calls}:\n{out}"
    assert "attempt 4: HTTP 403, 107 bytes" in out
    assert "no per-database results after 4 attempts (last HTTP 403)" in out
    assert "firewall" in out.lower()


def test_anti_bot_challenge_is_still_detected_and_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    code, out, calls = _run_preflight(
        monkeypatch,
        [(200, CHALLENGE_BODY)] * 4,
    )
    assert code == 1
    assert calls == 4
    assert "anti-bot challenge page" in out


def test_valid_probe_on_attempt_one_succeeds_once(monkeypatch: pytest.MonkeyPatch) -> None:
    code, out, calls = _run_preflight(
        monkeypatch,
        [(200, VALID_PROBE_BODY)],
    )
    assert code == 0, out
    assert calls == 1
    assert "All 8 exported databases writable by the import user." in out
