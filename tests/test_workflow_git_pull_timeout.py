"""Regression guard: no workflow step may run an uncapped `git pull`.

Why this exists. A bare `git pull` in a commit step has no per-operation cap, so a
stalled fetch consumes the whole job `timeout-minutes` and GitHub reports the run
`cancelled` -- the commit is discarded and the schedule silently loses a slot.
That is what killed signal-recorder 48144022597 (27.9 min hang) and backfill
48132615132 (32.9 min) on 2026-12-08. The fix (PR #1644) bounded the pull inside
the push helpers; this sweep removed 43 redundant inline pulls (safe_push.sh /
safe_commit_push.sh already pull under GIT_NET_TIMEOUT) and wrapped the remaining
inline pulls in the `|| { ... }` recovery shapes as:

    timeout -k 10 "${GIT_PULL_TIMEOUT:-75}" git pull ...

A `timeout N` alone only sends TERM and git can take seconds to die while its
children hold the pipe, hence `-k 10` (after the grace period TERM becomes KILL).

The scan is line-based over each bash `run:` block because that is how the defect
appears: a shell line inside a YAML scalar. Comment lines and non-bash shells
(PowerShell blocks that shell out to WSL) are skipped; every exemption has to be
listed in ALLOWED with a reason and must still match a real line, so a stale
exemption fails here instead of silently widening the hole.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW_DIR = REPO_ROOT / ".github" / "workflows"

# Simple-command separators. `${...}` braces are deliberately NOT separators: the
# cap itself is written as "${GIT_PULL_TIMEOUT:-75}", so splitting on "{" would
# hide the `timeout` that precedes the pull.
_SEPARATORS = re.compile(r"\|\||&&|;|(?<!\|)\|(?!\|)|\bthen\b|\bdo\b|\belse\b")

# Quoted spans are message text, not commands: `echo "::warning::git pull failed"`
# and JavaScript template literals in a `node -e` block both contain the words
# "git pull" without running one. Blank them before looking for commands.
_QUOTED = re.compile(r'"(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\'|`[^`]*`')

# Allowlist of (file name, exact stripped line) that may keep a bare `git pull`.
# Each entry needs a reason: documentation text, not an executed command.
ALLOWED: dict[tuple[str, str], str] = {}


def _bash_run_blocks() -> list[tuple[str, str]]:
    blocks: list[tuple[str, str]] = []
    paths = sorted(list(WORKFLOW_DIR.glob("*.yml")) + list(WORKFLOW_DIR.glob("*.yaml")))
    for path in paths:
        doc = yaml.safe_load(path.read_text(encoding="utf-8", errors="replace"))
        if not isinstance(doc, dict):
            continue

        def walk(node) -> None:
            if isinstance(node, dict):
                shell = str(node.get("shell") or "bash")
                run = node.get("run")
                if isinstance(run, str) and "pwsh" not in shell and "powershell" not in shell:
                    blocks.append((path.name, run))
                for value in node.values():
                    walk(value)
            elif isinstance(node, list):
                for value in node:
                    walk(value)

        walk(doc)
    return blocks


def uncapped_pulls(text: str) -> list[tuple[int, str]]:
    """Return (line number, stripped line) for each `git pull` with no `timeout`."""
    found: list[tuple[int, str]] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        if "git pull" not in line:
            continue
        stripped = line.strip()
        if stripped.startswith("#"):
            continue
        for segment in _SEPARATORS.split(_QUOTED.sub('""', line)):
            if not re.search(r"\bgit\s+pull\b", segment):
                continue
            if re.search(r"\btimeout\b", segment):
                continue
            found.append((lineno, stripped))
            break
    return found


# --- the detector itself --------------------------------------------------- #


def test_detector_flags_both_original_shapes():
    bad = [
        "git pull --rebase origin main || true",
        "git pull --rebase --no-recurse-submodules -X theirs origin main 2>/dev/null || {",
        "if ! git pull --rebase -X theirs origin main; then",
        "for i in 1 2 3; do git pull --rebase origin main && git push origin main && break; sleep 5; done",
    ]
    for line in bad:
        assert uncapped_pulls(line), f"detector missed the defect in: {line}"


def test_detector_accepts_the_fix_shapes():
    good = [
        'timeout -k 10 "${GIT_PULL_TIMEOUT:-75}" git pull --rebase origin main 2>/dev/null || true',
        'if ! timeout -k 10 "${GIT_PULL_TIMEOUT:-75}" git pull origin main; then',
        "for i in 1 2 3; do timeout -k 10 75 git pull --rebase origin main && git push origin main && break; sleep 5; done",
        "# git pull --rebase origin main (documented, not executed)",
        "echo \"::warning::git pull failed; using the checkout SHA\"",
    ]
    for line in good:
        assert not uncapped_pulls(line), f"detector false positive on: {line}"


def test_detector_detects_nothing_on_a_line_without_a_pull():
    assert not uncapped_pulls("git push origin HEAD:main")


# --- the repo -------------------------------------------------------------- #


def test_every_github_workflow_parses():
    paths = sorted(list(WORKFLOW_DIR.glob("*.yml")) + list(WORKFLOW_DIR.glob("*.yaml")))
    assert len(paths) > 300, "workflow glob matched too few files -- check the path"
    for path in paths:
        assert isinstance(
            yaml.safe_load(path.read_text(encoding="utf-8", errors="replace")),
            dict,
        ), f"{path.name} is not a mapping"


def test_no_workflow_runs_an_uncapped_git_pull():
    offenders: list[str] = []
    for name, run in _bash_run_blocks():
        for lineno, line in uncapped_pulls(run):
            if (name, line) in ALLOWED:
                continue
            offenders.append(f".github/workflows/{name}:{lineno}: {line}")
    assert not offenders, (
        "uncapped `git pull` in a workflow step -- a stalled fetch burns the whole "
        "job timeout-minutes and GitHub reports the run `cancelled`. Either delete "
        "the pull (safe_push.sh / safe_commit_push.sh already pull under a cap) or "
        "wrap it: timeout -k 10 \"${GIT_PULL_TIMEOUT:-75}\" git pull ...\n  "
        + "\n  ".join(offenders)
    )


def test_allowlist_entries_are_still_needed():
    stale = []
    blocks = _bash_run_blocks()
    for (name, line), _reason in ALLOWED.items():
        if not any(name == block_name and line in block for block_name, block in blocks):
            stale.append(f"{name}: {line}")
    assert not stale, "stale ALLOWED entry (no matching line any more): " + "; ".join(stale)
