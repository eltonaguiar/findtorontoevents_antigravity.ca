"""Pytest suite for tools/verify_audit_deploy_freshness.py.

Runs in CI via .github/workflows/ci-tests.yml, which collects tools/tests/.

What it pins (kanban t_bfd108f9): the deploy check must PASS silently on a
fresh payload and FAIL on a stale one, and it must read the payload's own
`generated_at` rather than a phrase in rendered HTML — the previous version
grepped for "Static data updated <date>", a string that occurs 0 times on the
live page, so it warned "FTP deploy likely partial" on every green run forever.
"""
import datetime as dt
import json
import subprocess
import sys
import threading
import http.server
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tools" / "verify_audit_deploy_freshness.py"
sys.path.insert(0, str(ROOT))

from tools.verify_audit_deploy_freshness import (  # noqa: E402
    compare_payload_stamps,
    evaluate,
    extract_generated_at,
    parse_iso,
    read_head,
    read_head_with_stamp,
)

NOW = parse_iso("2026-12-08T12:00:00Z")
LIVE_HEAD = (
    '{"generated_at": "2026-12-08T04:03:32.068345+00:00", "metadata": '
    '{"generated_at": "2026-12-08T04:03:32.068345+00:00", "repo_sha": "x"'
)


# ── timestamp parsing ────────────────────────────────────────────────────
@pytest.mark.parametrize("raw,expected", [
    ("2026-12-08T04:03:32.068345+00:00", NOW.replace(hour=4, minute=3, second=32, microsecond=68345)),
    ("2026-12-08T04:03:32Z", NOW.replace(hour=4, minute=3, second=32, microsecond=0)),
    ("2026-12-08 04:03:32", NOW.replace(hour=4, minute=3, second=32, microsecond=0)),      # naive -> UTC
    ("2026-12-07T23:03:32-05:00", NOW.replace(hour=4, minute=3, second=32, microsecond=0)),  # offset normalised
])
def test_parse_iso(raw, expected):
    assert parse_iso(raw) == expected


@pytest.mark.parametrize("raw", ["", "yesterday", "12/08/2026 04:03"])
def test_parse_iso_rejects_garbage(raw):
    with pytest.raises(ValueError):
        parse_iso(raw)


# ── marker extraction: the payload's own key, not rendered prose ─────────
def test_extract_takes_the_document_head_value():
    assert extract_generated_at(LIVE_HEAD) == "2026-12-08T04:03:32.068345+00:00"


@pytest.mark.parametrize("text", ["", '{"metadata": {}}', '{"generated_at": 17}', "<html>404</html>"])
def test_extract_returns_none_when_absent(text):
    assert extract_generated_at(text) is None


# ── verdicts: fresh passes silently, stale fails ─────────────────────────
def test_fresh_payload_is_fresh():
    result = evaluate("2026-12-08T11:20:00Z", NOW, 3.0)
    assert result["status"] == "fresh"
    assert result["age_hours"] == pytest.approx(0.6667, abs=0.01)


def test_exactly_at_threshold_is_still_fresh():
    assert evaluate("2026-12-08T09:00:00Z", NOW, 3.0)["status"] == "fresh"


def test_one_second_past_threshold_is_stale():
    result = evaluate("2026-12-08T08:59:59Z", NOW, 3.0)
    assert result["status"] == "stale"
    assert "threshold" in result["detail"]


@pytest.mark.parametrize("stamp,max_age,status", [
    ("2026-12-08T07:00:00Z", 3.0, "stale"),      # 5h old
    ("2026-12-08T07:00:00Z", 6.0, "fresh"),      # threshold is honoured
    ("2026-12-08T12:05:00Z", 3.0, "fresh"),      # 5 min future -> clock jitter
    ("2026-12-08T18:00:00Z", 3.0, "unknown"),    # 6h future -> clock skew
    ("not-a-date", 3.0, "unknown"),
    ("", 3.0, "unknown"),
])
def test_verdicts(stamp, max_age, status):
    assert evaluate(stamp, NOW, max_age)["status"] == status


