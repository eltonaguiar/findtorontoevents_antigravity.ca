#!/usr/bin/env python3
"""Refuse to delete a path that git still has registered as a worktree.

INCIDENT 2026-12-24: a worker cleaning up a botched MSYS path ran `rm -rf C:/c`.
That directory was the PARENT of three registered worktrees of this repo, so one
command removed three checkouts. Two were recovered with `git restore --source=HEAD`
and the third's branch was already pushed, but nothing in the tree refused the
delete: git keeps worktree registrations under `.git/worktrees/<name>` and a plain
`rm` never reads them.

This is the pre-delete check. For each path it answers, offline:

    "if this tree is deleted, does a registered worktree go with it?"

Both shapes of the incident are refused: the target IS a registered worktree, and
the target CONTAINS one or more registered worktrees.

A registration is only visible from the repository that owns it, so the guard also
looks for `.git` links under the target - a checkout, clone, submodule or worktree
of ANY repository. That half needs no repository at all, which is what keeps a
target outside every repo from reading as "safe".

Run it before the delete:

    python -m tools.worktree_rm_guard 'C:/c'
    python -m tools.worktree_rm_guard --json 'C:/c' 'C:/tmp/wt-dbreaper'
    python -m tools.worktree_rm_guard --list          # registered worktrees, tab-separated

Exit codes so a shell can gate on it:

    0  every target is safe to delete
    2  a target would delete a registered worktree - do not
    3  could not verify (no repository found, or `git worktree list` failed)

Read-only: this never prunes, deletes, or writes. To retire a worktree, use
`git worktree remove <path>` so the registration goes with the directory, or
`git worktree prune` once the directory is already gone.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

EXIT_SAFE = 0
EXIT_REFUSED = 2
EXIT_UNVERIFIED = 3

_GIT_TIMEOUT = 60


def _norm(path: str) -> str:
    """Absolute, symlink-resolved, case-folded: one spelling per directory."""
    return os.path.normcase(os.path.realpath(path))


def _inside(child: str, parent: str) -> bool:
    """True when `child` is strictly below `parent`, compared per path component."""
    return child.startswith(parent.rstrip(os.sep) + os.sep)


def _git(args: list[str], cwd: str) -> tuple[str | None, str]:
    try:
        proc = subprocess.run(
            ["git", *args], cwd=cwd, capture_output=True, text=True, timeout=_GIT_TIMEOUT
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return None, f"{type(exc).__name__}: {exc}"
    if proc.returncode != 0:
        return None, (proc.stderr or proc.stdout).strip() or f"git exited {proc.returncode}"
    return proc.stdout, ""


def find_repo(path: str) -> tuple[str | None, str]:
    """Nearest ancestor of `path` (inclusive) that git recognises as a repository."""
    current = os.path.abspath(path)
    while True:
        if os.path.isdir(current):
            out, err = _git(["rev-parse", "--show-toplevel"], current)
            if out:
                return out.strip(), ""
            if err and "not a git repository" not in err.lower():
                return None, f"{current}: {err}"
        parent = os.path.dirname(current)
        if parent == current:
            return None, f"no git repository at or above {path}"
        current = parent


def list_worktrees(repo: str) -> tuple[list[dict], str]:
    """Parse `git worktree list --porcelain` into path/head/branch/locked records."""
    out, err = _git(["worktree", "list", "--porcelain"], repo)
    if out is None:
        return [], err
    entries: list[dict] = []
    current: dict | None = None
    for line in out.splitlines():
        if line.startswith("worktree "):
            current = {
                "path": line[len("worktree "):],
                "head": None,
                "branch": None,
                "locked": None,
            }
            entries.append(current)
        elif current is not None and line.startswith("HEAD "):
            current["head"] = line[len("HEAD "):]
        elif current is not None and line.startswith("branch "):
            current["branch"] = line[len("branch "):].replace("refs/heads/", "", 1)
        elif current is not None and line.startswith("locked"):
            current["locked"] = line[len("locked"):].strip() or "locked"
    return entries, ""


def find_git_links(root: str, max_dirs: int = 20000) -> list[dict]:
    """Checkouts, clones, submodules or worktrees anywhere at or below `root`.

    Registry-independent: a `.git` directory is a repository, a `.git` file is a
    worktree/submodule link, and either one means deleting `root` destroys a
    working tree. Bounded by `max_dirs` so a huge target cannot turn the check into
    a full-disk walk; `truncated` says the walk stopped early.
    """
    links: list[dict] = []
    visited = 0
    truncated = False
    if not os.path.isdir(root):
        return links
    for current, dirnames, filenames in os.walk(root, followlinks=False):
        visited += 1
        if visited > max_dirs:
            truncated = True
            break
        if ".git" in dirnames:
            links.append({"path": os.path.join(current, ".git"), "kind": "repo-root"})
            dirnames.remove(".git")  # never descend inside a repository's own gitdir
        elif ".git" in filenames:
            links.append({"path": os.path.join(current, ".git"), "kind": "checkout-link"})
    if truncated:
        links.append({"path": root, "kind": "walk-truncated", "max_dirs": max_dirs})
    return links


def check_targets(
    targets: list[str], repo: str | None = None, max_dirs: int = 20000
) -> dict:
    """Classify every target: safe, refused, or unverified (registration unreadable)."""
    results = []
    for target in targets:
        record: dict = {
            "target": target,
            "resolved": _norm(target),
            "verdict": "safe",
            "matches": [],
        }
        where_repo = repo
        note = ""
        if where_repo is None:
            where_repo, note = find_repo(target)
        if where_repo is None:
            # No registration is readable, but a checkout of any repository under
            # the target is still fatal - and needs no repository to detect.
            record["git_links"] = find_git_links(target, max_dirs)
            if record["git_links"]:
                record["verdict"] = "refused"
                record["matches"] = [
                    {
                        "kind": "git-link-" + link["kind"],
                        "path": link["path"],
                        "branch": None,
                        "head": None,
                        "locked": None,
                    }
                    for link in record["git_links"]
                ]
            else:
                record["verdict"] = "unverified"
                record["detail"] = note
            results.append(record)
            continue
        entries, err = list_worktrees(where_repo)
        if err:
            record["verdict"] = "unverified"
            record["detail"] = f"{where_repo}: {err}"
            results.append(record)
            continue
        record["repo"] = _norm(where_repo)
        here = record["resolved"]
        for entry in entries:
            where = _norm(entry["path"])
            if where == here:
                kind = "is-worktree"
            elif _inside(where, here):
                kind = "contains-worktree"
            else:
                continue
            record["matches"].append(
                {
                    "kind": kind,
                    "path": entry["path"],
                    "branch": entry["branch"],
                    "head": entry["head"],
                    "locked": entry["locked"],
                }
            )
        if record["matches"]:
            record["verdict"] = "refused"
        else:
            # A different repository may own a checkout under this target, and its
            # registrations are invisible from here.
            record["git_links"] = find_git_links(target, max_dirs)
            if record["git_links"]:
                record["verdict"] = "refused"
                record["matches"] = [
                    {
                        "kind": "git-link-" + link["kind"],
                        "path": link["path"],
                        "branch": None,
                        "head": None,
                        "locked": None,
                    }
                    for link in record["git_links"]
                ]
        results.append(record)
    return {
        "targets": results,
        "refused": any(r["verdict"] == "refused" for r in results),
        "unverified": any(r["verdict"] == "unverified" for r in results),
    }


def _print_human(report: dict) -> None:
    for record in report["targets"]:
        target = record["target"]
        if record["verdict"] == "safe":
            print(f"OK        {target}: no registered git worktree at or below it")
        elif record["verdict"] == "unverified":
            print(f"UNVERIFIED {target}: {record.get('detail', 'registration unreadable')}")
            print("          cannot prove this delete is safe; check it by hand")
        else:
            count = len(record["matches"])
            noun = "worktree" if count == 1 else "worktrees"
            print(f"REFUSED   {target}: deleting it deletes {count} registered git {noun}")
            for match in record["matches"]:
                if match["branch"] is None and match["head"] is None:
                    print(f"            {match['kind']:<18} {match['path']}")
                    continue
                label = match["branch"] or (match["head"] or "detached")[:12]
                locked = f" [locked: {match['locked']}]" if match["locked"] else ""
                print(f"            {match['kind']:<18} {match['path']}  ({label}){locked}")
            print("            retire it with `git worktree remove <path>` instead")
    if report["refused"]:
        print("DO NOT DELETE: a target owns a registered git worktree", file=sys.stderr)
    elif report["unverified"]:
        print("CANNOT VERIFY: registration unreadable for a target", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Refuse to delete a path git has registered as a worktree, or that contains one.",
    )
    parser.add_argument("targets", nargs="*", help="paths that are about to be deleted")
    parser.add_argument("--repo", help="repository to read registrations from (default: nearest ancestor)")
    parser.add_argument("--json", action="store_true", help="machine-readable report on stdout")
    parser.add_argument("--list", action="store_true", help="print the registered worktrees and exit")
    parser.add_argument(
        "--max-dirs",
        type=int,
        default=20000,
        help="directories to walk under a target when looking for .git links (default 20000)",
    )
    args = parser.parse_args(argv)

    if args.list:
        where = args.repo or os.getcwd()
        found, note = (where, "") if args.repo else find_repo(where)
        if found is None:
            print(f"no repository: {note}", file=sys.stderr)
            return EXIT_UNVERIFIED
        entries, err = list_worktrees(found)
        if err:
            print(f"{found}: {err}", file=sys.stderr)
            return EXIT_UNVERIFIED
        for entry in entries:
            print(f"{entry['path']}\t{entry['branch'] or entry['head'] or ''}")
        return EXIT_SAFE

    if not args.targets:
        parser.error("give at least one path to check, or --list")

    report = check_targets(args.targets, repo=args.repo, max_dirs=args.max_dirs)
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        _print_human(report)
    if report["refused"]:
        return EXIT_REFUSED
    if report["unverified"]:
        return EXIT_UNVERIFIED
    return EXIT_SAFE


if __name__ == "__main__":
    sys.exit(main())
