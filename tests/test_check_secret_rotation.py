#!/usr/bin/env python3
"""Pins the GH_PAT expiry watch and the sender's paging step.

The registry fast path can die in two places and both used to be silent:

  * the credential expires or is revoked -> the dispatch stops arriving, the
    6-hourly net repairs the mirror, every gate stays green;
  * the sender run fails -> one red run in a 438-workflow repository, which is
    a log line, not a signal.

`tools/check_secret_rotation.py` turns the first into an exit code on a daily
clock (0 clear / 1 due or expired / 2 unreadable registry), and
`.github/workflows/dispatch-registry-changed.yml` turns the second into a
sticky `[fast-path]` issue. Both are pinned here.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOL = os.path.join(ROOT, "tools", "check_secret_rotation.py")
REGISTRY = os.path.join(ROOT, "docs", "secret_rotation_registry.json")
SENDER = os.path.join(ROOT, ".github", "workflows", "dispatch-registry-changed.yml")
CHECK_WORKFLOW = os.path.join(ROOT, ".github", "workflows", "secret-rotation-check.yml")


def _run(*extra):
    return subprocess.run([sys.executable, TOOL] + list(extra),
                          capture_output=True, text=True, cwd=ROOT)


def _registry():
    with open(REGISTRY, encoding="utf-8") as handle:
        return json.load(handle)


def test_the_recorded_registry_is_well_formed_and_names_an_owner():
    doc = _registry()
    assert doc["schema"] == "secret-rotation-registry/v1"
    entries = {entry["name"]: entry for entry in doc["secrets"]}
    assert "GH_PAT" in entries, "the secret the fast path depends on is not recorded"
    entry = entries["GH_PAT"]
    assert entry["owner"], "an expiry without an owner is a date nobody answers for"
    assert entry["expiry"], "no expiry recorded"
    assert entry["created_at"], "created_at is the measurable half of the record"
    assert entry["consumers"], "a credential with no named consumer is unwatched"
    assert entry["expiry_basis"], \
        "the date must say whether it is observed or assumed; GitHub exposes no PAT expiry"


def test_the_real_registry_is_clear_inside_its_expiry():
    result = _run("--today", "2026-12-08")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "inside their declared expiry" in result.stdout


def test_a_credential_inside_its_warn_window_fails():
    result = _run("--today", "2026-12-29")
    assert result.returncode == 1, result.stdout
    assert "DUE" in result.stdout
    assert "::error::" in result.stdout


def test_an_expired_credential_fails():
    result = _run("--today", "2027-02-01")
    assert result.returncode == 1, result.stdout
    assert "EXPIRED" in result.stdout


def test_a_malformed_registry_fails_closed():
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "registry.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump({"schema": "secret-rotation-registry/v1",
                       "secrets": [{"name": "GH_PAT"}]}, handle)
        result = _run("--registry", path, "--today", "2026-12-08")
        assert result.returncode == 1, result.stdout
        assert "missing required field" in result.stdout


def test_an_unreadable_registry_is_a_distinct_exit_code():
    result = _run("--registry", os.path.join(ROOT, "docs", "does-not-exist.json"),
                  "--today", "2026-12-08")
    assert result.returncode == 2, "fail closed: 2 is 'cannot measure', not 'clear'"
    assert "::error::" in result.stdout


def test_a_consumer_that_no_longer_exists_is_caught():
    with tempfile.TemporaryDirectory() as tmp:
        doc = _registry()
        doc["secrets"][0]["consumers"] = [".github/workflows/renamed-away.yml"]
        path = os.path.join(tmp, "registry.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(doc, handle)
        result = _run("--registry", path, "--today", "2026-12-08")
        assert result.returncode == 1, result.stdout
        assert "does not exist" in result.stdout


def test_the_daily_check_workflow_wires_the_tool_and_can_page():
    assert os.path.exists(CHECK_WORKFLOW), "nothing runs the expiry check on a clock"
    text = open(CHECK_WORKFLOW, encoding="utf-8").read()
    assert "tools/check_secret_rotation.py" in text
    assert "schedule:" in text and "cron:" in text
    assert "issues: write" in text, "the page cannot be opened without issues: write"
    assert "timeout-minutes:" in text, "every job here carries a timeout"
    assert "[security]" in text, "the sticky issue has no stable title marker"


def test_a_failed_sender_run_pages_and_a_good_one_clears_the_page():
    text = open(SENDER, encoding="utf-8").read()
    assert "if: failure()" in text, \
        "a red sender run is still a log line; the card asks for a paging condition"
    assert "[fast-path]" in text, "the page has no stable title marker"
    assert "issues: write" in text, "the job cannot open the page without issues: write"
    assert "gh issue create" in text and "gh issue close" in text, \
        "the page must open on failure and close on the next success"
    assert "secret_rotation_registry.json" in text, \
        "the page must point at the recorded expiry"
    # A revoked PAT does not fix itself and a retry storm hides the cause.
    assert "for attempt in 1 2 3" in text, "the retry policy changed without review"


def main():
    cases = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_")]
    failed = 0
    for name, fn in cases:
        try:
            fn()
            print("PASS %s" % name)
        except Exception as exc:  # noqa: BLE001 - this is the case runner
            failed += 1
            print("FAIL %s: %s" % (name, exc))
    print("%d/%d secret-rotation cases passed" % (len(cases) - failed, len(cases)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