def test_clock_skew_is_not_reported_as_healthy():
    result = evaluate("2026-12-08T18:00:00Z", NOW, 3.0)
    assert "clock skew" in result["detail"]


# ── deploy identity: this run's payload must actually be the live one ────
@pytest.mark.parametrize("live,local,ok", [
    ("2026-12-08T11:20:00Z", "2026-12-08T11:20:00Z", True),
    ("2026-12-08T11:25:00Z", "2026-12-08T11:20:00Z", True),   # live newer
    ("2026-12-08T11:18:00Z", "2026-12-08T11:20:00Z", True),   # 2 min skew
    ("2026-12-08T11:14:00Z", "2026-12-08T11:20:00Z", False),  # 6 min behind
    ("2026-12-08T04:03:32Z", "2026-12-08T06:55:00Z", False),  # previous run's payload
])
def test_compare_payload_stamps(live, local, ok):
    assert compare_payload_stamps(live, local)["ok"] is ok


def test_compare_blames_the_deploy():
    detail = compare_payload_stamps("2026-12-08T04:03:32Z", "2026-12-08T06:55:00Z")["detail"]
    assert "FTP deploy did not publish" in detail


def test_compare_cannot_judge_unparseable():
    assert compare_payload_stamps("garbage", "2026-12-08T11:20:00Z")["ok"] is True


# ── transport: ranged read, 200 fallback, 404, local file ────────────────
def test_read_head_local_file(tmp_path):
    fixture = tmp_path / "payload.json"
    fixture.write_text(json.dumps({"generated_at": "2026-12-08T11:20:00Z", "pad": "x" * 500}))
    text, error = read_head(str(fixture))
    assert error is None and "generated_at" in text


def test_read_head_honours_head_bytes(tmp_path):
    fixture = tmp_path / "payload.json"
    fixture.write_text("x" * 1000)
    text, error = read_head(str(fixture), head_bytes=10)
    assert error is None and len(text) == 10


def test_read_head_missing_file(tmp_path):
    text, error = read_head(str(tmp_path / "nope.json"))
    assert text is None and "cannot read" in error


class _Handler(http.server.BaseHTTPRequestHandler):
    body = b'{"generated_at": "2026-12-08T11:20:00Z"}'
    flaky_calls = 0

    def log_message(self, *args):  # keep pytest output clean
        pass

    def do_GET(self):
        if self.path == "/missing":
            self.send_error(404)
            return
        if self.path == "/no-stamp":
            body = b'{"metadata": {"repo_sha": "x"}}'
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == "/flaky":
            # First request: 200 with a truncated body (a proxy cut the stream,
            # so the stamp is absent). Later requests: the real head.
            type(self).flaky_calls += 1
            if type(self).flaky_calls == 1:
                short = self.body[:10]
                self.send_response(200)
                self.send_header("Content-Length", str(len(short)))
                self.end_headers()
                self.wfile.write(short)
                return
        rng = self.headers.get("Range")
        if rng and self.path == "/ranged":
            start, end = rng.split("=")[1].split("-")
            chunk = self.body[int(start):int(end) + 1]
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{len(self.body)}")
            self.send_header("Content-Length", str(len(chunk)))
            self.end_headers()
            self.wfile.write(chunk)
            return
        self.send_response(200)  # Range ignored on purpose
        self.send_header("Content-Length", str(len(self.body)))
        self.end_headers()
        self.wfile.write(self.body)


@pytest.fixture()
def http_base():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()


def test_read_head_http_206(http_base):
    text, error = read_head(http_base + "/ranged", attempts=1)
    assert error is None and "2026-12-08T11:20:00Z" in text


def test_read_head_http_200_fallback(http_base):
    text, error = read_head(http_base + "/plain", attempts=1)
    assert error is None and "generated_at" in text


