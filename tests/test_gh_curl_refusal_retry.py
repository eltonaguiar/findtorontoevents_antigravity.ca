"""Behavioural tests for tools/gh_curl_json.sh - the refusal-versus-answer split.

Why this file exists (2026-12-24): the shared host findtorontoevents.ca answers a burst
with `HTTP 412 denied by modsecurity` (21 bytes, ~0.05 s, path-independent) and, under
pool pressure, with Apache's own `Server error! ... mod_fcgid: error reading data from
FastCGI server` 500 page. Neither is the endpoint's verdict. `curl -s` exits 0 on both,
so three scheduled scanners went red on 2026-12-24 with no retry and, in one case, an
error message blaming the API key:

    Crypto Winner Scanner 51641645660  "Parse error: scan endpoint returned no/invalid JSON"
    Meme Coin Scanner v2  51641952975  "Parse error: Expecting value: line 1 column 1"
    Spike Scanner         51644030204  "server answered: <?xml ... <title>Server error!"

Measured recovery: after 12 concurrent GETs all returned 412, a probe 60 s later got
`200 {"ok":true,...}` in 0.09 s, then 20 sequential GETs at 1/s were all 200.

Each test drives the real script through bash with a fake `curl` on PATH, so nothing
here touches the network. The fake replays a scripted status/body sequence from files
and exits 56 for a `000|` line (a transport failure).
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "tools" / "gh_curl_json.sh"

FAKE_CURL = r"""#!/usr/bin/env bash
# Replays one scripted "status|body" line per invocation, in order.
out=""
while [ $# -gt 0 ]; do
  case "$1" in
    -o) out="$2"; shift 2 ;;
    -w|-A|--max-time) shift 2 ;;
    *) shift ;;
  esac
done
count=$(cat "$FAKE_STATE" 2>/dev/null || echo 0)
count=$((count + 1))
echo "$count" > "$FAKE_STATE"
line=$(sed -n "${count}p" "$FAKE_SEQ")
[ -z "$line" ] && line=$(tail -1 "$FAKE_SEQ")
status="${line%%|*}"
body="${line#*|}"
[ "$status" = "000" ] && { echo "fake curl: connection reset" >&2; exit 56; }
printf '%s' "$body" > "$out"
printf '%s' "$status"
exit 0
"""


def _run(tmp_path: Path, sequence: list[tuple[str, str]], attempts: int = 3):
    """Run the script against a scripted response sequence."""
    bindir = tmp_path / "bin"
    bindir.mkdir()
    fake = bindir / "curl"
    fake.write_text(FAKE_CURL)
    fake.chmod(0o755)

    seq = tmp_path / "seq.txt"
    seq.write_text("\n".join(f"{s}|{b}" for s, b in sequence) + "\n")
    state = tmp_path / "state.txt"

    env = dict(os.environ)
    env["PATH"] = f"{bindir}:{env['PATH']}"
    env["FAKE_SEQ"] = str(seq)
    env["FAKE_STATE"] = str(state)
    env["GH_CURL_BACKOFF"] = "0"  # no real sleeping in tests

    proc = subprocess.run(
        ["bash", str(SCRIPT), "https://example.test/api", str(attempts)],
        capture_output=True, text=True, env=env, timeout=120,
    )
    calls = int(state.read_text().strip()) if state.exists() else 0
    return proc, calls


def test_412_then_200_retries_and_returns_the_answer(tmp_path):
    proc, calls = _run(tmp_path, [
        ("412", "denied by modsecurity"),
        ("200", '{"ok":true,"winners_found":3}'),
    ])
    assert proc.returncode == 0
    assert calls == 2
    assert '"winners_found":3' in proc.stdout
    assert "412" in proc.stderr and "modsecurity" in proc.stderr


def test_500_crash_page_then_200_retries(tmp_path):
    proc, calls = _run(tmp_path, [
        ("500", "<html><title>Server error!</title>mod_fcgid: error reading data</html>"),
        ("200", '{"ok":true,"scanned":600}'),
    ])
    assert proc.returncode == 0
    assert calls == 2
    assert '{"ok":true,"scanned":600}' in proc.stdout


def test_an_ok_false_json_body_is_an_answer_not_a_refusal(tmp_path):
    # The endpoint did answer: the caller decides, and the key is NOT to be blamed.
    proc, calls = _run(tmp_path, [("200", '{"ok":false,"error":"Unauthorized"}')])
    assert proc.returncode == 0
    assert calls == 1
    assert "Unauthorized" in proc.stdout


def test_a_burst_of_412_until_the_last_attempt_gives_up_as_a_host_refusal(tmp_path):
    proc, calls = _run(tmp_path, [("412", "denied by modsecurity")])
    assert proc.returncode == 2, "exit 2 = the host refused; not a verdict on the key"
    assert calls == 3
    assert "gave up after 3 attempts" in proc.stderr
    assert "not a verdict on the API key" in proc.stderr


def test_403_is_the_endpoints_own_rejection_and_is_not_retried(tmp_path):
    # A 403 is "your request is wrong/unauthorised", which waiting cannot change.
    # It must not be reported as a host refusal (exit 2) - that is what sent people
    # to reconcile API keys that were fine.
    proc, calls = _run(tmp_path, [("403", '{"ok":false,"error":"forbidden"}')])
    assert proc.returncode == 4
    assert calls == 1
    assert "definitive rejection" in proc.stderr


def test_a_200_with_an_html_body_is_retried(tmp_path):
    # Apache can answer 200 with its holding page; a body that is not JSON is not data.
    proc, calls = _run(tmp_path, [
        ("200", "<html>Server error!</html>"),
        ("200", '{"ok":true}'),
    ])
    assert proc.returncode == 0
    assert calls == 2
    assert "non-JSON body" in proc.stderr


def test_a_transport_failure_then_200_retries(tmp_path):
    proc, calls = _run(tmp_path, [("000", ""), ("200", '{"ok":true}')])
    assert proc.returncode == 0
    assert calls == 2
    assert "transport failure" in proc.stderr


def test_usage_error_exits_3():
    proc = subprocess.run(["bash", str(SCRIPT)], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 3
    assert "usage" in proc.stderr
