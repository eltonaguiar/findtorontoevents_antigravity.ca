"""Repo root must not carry shell-redirection junk files.

Unquoted redirects run with CWD = repo root leave files literally named
``$``-something or ``=2`` (``> =2`` where ``2>`` was meant, ``> $.ci_run_id``
with the variable unset). Four of them were tracked at the root on 2026-12-08
(``$.ci_run_id``, ``$.regime_label``, ``=2``, ``=3``) even though .gitignore
ignores them, because a whole-tree commit re-added the checked-out copies.

Directories are not checked: only a root-level *file* name can be created by a
stray redirect.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_no_root_level_shell_artifact_files():
    offenders = sorted(
        p.name
        for p in ROOT.iterdir()
        if p.is_file() and ("$" in p.name or "=" in p.name)
    )
    assert offenders == [], (
        "Root-level file name(s) look like unquoted shell redirections: "
        f"{offenders}. Delete them from the index; .gitignore's anchored "
        "/$.* and /=* rules keep new ones out."
    )
