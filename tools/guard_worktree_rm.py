#!/usr/bin/env python3
"""Refuse to delete a path that is, contains, or lives inside a registered git worktree.

Why this exists
---------------
A fleet worker ran `rm -rf C:/c` to clear a scratch directory. `C:/c` was not
scratch: it was the *parent* of two registered worktrees of this repo
(`C:/c/tmp/wt-dbreaper`, `C:/c/tmp/wt-fcapi-login`), so the command deleted
tracked files inside live worktrees that no `git status` in the main checkout
would ever mention. `git worktree list` knew the whole time; nothing consulted
it before the delete.

This is that consultation, as one cheap CLI any agent can call first:

    python tools/guard_worktree_rm.py --check C:/c
    python tools/guard_worktree_rm.py --check "$TMPDIR/scratch" "$TMPDIR/other"

Exit 0 means "no registered worktree of a repo I could reach is equal to,
under, or above any of these paths". Exit 1 refuses and prints the offending
worktree plus the `git worktree list` porcelain that proves it. Exit 2 is a
usage or git failure -- never treat 2 as permission.

What it does not do
-------------------
It does not make `rm` safe, and there is no hook or wrapper installed. A caller
that skips this check deletes exactly as before. It is a pre-flight check, not
a seatbelt.

Reaching the right repo
-----------------------
Worktrees are enumerated per repository, from `git worktree list --porcelain`.
The repositories considered are:

  * the repo of the current working directory (so it works from inside any
    worktree of this repo, not just the primary checkout),
  * the repo of every checked path's nearest existing ancestor (so a path
    *inside* a worktree is caught even with no relationship to the cwd),
  * every `--repo <path>` / `--repo <worktree>` given on the command line.

Known limit, stated rather than hidden: a bare directory that merely *contains*
worktrees of an unrelated repo is only detectable if this runs from inside that
repo (or `--repo` names it). Nothing enumerates the machine's registrations
globally, and doing so would not be cheap.

Usage
-----
    python tools/guard_worktree_rm.py --check <path> [<path> ...]
    python tools/guard_worktree_rm.py --check C:/c --repo C:/Users/me/repo
    python tools/guard_worktree_rm.py -v --check ../scratch

Paths need not exist: they are resolved with symlinks expanded, and a missing
path is compared as its resolved string. On Windows comparison is
case-insensitive.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys

EXIT_OK = 0
EXIT_REFUSED = 1
EXIT_ERROR = 2

GIT_TIMEOUT = 60

REL_EQUAL = "equal"
REL_TARGET_CONTAINS = "target contains"
REL_TARGET_INSIDE = "target is inside"


class GitUnavailable(RuntimeError):
    """The git executable itself could not be run."""


class Worktree(object):
    """One `worktree <path>` stanza of `git worktree list --porcelain`."""

    __slots__ = ("path", "head", "branch", "locked", "prunable", "bare", "raw")

    def __init__(self, path, head="", branch="", locked=False, prunable=False,
                 bare=False, raw=""):
        self.path = path
        self.head = head
        self.branch = branch
        self.locked = locked
        self.prunable = prunable
        self.bare = bare
        self.raw = raw

    @property
    def native(self):
        """The registered path in this platform's separator, for grepping."""
        return os.path.normpath(self.path)

    @property
    def label(self):
        """Human name: the path plus the branch or detached state."""
        bits = [self.native]
        if self.branch:
            bits.append("[%s]" % self.branch)
        elif self.head:
            bits.append("[detached %s]" % self.head[:12])
        extra = []
        if self.prunable:
            extra.append("prunable")
        if self.locked:
            extra.append("locked")
        if self.bare:
            extra.append("bare")
        if extra:
            bits.append("(%s)" % ", ".join(extra))
        return " ".join(bits)

    def describe(self):
        """Everything git told us about this stanza, one line per field."""
        lines = []
        for line in self.raw.splitlines():
            line = line.strip()
            if line:
                lines.append(line)
        return lines


class Repo(object):
    __slots__ = ("cwd", "root", "worktrees", "source")

    def __init__(self, cwd, root, worktrees, source):
        self.cwd = cwd          # where the git call was made
        self.root = root        # toplevel of that worktree (may be None)
        self.worktrees = worktrees
        self.source = source    # why this repo was considered


# --------------------------------------------------------------------------- #
# path helpers
# --------------------------------------------------------------------------- #

