#!/usr/bin/env python3
"""Refuse to publish an OLDER copy of a protected SOURCE file than the remote tip's.

The hub vintage guard covers generated artifacts. It does not cover the code that
generates them, and a stale-branch merge reverts source with the same ease. Measured
on 2026-12-09: the same merges that reverted the hub (commit e61c7985, main's board
16:30:58Z/106,791 -> 14:16:30Z/106,790) also reverted tools/strategy_hub.py to a
copy that predated the instrument-coverage split, so the regenerated hub silently
lost `unknown_row_declared` / `unknown_row_undeclared` for two cycles. Nothing in the
push path noticed: the push succeeded, the workflow reported success, and the only
signal was a field quietly missing from a 29 MB JSON.

The rule this tool enforces is deliberately narrow, so it can never revert a genuine
edit:

    if this commit did not change a protected path since the merge base, and the
    remote tip did, then our copy is stale by descent and the remote copy wins.

A job that really edited the path has head_blob != merge_base_blob and is left
alone. A path both sides changed is reported as a CONFLICT and fails the step
closed (exit 3) instead of silently picking a side.

Modes
-----
default        restore each stale protected path from the reference into the index
               and the working tree, and amend the pending commit.
--check        report only; exit 3 when anything is stale or conflicting.
--stale-paths  print the stale paths, one per line; exit 0.
--no-amend     restore index+worktree but leave HEAD alone.

Exit codes: 0 nothing to do / restored, 2 git or ref unreadable (fail closed),
3 conflict (both sides edited a protected path).
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys

# Windows hosts carry a blocked MSYS git earlier on PATH; a caller that knows the
# real binary can pass it here without changing any other behaviour.
GIT_BIN = os.environ.get("GIT_BIN") or "git"

# Source files whose silent reversion has already cost measured work, plus the
# guards' own files. A path that does not exist on both sides is skipped, so this
# list is safe to ship before a file lands.
DEFAULT_PROTECTED = (
    "tools/strategy_hub.py",
    "tools/hub_vintage_guard.py",
    "tools/source_reversion_guard.py",
    "tools/cost_basis.py",
    "tests/test_instrument_coverage.py",
    "tests/test_hub_vintage_guard.py",
    "tests/test_source_reversion_guard.py",
)

PATHS_FILE = ".github/protected_source_paths.txt"


def _git(repo: str, *args: str, check: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(
        [GIT_BIN, "-C", repo, *args], capture_output=True, text=True, timeout=300
    )


def _blob(repo: str, rev: str, path: str) -> str:
    """Blob sha of `path` at `rev`, or "" when that rev does not carry it."""
    proc = _git(repo, "rev-parse", "%s:%s" % (rev, path))
    return proc.stdout.strip() if proc.returncode == 0 else ""


def _merge_base(repo: str, a: str, b: str) -> str:
    proc = _git(repo, "merge-base", a, b)
    return proc.stdout.strip() if proc.returncode == 0 else ""


def protected_paths(repo: str, extra_file: str | None = None) -> list[str]:
    paths = list(DEFAULT_PROTECTED)
    candidate = os.path.join(repo, extra_file or PATHS_FILE)
    if os.path.exists(candidate):
        with open(candidate, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.split("#", 1)[0].strip()
                if line and line not in paths:
                    paths.append(line)
    env = os.environ.get("PROTECTED_SOURCE_PATHS", "")
    for chunk in env.replace(";", ",").split(","):
        chunk = chunk.strip()
        if chunk and chunk not in paths:
            paths.append(chunk)
    return paths


def classify(repo: str, ref: str, path: str, intent: set[str]) -> tuple[str, str]:
    """Return (state, detail) for one protected path.

    States: same | absent (ref has no such path) | ahead (we edited it) |
    stale (our copy predates the remote's) | conflict (both sides edited).
    """
    ref_sha = _blob(repo, ref, path)
    head_sha = _blob(repo, "HEAD", path)
    if not ref_sha:
        return "absent", "%s does not carry the path" % ref
    if head_sha == ref_sha:
        return "same", "identical at HEAD and %s" % ref
    if not head_sha:
        return "stale", "HEAD deleted a file %s still has" % ref
    base = _merge_base(repo, "HEAD", ref)
    if base:
        base_sha = _blob(repo, base, path)
        if head_sha == base_sha:
            return "stale", "unchanged since merge-base %s, %s advanced it" % (base[:10], ref)
        if ref_sha == base_sha:
            return "ahead", "this commit edited it, %s did not" % ref
        return "conflict", "both sides edited it since merge-base %s" % base[:10]
    if path in intent:
        return "ahead", "no merge base; path is in this run's authored set"
    return "stale", "no merge base with %s and this run did not author it" % ref


def restore(repo: str, ref: str, path: str) -> None:
    _git(repo, "checkout", ref, "--", path)


def run(repo: str, ref: str, apply: bool, amend: bool, intent: set[str],
        paths_file: str | None = None) -> int:
    proc = _git(repo, "rev-parse", "--verify", "--quiet", ref)
    if proc.returncode != 0:
        print("source-reversion-guard: ERROR cannot resolve ref %s" % ref, file=sys.stderr)
        return 2

    stale: list[str] = []
    conflicts: list[str] = []
    for path in protected_paths(repo, paths_file):
        state, detail = classify(repo, ref, path, intent)
        if state == "same" or state == "absent":
            continue
        if state == "ahead":
            print("source-reversion-guard: ok      %s (%s)" % (path, detail))
            continue
        if state == "conflict":
            conflicts.append(path)
            print("source-reversion-guard: CONFLICT %s (%s)" % (path, detail))
            continue
        stale.append(path)
        print("source-reversion-guard: STALE    %s (%s)" % (path, detail))

    if conflicts:
        print(
            "source-reversion-guard: refusing to choose between two edits of a protected "
            "source path; rebase or resolve by hand: %s" % ", ".join(conflicts),
            file=sys.stderr,
        )
        return 3

    if not stale:
        print("source-reversion-guard: OK no protected source path is stale vs %s" % ref)
        return 0

    if not apply:
        print("source-reversion-guard: --check only, tree untouched")
        return 3

    for path in stale:
        restore(repo, ref, path)
    if amend:
        _git(repo, "commit", "--amend", "--no-edit", "--allow-empty")
    print(
        "source-reversion-guard: restored %d path(s) from %s%s: %s"
        % (len(stale), ref, "" if amend else " (index only)", ", ".join(stale))
    )
    return 0


def stale_paths(repo: str, ref: str, intent: set[str], paths_file: str | None = None) -> int:
    for path in protected_paths(repo, paths_file):
        state, _detail = classify(repo, ref, path, intent)
        if state == "stale":
            print(path)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Refuse to publish an older copy of a protected source file."
    )
    parser.add_argument("--repo", default=".")
    parser.add_argument("--branch", default="main")
    parser.add_argument("--ref", default=None)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--no-amend", action="store_true")
    parser.add_argument("--stale-paths", action="store_true")
    parser.add_argument("--paths-file", default=None)
    parser.add_argument(
        "--intent",
        action="append",
        default=[],
        help="path this run authored; repeatable. Used only when no merge base exists.",
    )
    args = parser.parse_args(argv)
    ref = args.ref or "origin/%s" % args.branch
    intent = {p.strip() for p in args.intent if p.strip()}
    if args.stale_paths:
        return stale_paths(args.repo, ref, intent, args.paths_file)
    return run(
        args.repo,
        ref,
        apply=not args.check,
        amend=not args.no_amend,
        intent=intent,
        paths_file=args.paths_file,
    )


if __name__ == "__main__":
    sys.exit(main())
