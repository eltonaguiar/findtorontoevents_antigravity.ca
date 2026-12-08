#!/usr/bin/env python3
"""Fail when a commit range deletes files under protected documentation roots.

Why this exists
---------------
On 2026-12-05 a direct agent commit (`50fafa8eb274`) deleted exactly the four
files another agent had committed 54 seconds earlier:

    research/theory_lab/etf_momentum_sweep.json
    research/theory_lab/registry_daily_ledger.json
    research/theory_lab/unblocked_ledger.json
    updates/strategy_exploration_2026-12-05.md

All four were present in its parent (`499bf54e9dc4`), so the tree was stale and
the deletion was unintended. Neither helper caught it:

  * `safe_push.sh` guards with a COUNT (`MASS_DELETE_LIMIT=15`) -- four paths
    never reach the threshold;
  * a direct `git commit` + `git push` never calls either helper at all.

A path-based rule is the missing layer. A local pre-commit hook cannot enforce
it either, because hooks live in `.git/hooks` (unversioned) and any agent can
commit with `--no-verify`. So this runs where every commit must pass: CI, over
the exact range a push or PR introduced.

What counts as a violation
--------------------------
A path under a protected root that is DELETED (not modified, not renamed) and
was not explicitly allowed. Renames are not losses and are not flagged. Stale
artifact churn is legitimate, so a commit can declare intent:

    git commit -m "prune superseded theory-lab ledgers

    Protected-Delete: research/theory_lab/registry_daily_ledger.json"

Trailer values accept shell globs, and a value ending in `/` allows everything
beneath it. An allowance that matches no deleted path allows nothing -- it is
not a blanket opt-out.

Which range is judged
---------------------
The range is anchored on the MERGE-BASE of ``--base`` and ``--head``, not on
``--base`` itself. A PR base can be the tip of a branch that has moved on since
the fork, and then ``git diff base head`` reports every file the base branch
gained after the fork as a deletion. Run 47881516576 (PR #1549) reported 13 such
phantoms, and run 47881516576's fix suppressed them after the fact by asking
whether a commit inside the range actually deleted the path.

Re-anchoring is better than suppressing: diffed from the fork point the phantom
path is not in the range at all, the trailer scan (`git log base..head`) sees
only the branch's own commits, and a deletion the branch really made is still a
deletion. The tool resolves the merge-base itself whenever ``--base`` is not an
ancestor of ``--head``, so every caller gets this: CI, a hand-run
`--base origin/main`, and a stale local branch. When the history is too shallow
to answer (a depth-1 CI checkout with no ancestry), the range stays as given and
per-commit attribution still prevents a false failure; the run says which anchor
it used either way.

Usage
-----
    python3 tools/protected_path_guard.py --base <sha> --head <sha>
    python3 tools/protected_path_guard.py --base <sha> --head HEAD --allow 'updates/*.tmp'
    python3 tools/protected_path_guard.py --base <sha> --head HEAD --no-merge-base

Exit codes: 0 clean or undecidable, 1 violations, 2 usage/git error.
"""

from __future__ import annotations

import argparse
import fnmatch
import subprocess
import sys

DEFAULT_ROOTS = (
    "updates/",
    "research/theory_lab/",
    "docs/strategy_hub/",
)

TRAILER = "Protected-Delete:"


class GitError(RuntimeError):
    """A git command needed to reach a verdict failed."""


def git(repo, *args, check=True):
    proc = subprocess.run(
        ("git", "-C", str(repo)) + args,
        capture_output=True,
        text=True,
        timeout=180,
    )
    if check and proc.returncode != 0:
        raise GitError(
            "git %s failed (rc=%d): %s"
            % (" ".join(args), proc.returncode, (proc.stderr or proc.stdout).strip())
        )
    return proc.stdout


def git_soft(repo, *args):
    """git() for probes whose FAILURE is an answer, not an error to raise."""
    proc = subprocess.run(
        ("git", "-C", str(repo)) + args,
        capture_output=True,
        text=True,
        timeout=180,
    )
    return proc.returncode, proc.stdout, proc.stderr