def test_read_head_http_404(http_base):
    text, error = read_head(http_base + "/missing", attempts=1)
    assert text is None and "HTTP 404" in error


def test_read_head_with_stamp_retries_a_short_head(http_base):
    # Run 52334835515: a 200 whose body was cut short carried no generated_at.
    _Handler.flaky_calls = 0
    text, error, attempts = read_head_with_stamp(http_base + "/flaky", attempts=3,
                                                sleeps=(0,))
    assert error is None and attempts == 2
    assert "2026-12-08T11:20:00Z" in text


def test_read_head_with_stamp_gives_up_after_attempts(http_base):
    text, error, attempts = read_head_with_stamp(http_base + "/no-stamp", attempts=2,
                                                sleeps=(0,))
    assert error is None and attempts == 2  # last head returned; caller reports the missing stamp
    assert extract_generated_at(text) is None


def test_read_head_with_stamp_does_not_retry_a_404(http_base):
    text, error, attempts = read_head_with_stamp(http_base + "/missing", attempts=3,
                                                sleeps=(0,))
    assert text is None and "HTTP 404" in error and attempts == 1


# ── CLI exit codes: the acceptance, end to end ───────────────────────────
def run_tool(args, extra_env=None):
    env = {k: v for k, v in __import__("os").environ.items() if k != "GITHUB_ACTIONS"}
    env.update(extra_env or {})
    proc = subprocess.run([sys.executable, str(TOOL)] + args,
                          capture_output=True, text=True, env=env)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


@pytest.fixture()
def payloads(tmp_path):
    paths = {}
    for name, stamp in [("fresh", "2026-12-08T11:20:00Z"),
                        ("stale", "2026-12-08T02:00:00Z"),
                        ("local", "2026-12-08T11:59:00Z")]:
        path = tmp_path / f"{name}.json"
        path.write_text(json.dumps({"generated_at": stamp}))
        paths[name] = str(path)
    broken = tmp_path / "broken.json"
    broken.write_text("<html>404 not found</html>")
    paths["broken"] = str(broken)
    paths["gone"] = str(tmp_path / "gone.json")
    return paths


def test_cli_fresh_passes_silently(payloads):
    code, out = run_tool(["--url", payloads["fresh"], "--now", "2026-12-08T12:00:00Z"])
    assert code == 0
    assert "::warning" not in out and "::error" not in out
    assert "PASS" in out


def test_cli_stale_fails(payloads):
    code, out = run_tool(["--url", payloads["stale"], "--now", "2026-12-08T12:00:00Z"])
    assert code == 1
    assert "audit-deploy-stale" in out
    assert "10.0h" in out


def test_cli_stale_warn_only(payloads):
    code, out = run_tool(["--url", payloads["stale"], "--now", "2026-12-08T12:00:00Z", "--warn-only"])
    assert code == 0 and "WARN" in out and "audit-deploy-stale" in out


def test_cli_threshold_override(payloads):
    code, _ = run_tool(["--url", payloads["stale"], "--now", "2026-12-08T12:00:00Z",
                        "--max-age-hours", "12"])
    assert code == 0


def test_cli_env_threshold(payloads):
    code, _ = run_tool(["--url", payloads["stale"], "--now", "2026-12-08T12:00:00Z"],
                       {"DEPLOY_FRESHNESS_MAX_AGE_HOURS": "24"})
    assert code == 0


def test_cli_payload_without_generated_at_is_unverifiable(payloads):
    code, out = run_tool(["--url", payloads["broken"], "--now", "2026-12-08T12:00:00Z"])
    assert code == 2 and "audit-deploy-unverifiable" in out


def test_cli_unverifiable_warn_only(payloads):
    code, _ = run_tool(["--url", payloads["broken"], "--now", "2026-12-08T12:00:00Z", "--warn-only"])
    assert code == 0


