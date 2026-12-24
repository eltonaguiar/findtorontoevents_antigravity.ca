"""Guard the outage patience in ``db-sync-bidirectional.yml``.

Why this exists
---------------
findtorontoevents.ca (.ca, 50webs) drops its FastCGI process pool for minutes at
a time: every php script answers 500 ``mod_fcgid: error reading data from
FastCGI server`` (or 503) while static files keep serving. Measured on
2026-12-24, five windows between 18:16 and 18:52 UTC, each self-clearing in
30-300 s with nobody intervening.

The workflow's retry was ``for attempt in range(3): ... time.sleep(10)``: 30 s
of patience against a 4-minute outage. Runs 51641805744 and 51642898411 died
inside those windows *after* the data had already landed in one direction,
because the follow-up mark/export call hit the same host.

The tests below pin the three decisions that make the step survive a window
without disguising a real fault:

* a 500 carrying Apache's ``mod_fcgid`` page, or a 503, *is* waited out;
* a 404 / 403 / token error is not (waiting cannot fix it);
* an empty or non-JSON body is not an outage at all -- php ran and died before
  printing (the 128 MB ``memory_limit`` mode), so it must fail in seconds
  rather than burn the outage budget.

Invocation: ``python -m pytest tests/test_db_sync_fastcgi_outage_wait.py -v``
"""

from __future__ import annotations

import io
import json
import textwrap
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import pytest
import yaml

WORKFLOW = (
    Path(__file__).resolve().parents[1]
    / ".github" / "workflows" / "db-sync-bidirectional.yml"
)

SYNC_STEPS = (
    "Sync findtorontoevents.ca  torontoevent.net",
    "Sync torontoevent.net  findtorontoevents.ca",
)

MOD_FCGID_500 = (
    b"<!DOCTYPE html>\n<html><head><title>Server error!</title></head>\n"
    b"<body><h1>Server error!</h1><p>Error message: "
    b"mod_fcgid: error reading data from FastCGI server\n</p></body></html>\n"
)


@pytest.fixture(scope="module")
def workflow() -> dict[str, Any]:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def _step(workflow: dict[str, Any], name: str) -> dict[str, Any]:
    for job in workflow["jobs"].values():
        for step in job.get("steps", []):
            if step.get("name") == name:
                return step
    raise AssertionError(f"step {name!r} is missing from {WORKFLOW.name}")


def _heredoc(run: str) -> str:
    """The step's ``python3 - <<'PYEOF'`` body, dedented to module indentation."""
    marker = "python3 - <<'PYEOF'"
    start = run.index(marker) + len(marker)
    end = run.index("PYEOF", start)
    return textwrap.dedent(run[start:end].strip("\n"))


def _helpers(heredoc: str) -> dict[str, Any]:
    """Execute only the helper section, stopping before the network loop runs."""
    cut = heredoc.index("\nsync_failures = []\n")
    namespace: dict[str, Any] = {"__name__": "db_sync_step"}
    exec(compile(heredoc[:cut], "<db-sync-step>", "exec"), namespace)  # noqa: S102
    return namespace


class FakeTime:
    """Records sleeps instead of performing them."""

    def __init__(self) -> None:
        self.slept: list[float] = []
        self.now = 1000.0

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds

    def time(self) -> float:
        return self.now


def _http_error(code: int, body: bytes) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(
        "https://findtorontoevents.ca/_sync_tmp/db_sync_export.php",
        code,
        "err",
        {},  # type: ignore[arg-type]
        io.BytesIO(body),
    )


class FakeResponse:
    def __init__(self, body: bytes) -> None:
        self._body = body

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *exc: object) -> None:
        return None


class FakeOpener:
    """Answers a scripted sequence of responses, one per call.

    An entry is either a body (``bytes``) or a zero-argument callable returning
    one -- use the callable form for exceptions, because an ``HTTPError`` wraps a
    one-shot stream and cannot be raised twice.
    """

    def __init__(self, script: list[Any], tail: Any = b"{}") -> None:
        self.script = list(script)
        self.tail = tail
        self.calls = 0

    def __call__(self, request: Any, timeout: float | None = None) -> FakeResponse:
        self.calls += 1
        item = self.script.pop(0) if self.script else self.tail
        if callable(item):
            item = item()
        if isinstance(item, BaseException):
            raise item
        return FakeResponse(item)