def is_ancestor(repo, base, head):
    """True / False / None (unknown) for `base` being an ancestor of `head`.

    `git merge-base --is-ancestor` exits 1 for "no" and 128 for "cannot tell"
    (shallow history, missing object). Collapsing those two into False would make
    the guard re-anchor on a merge-base it cannot compute and then fall back
    silently; keeping None distinct lets the caller skip the attempt.
    """
    rc, _out, _err = git_soft(repo, "merge-base", "--is-ancestor", base, head)
    if rc == 0:
        return True
    if rc == 1:
        return False
    return None


def resolve_merge_base(repo, base, head):
    """The fork point of base and head, or None when history cannot answer it."""
    rc, out, _err = git_soft(repo, "merge-base", base, head)
    if rc != 0:
        return None
    for line in out.splitlines():
        if line.strip():
            return line.strip()
    return None


def normalise_roots(roots):
    out = []
    for root in roots:
        cleaned = root.strip().replace("\\", "/")
        cleaned = cleaned[2:] if cleaned.startswith("./") else cleaned
        cleaned = cleaned.lstrip("/").rstrip("/")
        if not cleaned:
            continue
        out.append(cleaned + "/")
    return tuple(out)


def is_protected(path, roots):
    path = path.replace("\\", "/")
    for root in roots:
        if path == root[:-1] or path.startswith(root):
            return True
    return False


def deleted_paths(repo, base, head):
    """Paths deleted between base and head, with rename detection ON.

    `-M` makes a pure rename appear as `R100 old new` instead of `D old` +
    `A new`, which is what keeps `git mv` inside a protected root from being
    reported as data loss.
    """
    out = git(repo, "diff", "--name-status", "-M", "--diff-filter=D", base, head)
    paths = []
    for line in out.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        status = parts[0]
        if status.startswith("D") and len(parts) >= 2:
            paths.append(parts[1])
    return paths


def trailer_allowances(repo, base, head):
    """[(short_sha, pattern)] from `Protected-Delete:` lines in the range."""
    out = git(repo, "log", "--format=%H%x1f%B%x1e", "%s..%s" % (base, head))
    allowances = []
    for record in out.split("\x1e"):
        record = record.strip("\n")
        if not record.strip():
            continue
        sha, _, body = record.partition("\x1f")
        for line in body.splitlines():
            stripped = line.strip()
            if stripped.lower().startswith(TRAILER.lower()):
                value = stripped.split(":", 1)[1].strip()
                if value:
                    allowances.append((sha.strip()[:10], value))
    return allowances


def matches_allowance(path, pattern):
    pattern = pattern.replace("\\", "/")
    if pattern.endswith("/"):
        return path.startswith(pattern) or path == pattern[:-1]
    return path == pattern or fnmatch.fnmatchcase(path, pattern)


def deleting_commit(repo, base, head, path):
    try:
        return git(
            repo, "log", "-1", "--format=%h %s", "%s..%s" % (base, head), "--", path
        ).strip()
    except GitError:
        return ""


def deletion_happened_in_range(repo, base, head, path):
    """True when a commit inside base..head actually deleted ``path``.

    `git diff base head` alone cannot answer this. When head forked before the
    base tip and the base branch later ADDED files, those files look deleted in
    the diff even though no commit on the branch touched them. On 2026-12-07
    that produced 13 phantom deletions on a stale PR branch (run 47881516576),
    every one of them a file main had gained after the fork.

    Asking for a `--diff-filter=D` commit inside the range distinguishes the
    two cases: a real deletion has one, a stale tree does not.
    """
    try:
        out = git(
            repo, "log", "-1", "--diff-filter=D", "--format=%h",
            "%s..%s" % (base, head), "--", path,
        ).strip()
    except GitError:
        # Undecidable history (shallow boundary) -- do not invent a deletion.
        return False
    return bool(out)


def commit_exists(repo, sha):
    proc = subprocess.run(
        ("git", "-C", str(repo), "cat-file", "-e", "%s^{commit}" % sha),
        capture_output=True,
        text=True,
        timeout=60,
    )
    return proc.returncode == 0


def is_zero_sha(sha):
    return bool(sha) and set(sha) == {"0"}


