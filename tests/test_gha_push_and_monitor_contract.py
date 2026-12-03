"""Regression tests for the two GHA fixes that shipped on 2026-12-02.

The push-race classifier must not read a hex SHA containing 403 as an auth
failure, but it must still catch the no-prompt auth failure. The signal-quality
monitor must keep the step id that its alert step references; without it the
alert step is silently skipped.
"""
from __future__ import annotations

import re
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / ".github/scripts/safe_commit_push.sh"
WORKFLOW = REPO / ".github/workflows/signal-quality-monitor.yml"


def _auth_pattern() -> str:
    text = SCRIPT.read_text(encoding="utf-8")
    line = next(ln for ln in text.splitlines() if "(401|403)" in ln)
    match = re.search(r'grep -qiE "([^"]+)"', line)
    assert match, f"cannot find auth grep in: {line}"
    return match.group(1)


def _py(ere: str) -> str:
    """Translate the two POSIX classes the script uses into Python classes."""
    return (ere.replace("[[:space:](]", r"[\s(]")
               .replace("[[:space:])]", r"[\s)]"))


def _is_auth(text: str) -> bool:
    return re.search(_py(_auth_pattern()), text, re.I) is not None


def test_hex_403_in_a_ref_lock_is_not_auth() -> None:
    assert not _is_auth(
        "error: cannot lock ref 'refs/heads/main': is at ba7ce4039192 "
        "but expected 36be1684d1c4")


def test_fetch_first_rejection_is_not_auth() -> None:
    assert not _is_auth(
        "To https://github.com/x/y.git\n"
        " ! [rejected] main -> main (fetch first)\n"
        "error: failed to push some refs")


def test_commit_url_with_403_is_not_auth() -> None:
    assert not _is_auth("https://github.com/x/y/commit/ba7ce4039192")


def test_no_prompt_and_permission_failures_are_auth() -> None:
    assert _is_auth("fatal: could not read Username for 'https://github.com': "
                    "terminal prompts disabled")
    assert _is_auth("remote: Permission to x/y.git denied to user")
    assert _is_auth("remote: Permission denied (publickey).")
    assert _is_auth("fatal: Authentication failed for "
                    "'https://github.com/x/y.git/'")


def test_push_script_keeps_bounded_network_timeouts() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    assert "GIT_PULL_TIMEOUT=${GIT_PULL_TIMEOUT:-75}" in text
    assert "MAX_TOTAL_SECONDS=${MAX_TOTAL_SECONDS:-300}" in text
    assert "GIT_TERMINAL_PROMPT=0" in text


def test_monitor_step_id_still_matches_the_alert_reference() -> None:
    doc = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    steps = doc["jobs"]["monitor-quality"]["steps"]
    step = next(s for s in steps if s.get("name") == "Analyze signal quality trends")
    assert step.get("id") == "monitor-quality"
    idx = steps.index(step)
    later = steps[idx + 1:]
    assert any("steps.monitor-quality.outputs" in str(s.get("if", ""))
               for s in later)
