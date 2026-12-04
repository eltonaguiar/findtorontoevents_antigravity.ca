"""Behavioural tests for the curl retry helper inside index-creator-content.yml.

The helper is a heredoc written at runtime, so it is extracted from the workflow
YAML itself (never copied here) and driven with a stub `curl` plus a no-op `sleep`
on PATH. That keeps the tests honest: if someone edits the YAML, these tests run
the edited text.

Pinned here (issue #1389, after #1401):
1. HTTP 200 with a 0-byte body must FAIL — it used to print ✓ and exit 0.
2. A non-200 answer must exit non-zero — it used to run `exit "${RC:-1}"`, and
   curl's rc is 0 for a reachable 500, so the step passed while printing ::error.
3. A transient 500 followed by 200 must still succeed on attempt 2.
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[1]
WORKFLOW = REPO / ".github" / "workflows" / "index-creator-content.yml"

STUB_CURL = r"""#!/usr/bin/env bash
out=""; prev=""
for a in "$@"; do
  if [ "$prev" = "-o" ]; then out="$a"; fi
  prev="$a"
done
IFS=, read -ra CODES <<< "${STUB_CODES:?}"
n=$(cat "${STUB_COUNTER:?}" 2>/dev/null || echo 0)
n=$((n + 1)); echo "$n" > "$STUB_COUNTER"
i=$(( n > ${#CODES[@]} ? ${#CODES[@]} - 1 : n - 1 ))
code="${CODES[$i]}"
if [ "$code" = "200e" ]; then
  code="200"            # 200 with an EMPTY body: the silent case
  : > "$out"
else
  body="${STUB_BODY-}"
  [ -z "$body" ] && body='{"ok":true}'
  printf '%s' "$body" > "$out"
fi
if [ -n "${STUB_STDERR:-}" ]; then printf '%s' "$STUB_STDERR" >&2; fi
printf '%s' "$code"
exit "${STUB_RC:-0}"
"""


def _helper_source() -> str:
    text = WORKFLOW.read_text()
    m = re.search(r"cat > /tmp/curl_index_batch\.sh << 'EOF'\n(.*?)\n[ ]*EOF\n", text, re.S)
    assert m, "the curl helper heredoc is gone from the workflow — did someone inline it again?"
    lines = m.group(1).splitlines()
    indent = min(len(ln) - len(ln.lstrip()) for ln in lines if ln.strip())
    return "\n".join(ln[indent:] for ln in lines) + "\n"


@pytest.fixture()
def helper(tmp_path):
    script = tmp_path / "curl_index_batch.sh"
    script.write_text(_helper_source())

    bindir = tmp_path / "bin"
    bindir.mkdir()
    (bindir / "curl").write_text(STUB_CURL)
    (bindir / "curl").chmod(0o755)
    (bindir / "sleep").write_text("#!/usr/bin/env bash\nexit 0\n")  # keep retries instant
    (bindir / "sleep").chmod(0o755)
    counter = tmp_path / "counter"
    counter.write_text("0")
    outfile = tmp_path / "result.json"

    def _run(codes: str, body: str = '{"ok":true}', rc: int = 0, stderr: str = ""):
        env = {
            **os.environ,
            "PATH": f"{bindir}:{os.environ['PATH']}",
            "STUB_CODES": codes,
            "STUB_COUNTER": str(counter),
            "STUB_BODY": body,
            "STUB_RC": str(rc),
            "STUB_STDERR": stderr,
        }
        counter.write_text("0")
        return subprocess.run(
            ["bash", str(script), "45", "15", str(outfile), "batch4"],
            capture_output=True, text=True, env=env,
        ), outfile

    return _run


def test_helper_extracted_from_yaml_is_valid_bash(helper):
    script = _helper_source()
    proc = subprocess.run(["bash", "-n"], input=script, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr


def test_workflow_yaml_parses():
    assert yaml.safe_load(WORKFLOW.read_text())["name"] == "Index All Creator Content"


def test_http_200_with_body_succeeds_and_reports_size(helper):
    proc, outfile = helper("200")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "HTTP 200 on attempt 1" in proc.stdout
    assert "bytes" in proc.stdout, "the success line must show the body size"
    assert outfile.read_text() == '{"ok":true}'


def test_http_200_with_empty_body_is_a_failure(helper):
    """The silent case: curl is happy, the endpoint returns nothing."""
    proc, _ = helper("200e")
    assert proc.returncode == 1, "a 0-byte 200 must not be green"
    assert "HTTP 200 with a 0-byte body" in proc.stdout
    assert "::error title=Empty response body::" in proc.stdout


def test_http_500_exits_non_zero_not_zero(helper):
    """#1401 ended with `exit \"${RC:-1}\"`, and curl rc is 0 for a reachable 500."""
    proc, _ = helper("500")
    assert proc.returncode != 0
    assert "::error title=Index creator content curl failed::" in proc.stdout
    assert "last_http=500" in proc.stdout
    assert proc.stdout.count("attempt") >= 3, "all three attempts must be tried"


def test_transient_500_then_200_recovers_on_attempt_2(helper):
    proc, outfile = helper("500,200")
    assert proc.returncode == 0, proc.stdout
    assert "HTTP 200 on attempt 2" in proc.stdout
    assert outfile.read_text() == '{"ok":true}'


def test_empty_body_is_retried_before_failing(helper):
    proc, _ = helper("200e,200")
    assert proc.returncode == 0, proc.stdout
    assert "0-byte body" in proc.stdout
    assert "HTTP 200 on attempt 2" in proc.stdout