def resolve(path):
    """Absolute, symlink-resolved, case-normalised, no trailing separator."""
    expanded = os.path.expanduser(path)
    if not os.path.isabs(expanded):
        expanded = os.path.join(os.getcwd(), expanded)
    real = os.path.realpath(expanded)
    real = os.path.normcase(real)
    real = os.path.normpath(real)
    if len(real) > 3:
        real = real.rstrip("\\/")
    return real


def nearest_existing(path):
    """`path` if it exists, else its closest existing ancestor (never '')."""
    current = path
    while True:
        if os.path.exists(current):
            return current
        parent = os.path.dirname(current)
        if parent == current or not parent:
            return current
        current = parent


def relation(a, b):
    """Component-wise containment between two already-resolved paths.

    Returns REL_EQUAL, REL_TARGET_CONTAINS (a is above b), REL_TARGET_INSIDE
    (a is below b), or None. String prefixes are not enough: `C:\\c` is a
    prefix of `C:\\cc` and is not an ancestor of it.
    """
    if a == b:
        return REL_EQUAL
    a_sep = a if a.endswith(("\\", "/")) else a + os.sep
    b_sep = b if b.endswith(("\\", "/")) else b + os.sep
    if b_sep.startswith(a_sep):
        return REL_TARGET_CONTAINS
    if a_sep.startswith(b_sep):
        return REL_TARGET_INSIDE
    return None


# --------------------------------------------------------------------------- #
# git
# --------------------------------------------------------------------------- #

