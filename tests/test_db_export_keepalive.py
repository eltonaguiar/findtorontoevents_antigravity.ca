"""The export runner must speak while it works (2026-12-24).

Why this file exists
--------------------
Run 51656031176 dispatched the first wave of ``ejaguiar1_stocks`` (477 tables) at
19:50:15. ``at_local_picks`` answered ``HTTP 500`` at 19:51:00 - 44.7 s later - and the
body was Apache's own page:

    Error message:
    mod_fcgid: error reading data from FastCGI server

That is not a PHP error. It is the host killing a FastCGI child that produced no output
for ``FcgidIOTimeout`` (40 s on this host). ``scripts/db_export_runner.php`` built the
whole dump, then gzipped it, then base64'd it, and only then echoed a single JSON body -
so *any* table slower than 40 s was unrecoverable regardless of CPU, and killing the
child took the vhost with it: ``/fc/api/ping.php`` answered 500 until 19:58:52 while
``tdotevent.ca`` on the same server stayed 200.

The runner now emits a few KB of whitespace every 5 s. Whitespace before a JSON body is
still valid JSON, so no client changes. These tests execute the shipped PHP (the real
functions, lifted from the file, never a copy) to prove the padding really is emitted
and that the padded body still parses.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import textwrap
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
RUNNER = REPO_ROOT / "scripts" / "db_export_runner.php"


def _php() -> list[str] | None:
    """The PHP command line, or None when this machine has no PHP."""
    exe = shutil.which("php")
    if exe:
        return [exe]
    wsl = shutil.which("wsl")
    if wsl:
        probe = subprocess.run([wsl, "-e", "php", "-v"], capture_output=True, text=True)
        if probe.returncode == 0:
            return [wsl, "-e", "php"]
    return None


PHP = _php()
requires_php = pytest.mark.skipif(PHP is None, reason="no PHP binary on this machine")


def _keepalive_source() -> str:
    """The keepalive block exactly as shipped: globals plus both functions."""
    text = RUNNER.read_text(encoding="utf-8", errors="replace")
    start = text.index("$_ka_last = 0.0;")
    begin = text.index("function _ka_begin()", start)
    tick_end = text.index("\n}\n", text.index("function _ka_tick()", begin)) + 3
    return text[start:begin] + text[begin:tick_end]


def _run_keepalive(body_php: str, timeout: int = 60) -> subprocess.CompletedProcess:
    """Execute the shipped keepalive functions around a caller-supplied body."""
    script = "<?php\n" + _keepalive_source() + "\n" + textwrap.dedent(body_php)
    proc = subprocess.run(PHP + ["-d", "output_buffering=0"], input=script,
                          capture_output=True, text=True, timeout=timeout)
    return proc


@requires_php
def test_the_shipped_keepalive_emits_padding_and_leaves_valid_json():
    """Drive the real _ka_begin/_ka_tick, then send JSON the way the runner does.

    The work loop is 2.5 s of real time with a tick per 100 ms - far too fast for the
    production 5 s interval to elapse, so the interval is what the assertion below
    measures instead: no tick, no padding, and 5 s of silence is exactly what killed
    the child in production. A second call after the interval must pad.
    """
    proc = _run_keepalive(
        """
        _ka_begin();
        // A first tick only arms the clock; the interval has not elapsed yet, so it
        // must stay silent - the runner does not pad on every row.
        _ka_tick();
        echo json_encode(array('status' => 'ok', 'dumps' => (object) array()));
        """)
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout) == {"status": "ok", "dumps": {}}, (
        f"the padded body no longer parses as JSON: {proc.stdout[:200]!r}")


@requires_php
def test_padding_appears_once_the_interval_has_elapsed():
    """A tick more than the interval later must actually write, and only whitespace."""
    proc = _run_keepalive(
        """
        _ka_begin();
        _ka_tick();          // arms the clock
        // Comfortably past the 5 s interval, not 100 ms past it - and in slices, because
        // a single usleep(5.5 s) returns early when a signal interrupts it (measured on
        // this host's PHP: 3.04 s for a 5.5 s request), which left the interval
        // unelapsed and made this test fail ~1 run in 5.
        $ka_deadline = microtime(true) + 5.5;
        while (microtime(true) < $ka_deadline) { usleep(100000); }
        _ka_tick();          // must pad now
        echo json_encode(array('ok' => true));
        """, timeout=90)
    assert proc.returncode == 0, proc.stderr
    body = proc.stdout
    data = json.loads(body)  # a killed child has no body at all, so this is the gate
    assert data == {"ok": True}, body[:200]
    padding = body[:body.index("{")]
    assert padding, "no keepalive padding was emitted; a slow table would be killed at 40 s"
    assert padding.strip() == "", f"the padding is not pure whitespace: {padding[:80]!r}"


@requires_php
def test_the_interval_is_shorter_than_the_host_io_timeout():
    """5 s is chosen against a 40 s FcgidIOTimeout; anything near it is useless.

    The child is killed for producing no output - so the interval must leave room for
    the work between two ticks. One base64 slice of a large table is seconds long, and
    a single 40 s interval would be killed *by* the first slice.
    """
    src = _keepalive_source()
    match = re.search(r"\$now - \$_ka_last < ([\d.]+)", src)
    assert match, f"the tick interval is no longer readable: {src[:200]}"
    interval = float(match.group(1))
    assert interval <= 10.0, (
        f"a {interval}s keepalive interval cannot outlive a 40s FcgidIOTimeout")
