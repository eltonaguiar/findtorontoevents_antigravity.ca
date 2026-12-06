#!/usr/bin/env python3
"""Fail CI when a workflow stages the whole tree with a bare `git add -A`.

Why this exists
---------------
Three times in two days an automated job committed from a checkout that was
stale relative to origin/main. `git add -A` stages every difference between
the working tree and HEAD -- including deletions that upstream made while the
job was queued -- so the resulting commit silently reverts files the job never
touched:

  * 26dd4f9d      deleted 573 files including the ops-* workflows
  * 026bbdd9      reverted tools/build_forward_clock.py + tools/forward_tracker.py
  * 17e8f8d0      did it again seven minutes later

Neither the commit message (`... [skip ci]`) nor a green run reveals it; the
damage only shows up when the next PR fails to import the reverted module.

`tools/guard_ops_workflows.py` catches the damage *after* the fact by diffing a
commit range. This guard is the earlier gate: it rejects the **pattern** that
causes it, so the commit that would revert 573 files never gets created.

What counts as a violation
-------------------------
  * `git add -A`, `git add --all`, `git add .` with **no pathspec**
  * `git commit -a`, `git commit -am` (same blast radius, via tracked files)
  * `git add -A` on its own line inside a `run:` block -- the common case
  * `git checkout --theirs -- <dir>/` in a conflict fallback. This was the
    other half of the same incident: three workflows copied the pattern
    `git checkout --theirs -- alpha_engine/data/ && git add alpha_engine/data/`,
    which pulls origin's whole version of a directory the job never writes and
    stages it -- so the next push publishes a stale copy and reverts whatever
    other jobs had just committed there. List the job's own paths instead.

Allowed:
  * `git add -A -- data reports`      (scoped to paths this job wrote)
  * `git add file.json other/`        (already scoped)
  * `git checkout --ours -- "$f"`     (per-file conflict recovery)

Escape hatch: put `# guard-bare-git-add: allow <reason>` on the offending line
or on the line immediately above it. Use it only for a job that genuinely must
stage the whole tree, and say why in the same comment.

Usage:
    python3 tools/guard_bare_git_add.py                 # scan the repo
    python3 tools/guard_bare_git_add.py --root <dir>    # scan elsewhere (tests)
    python3 tools/guard_bare_git_add.py --json          # machine-readable

Exit codes: 0 clean, 1 violations found, 2 usage/path error.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

WORKFLOW_GLOBS = (".github/workflows/*.yml", ".github/workflows/*.yaml")
ALLOW_MARKER = "guard-bare-git-add: allow"

# `git add -A`, `git add --all`, `git add .` with nothing after them.
# Anything after `--` is a pathspec and is fine.
_ADD_ALL = re.compile(r"\bgit\s+add\s+(?:-A|--all|\.)\s*$")
# `git add -A -- path` is scoped; only flag when no pathspec follows.
_ADD_ALL_SCOPED = re.compile(r"\bgit\s+add\s+(?:-A|--all|\.)\s+(.*)$")
# `git commit -a`, `-am "msg"` (stages all tracked modifications).
_COMMIT_ALL = re.compile(r"\bgit\s+commit\s+(?:-[a-zA-Z]*a[a-zA-Z]*)\b")
# Blanket conflict recovery: `git checkout --theirs -- some/dir/` (a trailing
# slash marks a whole directory, not the per-file `-- "$f"` form).
_CHECKOUT = re.compile(r"\bgit\s+checkout\s+(?:--theirs|--ours)\s+--\s+(.*)$")
# `git rebase --abort` exits 128 when no rebase is in progress. Under
# `bash -e {0}` (every Actions `run:` block) that kills the step, and inside a
# `|| { ... }` recovery group errexit is still active, so an unguarded abort is
# the FIRST thing that runs after a failed pull and the step dies there.
# multi-asset-scanner.yml did exactly this every ~25 min on 2026-12-06: the
# commit succeeded, the step exited 128 ~65ms later, the commit was never
# pushed, and the recovery block plus the retry loop never executed. Must be
# written `git rebase --abort ... || true`.
_REBASE_ABORT = re.compile(r"\bgit\s+rebase\s+--abort\b")
_ABORT_GUARDS = ("|| true", "|| :", "||true")


def _checkout_dir_pathspec(rest: str) -> str | None:
    """Return the first whole-directory pathspec, or None.

    `alpha_engine/data/` (trailing slash) is a directory recovery; the scoped
    form `alpha_engine/data copy_trader_intel/data` names the directories a
    job owns and is deliberate, so it is not flagged.
    """
    for token in rest.split("#", 1)[0].split():
        if token.endswith("/"):
            return token
    return None


def _is_scoped(rest: str) -> bool:
    """True when the text after a `git add -A` is a real pathspec list."""
    rest = rest.split("#", 1)[0].strip()
    if not rest:
        return False
    # `--` alone is not a pathspec; `-- path` is.
    if rest.startswith("--"):
        return bool(rest[2:].strip())
    # A leading `-` means another option, not a path.
    return not rest.startswith("-")


def _allowed(lines: list[str], idx: int) -> bool:
    """True when this line (or the one above it) carries the allow marker."""
    if ALLOW_MARKER in lines[idx]:
        return True
    return idx > 0 and ALLOW_MARKER in lines[idx - 1]


def scan_text(text: str, name: str = "<text>") -> list[dict]:
    """Return violations found in one workflow/script body."""
    violations: list[dict] = []
    lines = text.splitlines()
    for idx, raw in enumerate(lines):
        line = raw.split("#", 1)[0]
        if "git" not in line:
            continue
        hit = None
        if _ADD_ALL.search(line):
            hit = "bare git add -A stages the whole tree"
        else:
            m = _ADD_ALL_SCOPED.search(line)
            if m and not _is_scoped(m.group(1)):
                hit = "git add -A with no pathspec stages the whole tree"
        if hit is None and _COMMIT_ALL.search(line):
            hit = "git commit -a stages every tracked modification"
        if hit is None:
            m = _CHECKOUT.search(line)
            if m and _checkout_dir_pathspec(m.group(1)):
                hit = (
                    "blanket `git checkout --theirs/--ours -- <dir>/` stages an "
                    "upstream directory"
                )
        if hit is None and _REBASE_ABORT.search(line):
            if not any(g in line for g in _ABORT_GUARDS):
                hit = (
                    "unguarded `git rebase --abort` exits 128 under errexit and "
                    "kills the step before recovery/push (use `|| true`)"
                )
        if hit is None:
            continue
        if _allowed(lines, idx):
            continue
        if _is_label_line(raw):
            continue
        violations.append(
            {
                "file": name,
                "line": idx + 1,
                "text": raw.strip(),
                "reason": hit,
            }
        )
    return violations


# A YAML step label cannot execute anything, but it can contain the pattern
# (`- name: No bare git add -A`) -- which made this guard flag its own workflow
# on its first CI run.
_LABEL_LINE = re.compile(r"^\s*-?\s*name:\s")


def _is_label_line(text: str) -> bool:
    """True for a YAML `name:` key (step/job label), which never runs code."""
    return bool(_LABEL_LINE.match(text))


def _is_comment_only(text: str) -> bool:
    """Skip pure comment lines so documentation about the pattern is fine."""
    return text.lstrip().startswith("#")


def scan_repo(root: Path) -> list[dict]:
    root = Path(root)
    violations: list[dict] = []
    files: list[Path] = []
    for pattern in WORKFLOW_GLOBS:
        files.extend(sorted(root.glob(pattern)))
    # Shell helpers are the other place a bare add can hide.
    files.extend(sorted((root / ".github" / "scripts").glob("*.sh")))
    for path in files:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        rel = str(path.relative_to(root)) if path.is_relative_to(root) else str(path)
        for v in scan_text(text, rel):
            if _is_comment_only(v["text"]):
                continue
            violations.append(v)
    return violations


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument(
        "--root",
        default=str(Path(__file__).resolve().parent.parent),
        help="Repo root to scan (default: parent of tools/)",
    )
    ap.add_argument("--json", action="store_true", help="Emit JSON instead of a table")
    args = ap.parse_args(argv)

    root = Path(args.root)
    if not root.is_dir():
        print(f"ERROR: {root} is not a directory", file=sys.stderr)
        return 2

    violations = scan_repo(root)
    if args.json:
        print(json.dumps({"violations": violations, "count": len(violations)}, indent=2))
    elif violations:
        print(
            "FAIL: workflow code stages the whole tree (silent-revert hazard).\n"
            "Scope the add to the paths this job writes, e.g.\n"
            "    git add -A -- alpha_engine/data reports\n"
            "or add `# guard-bare-git-add: allow <reason>` if the whole tree is intended.\n"
        )
        for v in violations:
            print(f"  {v['file']}:{v['line']}: {v['reason']}")
            print(f"      {v['text']}")
        print(f"\n{len(violations)} violation(s).")
    else:
        print("OK: no bare `git add -A` / `git commit -a` in workflows or scripts.")
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main())