def _git(cwd, *args):
    """Run git in `cwd`; return stdout, or None when git refused the request."""
    try:
        proc = subprocess.run(
            ("git",) + args,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=GIT_TIMEOUT,
            stdin=subprocess.DEVNULL,
        )
    except FileNotFoundError:
        raise GitUnavailable(
            "git is not on PATH, so registered worktrees cannot be enumerated; "
            "refusing to certify any path as safe to delete"
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise GitUnavailable("could not run git: %s" % exc)
    if proc.returncode != 0:
        return None
    return proc.stdout


def repo_root(path):
    out = _git(path, "rev-parse", "--show-toplevel")
    if not out:
        return None
    return out.strip() or None


def repo_identity(path):
    """Unique id for the repository at `path` (shared by all its worktrees).

    Must be the COMMON git dir, not `--absolute-git-dir`: a linked worktree's
    own git dir is `<common>/worktrees/<name>`, so keying on it would count one
    repository once per worktree and print the same listing twice.
    """
    out = _git(path, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if not out:
        return None
    return resolve(out.strip())


def parse_worktrees(text):
    """Parse `git worktree list --porcelain` into Worktree objects."""
    worktrees = []
    block = []

    def flush():
        if not block:
            return
        wt = Worktree(path=None, raw="\n".join(block))
        for line in block:
            if line.startswith("worktree "):
                wt.path = line[len("worktree "):].strip()
            elif line.startswith("HEAD "):
                wt.head = line[len("HEAD "):].strip()
            elif line.startswith("branch "):
                wt.branch = line[len("branch "):].strip()
            elif line.startswith("locked"):
                wt.locked = True
            elif line.startswith("prunable"):
                wt.prunable = True
            elif line.startswith("bare"):
                wt.bare = True
        if wt.path:
            worktrees.append(wt)
        del block[:]

    for line in text.splitlines():
        if line.strip():
            block.append(line.rstrip())
        else:
            flush()
    flush()
    return worktrees


def collect_repos(targets, extra_repos):
    """Every repo named by cwd, the targets' ancestors, and --repo."""
    probes = []

    cwd_root = repo_root(os.getcwd())
    if cwd_root:
        probes.append((os.getcwd(), "current directory"))

    for target in targets:
        probe = nearest_existing(target)
        if not os.path.isdir(probe):
            probe = os.path.dirname(probe) or probe
        if not os.path.isdir(probe):
            continue
        if repo_root(probe):
            probes.append((probe, "ancestor of %s" % target))

    for extra in extra_repos:
        probe = resolve(extra)
        if not os.path.isdir(probe):
            raise GitUnavailable("--repo %s is not a directory" % extra)
        probes.append((probe, "--repo"))

    repos = []
    seen = {}
    for probe, source in probes:
        identity = repo_identity(probe)
        if not identity:
            continue
        if identity in seen:
            continue
        porcelain = _git(probe, "worktree", "list", "--porcelain")
        if porcelain is None:
            continue
        repo = Repo(cwd=probe, root=repo_root(probe),
                    worktrees=parse_worktrees(porcelain), source=source)
        seen[identity] = repo
        repos.append(repo)
    return repos


# --------------------------------------------------------------------------- #
# verdict
# --------------------------------------------------------------------------- #

class Finding(object):
    """One target and the worktree it collides with."""

    __slots__ = ("target", "raw_target", "worktree", "kind", "repo")

    def __init__(self, target, raw_target, worktree, kind, repo):
        self.target = target
        self.raw_target = raw_target
        self.worktree = worktree
        self.kind = kind
        self.repo = repo

    def reason(self):
        if self.kind == REL_EQUAL:
            return "IS the registered worktree %s" % self.worktree.label
        if self.kind == REL_TARGET_CONTAINS:
            return "CONTAINS the registered worktree %s" % self.worktree.label
        return "is INSIDE the registered worktree %s" % self.worktree.label


def check(targets, repos):
    """Return (findings, checked) for the given targets."""
    findings = []
    for raw_target in targets:
        resolved = resolve(raw_target)
        for repo in repos:
            for wt in repo.worktrees:
                kind = relation(resolved, resolve(wt.path))
                if kind is None:
                    continue
                findings.append(Finding(resolved, raw_target, wt, kind, repo))
    return findings


def report(findings, targets, repos, verbose=False):
    """Print the refusal (or the acceptance line) and return an exit code."""
    if not findings:
        if verbose:
            print("ok: %d path(s) checked against %d repo(s), %d worktree(s)"
                  % (len(targets), len(repos),
                     sum(len(r.worktrees) for r in repos)))
            for target in targets:
                print("  allowed  %s" % target)
        return EXIT_OK

    # Group by the target as the caller wrote it, so one `rm -rf a b` line maps
    # to one block per path, and every colliding worktree is named.
    order = []
    grouped = {}
    for finding in findings:
        if finding.raw_target not in grouped:
            grouped[finding.raw_target] = []
            order.append(finding.raw_target)
        grouped[finding.raw_target].append(finding)

    print("REFUSED: %d of %d path(s) would delete or disturb a registered git worktree:"
          % (len(order), len(targets)))
    for raw_target in order:
        print("  %s" % raw_target)
        for finding in grouped[raw_target]:
            if finding.target != resolve(raw_target):
                print("    resolves to %s" % finding.target)
            print("    %s" % finding.reason())

    quoted = []
    for finding in findings:
        key = id(finding.repo)
        if key in quoted:
            continue
        quoted.append(key)
        print("")
        print("git worktree list --porcelain (found via %s, from %s):"
              % (finding.repo.source, finding.repo.cwd))
        for wt in finding.repo.worktrees:
            hit = any(f.worktree is wt for f in findings)
            for line in wt.describe():
                print("    %s" % line)
            if hit:
                print("    <-")

    print("")
    print("Refusing. These paths belong to live worktrees; deleting one removes")
    print("tracked files no other checkout will report. If a worktree really is")
    print("dead, retire it with `git worktree remove <path>` (or `git worktree")
    print("prune` for a prunable one) and re-run this check.")
    return EXIT_REFUSED


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="guard_worktree_rm",
        description="Refuse a delete when a path is, contains, or sits inside "
                    "a registered git worktree.",
    )
    parser.add_argument("--check", nargs="+", action="append", default=[],
                        metavar="PATH",
                        help="path about to be deleted (repeatable)")
    parser.add_argument("paths", nargs="*", metavar="PATH",
                        help="same as --check, accepted positionally")
    parser.add_argument("--repo", action="append", default=[], metavar="PATH",
                        help="extra repository or worktree whose registrations "
                             "must be consulted")
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="also list the allowed paths and the repos scanned")
    args = parser.parse_args(argv)

    targets = []
    for group in args.check:
        targets.extend(group)
    targets.extend(args.paths)

    if not targets:
        parser.error("give at least one path with --check <path>")

    try:
        repos = collect_repos(targets, args.repo)
    except GitUnavailable as exc:
        print("guard_worktree_rm: %s" % exc, file=sys.stderr)
        return EXIT_ERROR

    findings = check(targets, repos)
    try:
        return report(findings, targets, repos, verbose=args.verbose)
    except OSError as exc:  # broken stdout pipe
        print("guard_worktree_rm: %s" % exc, file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())