def test_cli_unreachable_payload_is_not_healthy(payloads):
    code, _ = run_tool(["--url", payloads["gone"]])
    assert code == 2


def test_cli_deploy_identity_failure(payloads):
    """The blind spot an age check alone has: live is inside the threshold but
    is the PREVIOUS run's payload."""
    code, out = run_tool(["--url", payloads["fresh"], "--now", "2026-12-08T12:00:00Z",
                          "--expect-newer-than", payloads["local"]])
    assert code == 1 and "did not publish" in out


def test_cli_deploy_identity_ok(payloads):
    code, _ = run_tool(["--url", payloads["fresh"], "--now", "2026-12-08T12:00:00Z",
                        "--expect-newer-than", payloads["fresh"]])
    assert code == 0


def test_cli_missing_local_build_is_a_notice(payloads):
    code, out = run_tool(["--url", payloads["fresh"], "--now", "2026-12-08T12:00:00Z",
                          "--expect-newer-than", payloads["gone"]])
    assert code == 0 and "notice" in out


def test_cli_actions_annotation_syntax(payloads):
    code, out = run_tool(["--url", payloads["stale"], "--now", "2026-12-08T12:00:00Z"],
                         {"GITHUB_ACTIONS": "true"})
    assert code == 1 and "::error title=audit-deploy-stale::" in out


# ── multi-surface: every published host must be checked ──────────────────
# The card: only findtorontoevents.ca was checked, so torontoevent.net and
# GitHub Pages returned 200 from a stale payload and passed.
def test_cli_checks_every_url_given(payloads, tmp_path):
    twin = tmp_path / "twin.json"
    twin.write_text(json.dumps({"generated_at": "2026-12-08T11:20:00Z"}))
    code, out = run_tool(["--url", payloads["fresh"], "--url", str(twin),
                          "--now", "2026-12-08T12:00:00Z"])
    assert code == 0, out
    assert out.count("PASS") == 2, out
    assert payloads["fresh"] in out and str(twin) in out


def test_cli_flags_one_stale_surface_even_when_another_is_fresh(payloads):
    code, out = run_tool(["--url", payloads["fresh"], "--url", payloads["stale"],
                          "--now", "2026-12-08T12:00:00Z"])
    assert code == 1, out
    assert "audit-deploy-stale" in out
    assert payloads["stale"] in out
    assert out.count("PASS") == 1, out


def test_cli_flags_surfaces_serving_different_documents(payloads):
    # Both inside the age threshold, but different stamps -> split brain.
    code, out = run_tool(["--url", payloads["fresh"], "--url", payloads["local"],
                          "--now", "2026-12-08T12:00:00Z", "--max-age-hours", "48"])
    assert code == 1, out
    assert "disagree on generated_at" in out
    assert "<cross-surface>" in out


def test_cli_tolerates_deploy_skew(payloads, tmp_path):
    # 5 minutes apart: a deploy in progress, not a split brain.
    near = tmp_path / "near.json"
    near.write_text(json.dumps({"generated_at": "2026-12-08T11:25:00Z"}))
    code, out = run_tool(["--url", payloads["fresh"], "--url", str(near),
                          "--now", "2026-12-08T12:00:00Z"])
    assert code == 0, out
    assert "within the 15 min deploy tolerance" in out
    assert "<cross-surface>" not in out


def test_default_urls_cover_the_two_published_surfaces():
    """GitHub Pages was listed as a third surface until 2026-12-09 and 404s on every path,
    which made the gate fail unconditionally (run 48220442829). It is not a published
    surface for /audit - if that changes, add it back with the deploy that creates it."""
    from tools.verify_audit_deploy_freshness import DEFAULT_URLS
    hosts = {u.split("/")[2] for u in DEFAULT_URLS}
    assert hosts == {"findtorontoevents.ca", "torontoevent.net"}
    assert all(u.endswith("/audit/data/dashboard_data.json") for u in DEFAULT_URLS)