@pytest.fixture
def step(workflow: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> tuple[dict[str, Any], FakeTime]:
    """Helpers of the A->B step, with sleeps recorded and urlopen controllable."""
    namespace = _helpers(_heredoc(_step(workflow, SYNC_STEPS[0])["run"]))
    fake = FakeTime()
    namespace["time"] = fake
    return namespace, fake


def _opener(monkeypatch: pytest.MonkeyPatch, script: list[Any], tail: Any = b"{}") -> FakeOpener:
    opener = FakeOpener(script, tail=tail)
    monkeypatch.setattr(urllib.request, "urlopen", opener)
    return opener


def _outage() -> urllib.error.HTTPError:
    return _http_error(500, MOD_FCGID_500)


def test_a_socket_error_is_waited_out(step, monkeypatch) -> None:
    """A reset or a read timeout delivers nothing; that is the host, not the request."""
    namespace, fake = step
    _opener(monkeypatch, [lambda: urllib.error.URLError("Connection reset by peer"),
                          json.dumps({"ok": True}).encode()])

    assert namespace["call_json"]("https://example.test/x.php", "Ping") == {"ok": True}
    assert fake.slept == [10.0]


def test_a_fastcgi_window_is_waited_out_not_failed(step, monkeypatch) -> None:
    """Three 500s inside one window, then a good page: the page is returned."""
    namespace, fake = step
    opener = _opener(monkeypatch, [
        _http_error(500, MOD_FCGID_500),
        _http_error(500, MOD_FCGID_500),
        _http_error(500, MOD_FCGID_500),
        json.dumps({"entries": [], "total_unsynced": 0}).encode(),
    ])

    data = namespace["call_json"]("https://example.test/x.php", "Export page 1")

    assert data == {"entries": [], "total_unsynced": 0}
    assert opener.calls == 4
    assert fake.slept == [10.0, 20.0, 30.0]


def test_the_old_retry_budget_would_have_failed_this(step, monkeypatch) -> None:
    """A 300 s window must not exhaust the budget the way 10 s x 3 did."""
    namespace, fake = step
    _opener(monkeypatch, [_outage] * 5 + [json.dumps({"ok": True}).encode()])

    assert namespace["call_json"]("https://example.test/x.php", "Mark") == {"ok": True}
    assert fake.slept == [10.0, 20.0, 30.0, 60.0, 120.0]
    assert sum(fake.slept) > 30.0, "the old 3x10 s retry died at 30 s"


def test_503_is_the_same_outage(step, monkeypatch) -> None:
    """mod_fcgid answers 503 when it cannot spawn php at all."""
    namespace, fake = step
    _opener(monkeypatch, [_http_error(503, b"<h1>Service unavailable!</h1>"),
                          json.dumps({"ok": True}).encode()])

    assert namespace["call_json"]("https://example.test/x.php", "Ping") == {"ok": True}
    assert fake.slept == [10.0]


def test_a_bare_500_is_still_the_handler(step, monkeypatch) -> None:
    """A 500 whose body names neither mod_fcgid nor FastCGI is still the pool.

    Every sync script reports its own failure as HTTP 200 JSON, so a 5xx is the
    handler dying - possibly mid-request, with no Apache error page attached.
    """
    namespace, fake = step
    _opener(monkeypatch, [_http_error(500, b""), json.dumps({"ok": True}).encode()])

    assert namespace["call_json"]("https://example.test/x.php", "Ping") == {"ok": True}
    assert fake.slept == [10.0]


def test_a_404_fails_immediately(step, monkeypatch) -> None:
    """A missing/misdeployed script does not heal by waiting."""
    namespace, fake = step
    opener = _opener(monkeypatch, [_http_error(404, b"<h1>Not found</h1>")] * 3)

    with pytest.raises(SystemExit) as excinfo:
        namespace["call_json"]("https://example.test/missing.php", "Ensure tables")

    message = str(excinfo.value)
    assert "Ensure tables" in message and "404" in message
    assert opener.calls == 1, "a 404 must not be retried"
    assert fake.slept == []


def test_a_token_error_body_fails_immediately(step, monkeypatch) -> None:
    """The sync scripts answer 403 JSON for a bad token; that is not an outage."""
    namespace, fake = step
    _opener(monkeypatch, [_http_error(403, b'{"error":"Forbidden"}')])

    with pytest.raises(SystemExit):
        namespace["call_json"]("https://example.test/x.php", "Export page 1")
    assert fake.slept == []


def test_an_empty_body_is_not_an_outage(step, monkeypatch) -> None:
    """php dying before printing (memory_limit) must fail in seconds, not 15 min."""
    namespace, fake = step
    opener = _opener(monkeypatch, [b"", b"", b""])

    with pytest.raises(SystemExit) as excinfo:
        namespace["call_json"]("https://example.test/x.php", "Export page 1")

    message = str(excinfo.value)
    assert "memory_limit" in message, "the failure must name the likelier cause"
    assert opener.calls == 3, "two short retries, then report"
    assert fake.slept == [10.0, 10.0], "no outage-length sleeps at a size problem"


def test_half_a_json_body_is_retried_then_reported(step, monkeypatch) -> None:
    """A truncated body is a read problem: one retry, then the payload verdict."""
    namespace, fake = step
    _opener(monkeypatch, [b'{"entries": [', b'{"entries": [', b'{"entries": ['])

    with pytest.raises(SystemExit):
        namespace["call_json"]("https://example.test/x.php", "Export page 1")
    assert fake.slept == [10.0, 10.0]


def test_a_permanent_outage_gives_up_inside_the_budget(step, monkeypatch) -> None:
    """When the host never comes back the step fails with the wait it spent."""
    namespace, fake = step
    _opener(monkeypatch, [], tail=_outage)

    with pytest.raises(SystemExit) as excinfo:
        namespace["call_json"]("https://example.test/x.php", "Apply chunk 1/2")

    message = str(excinfo.value)
    assert "not serving" in message
    assert "refusing to report it as nothing to sync" in message
    budget = namespace["OUTAGE_BUDGET_SECONDS"]
    assert sum(fake.slept) <= budget, "the step must not outrun the job timeout"
    assert sum(fake.slept) >= budget * 0.5, "it must use the patience it was given"


def test_the_budget_is_shared_across_calls_in_a_step(step, monkeypatch) -> None:
    """A host-wide window must not be repaid per url (pages x 600 s > job timeout)."""
    namespace, fake = step
    outage = namespace["OutageWait"]()
    _opener(monkeypatch, [], tail=_outage)

    with pytest.raises(SystemExit):
        namespace["call_json"]("https://example.test/p1.php", "Export page 1", outage=outage)
    spent_first = sum(fake.slept)
    with pytest.raises(SystemExit):
        namespace["call_json"]("https://example.test/p2.php", "Export page 2", outage=outage)
    second_added = sum(fake.slept) - spent_first

    assert second_added < spent_first, (
        f"the second url waited {second_added:.0f}s; a per-url budget would repeat "
        f"the full {spent_first:.0f}s and blow the job timeout"
    )
    assert sum(fake.slept) <= namespace["OUTAGE_BUDGET_SECONDS"], (
        f"total wait {sum(fake.slept):.0f}s exceeds the {namespace['OUTAGE_BUDGET_SECONDS']}s budget"
    )


@pytest.mark.parametrize("direction", SYNC_STEPS)
def test_both_directions_share_one_retry_policy(workflow, direction: str) -> None:
    """Both legs talk to the same pair of hosts, so neither may keep the old 10 s x 3."""
    heredoc = _heredoc(_step(workflow, direction)["run"])
    assert "FASTCGI_RETRY_SLEEPS = (10, 20, 30, 60, 120, 180, 180)" in heredoc
    assert "OUTAGE_BUDGET_SECONDS = 900" in heredoc
    assert "def call_json(" in heredoc
    assert "range(3)" not in heredoc, (
        "no url in either direction may fall back to a 3-attempt, 30 s retry"
    )