def evaluate(repo, base, head, roots, allow, strict=False, use_merge_base=True):
    """Return (violations, used_allowances, skipped_reason, unattributed, anchored).

    ``anchored`` is ``(given_base, merge_base)`` when the range had to be
    re-anchored, otherwise None. Callers print it, so a reader can always tell
    which diff produced the verdict.
    """
    if not base or is_zero_sha(base):
        return [], [], "base commit is empty or all-zeros (first push)", [], None
    if not commit_exists(repo, base):
        return [], [], "base commit %s is not in this checkout" % base[:10], [], None
    if not commit_exists(repo, head):
        return [], [], "head commit %s is not in this checkout" % head[:10], [], None

    anchored = None
    if use_merge_base and base != head:
        ancestor = is_ancestor(repo, base, head)
        if ancestor is not True:
            fork = resolve_merge_base(repo, base, head)
            if fork and fork != base:
                anchored = (base, fork)
                base = fork

    candidates = [p for p in deleted_paths(repo, base, head) if is_protected(p, roots)]
    allowances = trailer_allowances(repo, base, head)
    for pattern in allow:
        allowances.append(("--allow", pattern))

    violations = []
    used = []
    unattributed = []
    for path in candidates:
        matched = [a for a in allowances if matches_allowance(path, a[1])]
        if matched:
            used.extend(matched)
            continue
        if strict or deletion_happened_in_range(repo, base, head, path):
            violations.append(path)
        else:
            unattributed.append(path)
    return violations, used, None, unattributed, anchored


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Fail when a commit range deletes files under protected roots."
    )
    parser.add_argument("--base", required=True, help="range start commit (exclusive)")
    parser.add_argument("--head", default="HEAD", help="range end commit (default HEAD)")
    parser.add_argument("--repo", default=".", help="repository path (default .)")
    parser.add_argument(
        "--root",
        action="append",
        default=None,
        help="protected root, repeatable (default: %s)" % ", ".join(DEFAULT_ROOTS),
    )
    parser.add_argument(
        "--allow",
        action="append",
        default=[],
        help="allow a path or glob, repeatable (same semantics as the trailer)",
    )
    parser.add_argument("--quiet", action="store_true", help="only print on failure")
    parser.add_argument(
        "--no-merge-base",
        dest="use_merge_base",
        action="store_false",
        help="judge `--base..--head` as given instead of re-anchoring on their "
             "merge-base (diagnostics: see what the un-anchored diff reports)",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="treat a path missing from head as a deletion even when no commit in the "
             "range deleted it (old behaviour; red on stale branches)",
    )
    args = parser.parse_args(argv)

    roots = normalise_roots(args.root or DEFAULT_ROOTS)

    try:
        violations, used, skipped, unattributed, anchored = evaluate(
            args.repo, args.base, args.head, roots, args.allow, args.strict,
            args.use_merge_base,
        )
    except GitError as exc:
        print("PROTECTED PATH GUARD: could not evaluate range: %s" % exc, file=sys.stderr)
        return 2

    if skipped:
        print("PROTECTED PATH GUARD: skipped -- %s" % skipped)
        return 0

    if anchored and not args.quiet:
        print(
            "PROTECTED PATH GUARD: base %s is not an ancestor of head, so the range is "
            "anchored at its merge-base %s" % (anchored[0][:10], anchored[1][:10])
        )

    if not violations:
        if not args.quiet:
            print(
                "PROTECTED PATH GUARD: clean -- no unexplained deletions under %s"
                % ", ".join(roots)
            )
            for sha, pattern in used:
                print("  allowed by %s: %s" % (sha, pattern))
            if unattributed:
                print(
                    "  %d path(s) missing from head but deleted by no commit in the range "
                    "(stale branch / ref-not-an-ancestor); not counted as data loss:"
                    % len(unattributed)
                )
                for path in unattributed:
                    print("    %s" % path)
        return 0

    print(
        "PROTECTED PATH GUARD: %d protected path(s) deleted in %s..%s"
        % (len(violations), args.base[:10], args.head[:10])
    )
    for path in violations:
        origin = deleting_commit(args.repo, args.base, args.head, path)
        print("  DELETED %s%s" % (path, ("\n    by %s" % origin) if origin else ""))
    print("")
    print("These paths exist in the parent commit, so a deletion is data loss unless")
    print("it was intended. Either restore them, or state the intent in the commit:")
    print("")
    print("    Protected-Delete: <path-or-glob>")
    print("")
    print("A glob is accepted; a value ending in '/' allows everything beneath it.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
