"""Every ``lftp`` heredoc in ``db-sync-bidirectional.yml`` must bound its network waits.

Why this exists
---------------
lftp's defaults are wrong for a CI job that may meet a dead host:

===================  ==================================
``net:timeout``      ``5m``
``net:max-retries``  ``1000``
===================  ==================================

with ``net:reconnect-interval`` growing 15 s -> 300 s per retry. Against a host
that blackholes packets rather than refusing them, 1000 retries at 5 minutes
each is not a timeout, it is a hang that only ends when the job's
``timeout-minutes`` kills it.

Scope: this file covers ``db-sync-bidirectional.yml`` only. The same defect in
``db-sync-to-mirror.yml`` is fixed and guarded on ``main`` by PR #2706
(``ebe869baf2``) through ``tests/test_db_sync_lftp_network_budget.py``, at the
tighter ``net:timeout 20`` / ``net:max-retries 1``. Asserting that file here as
well would put two copies of one assertion in the tree, so the cases that
covered it were deleted rather than kept.

Invocation: ``python -m pytest tests/test_db_sync_lftp_bounded.py -v``
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

WORKFLOW = (
    Path(__file__).resolve().parents[1] / ".github" / "workflows" / "db-sync-bidirectional.yml"
)

# `cat > /tmp/x.script << LFTPEOF` ... `LFTPEOF`, whichever indentation the
# `run: |` block uses.
HEREDOC_RE = re.compile(
    r"cat > (?P<name>\S+\.script) <<\s*LFTPEOF\n(?P<body>.*?)\n\s*LFTPEOF",
    re.DOTALL,
)


def _steps(workflow: dict[str, Any]) -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = []
    for job in workflow["jobs"].values():
        steps.extend(job.get("steps", []))
    return steps


def _all_scripts(path: Path) -> list[tuple[str, str]]:
    """(script path, heredoc body) for every lftp script the workflow writes."""
    workflow = yaml.safe_load(path.read_text(encoding="utf-8"))
    found: list[tuple[str, str]] = []
    for step in _steps(workflow):
        run = step.get("run") or ""
        for match in HEREDOC_RE.finditer(run):
            found.append((match.group("name"), match.group("body")))
    return found


def test_workflow_writes_lftp_scripts() -> None:
    """Guard the guard: the regex must actually find the scripts.

    Without this, a rename of ``LFTPEOF`` would silently turn every assertion
    below into a no-op over an empty list, which is the failure mode this whole
    file exists to prevent.
    """
    assert _all_scripts(WORKFLOW), f"no lftp heredocs found in {WORKFLOW.name}"


def test_every_lftp_script_bounds_its_network_waits() -> None:
    """A dead host must cost seconds, not the job's whole wall clock."""
    unbounded = []
    for name, body in _all_scripts(WORKFLOW):
        missing = [
            directive
            for directive in ("net:timeout", "net:max-retries")
            if directive not in body
        ]
        if missing:
            unbounded.append(f"{name} (missing {', '.join(missing)})")

    assert not unbounded, (
        f"{WORKFLOW.name}: these lftp scripts rely on lftp's defaults "
        f"(net:timeout 5m, net:max-retries 1000) and will hang out the whole "
        f"timeout-minutes budget against an unreachable host: {unbounded}"
    )


def test_retry_count_is_small() -> None:
    """``net:max-retries`` must be a real bound, not a bigger default.

    A retry count in the hundreds reintroduces the hang with extra steps, so
    assert the number rather than just the directive's presence.
    """
    pattern = re.compile(r"^\s*set net:max-retries (\d+)\s*$", re.MULTILINE)
    for name, body in _all_scripts(WORKFLOW):
        match = pattern.search(body)
        assert match is not None, f"{name} sets no explicit net:max-retries"
        assert int(match.group(1)) <= 5, (
            f"{name} sets net:max-retries {match.group(1)}; anything above a "
            "handful is a hang against a host that blackholes packets"
        )


def test_timeout_is_bounded() -> None:
    """``net:timeout`` must be well under the job wall, in seconds."""
    pattern = re.compile(r"^\s*set net:timeout (\d+)\s*$", re.MULTILINE)
    for name, body in _all_scripts(WORKFLOW):
        match = pattern.search(body)
        assert match is not None, f"{name} sets no explicit net:timeout"
        assert int(match.group(1)) <= 60, (
            f"{name} sets net:timeout {match.group(1)}s; a minute is already "
            "generous for an FTP control connection and each retry pays it again"
        )
