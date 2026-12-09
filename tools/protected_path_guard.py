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

Usage
-----
    python3 tools/protected_path_guard.py --base <sha> --head <sha>
    python3 tools/protected_path_guard.py --base <sha> --head HEAD --allow 'updates/*.tmp'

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


class HeadMissingError(RuntimeError):
    """HEAD is absent from the checkout, which is a caller bug, not a skip.

    This was a real bug: on `pull_request`, actions/checkout materialises the
    merge ref, so `github.event.pull_request.head.sha` is not in the tree. The
    first version of this tool treated that as "undecidable" and exited 0, so
    the job went green having checked nothing. A range we cannot resolve on the
    head side is a misconfiguration and must fail.
    """


<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
def merge_base(repo, base, head):
    """Common ancestor of base and head, or None when it cannot be resolved.

    On `pull_request` the caller passes `base.sha`, which is the base branch TIP
    at the moment the event fired - not the commit the branch was cut from. Any
    file another agent adds to the base branch after that point is absent from
    the head, so a two-dot diff against the tip reports it as DELETED and the
    guard fails a PR that changed nothing under a protected root. The range that
    a PR actually introduced is merge-base(base, head)..head.

    Returns None (not an exception) when the history needed is absent - a
    depth-1 checkout cannot answer this - because the caller must then fall back
    to the supplied base and say so rather than silently narrowing the range.
    """
    try:
        out = git(repo, "merge-base", base, head)
    except GitError:
        return None
    return out.strip() or None


def evaluate(repo, base, head, roots, allow, explicit_merge_base=None):
    """Return (violations, used_allowances, skipped_reason, range_basis).

    Raises HeadMissingError when `head` is not in the checkout.

    `range_basis` is a human-readable statement of which commit the range was
    measured from, so a green run cannot hide which base it used.
    """
    if not base or is_zero_sha(base):
        return [], [], "base commit is empty or all-zeros (first push)", None, None
    if not commit_exists(repo, base):
        return [], [], "base commit %s is not in this checkout" % base[:10], None, None
<<<<<<< HEAD
=======
def evaluate(repo, base, head, roots, allow):
    """Return (violations, used_allowances, skipped_reason).

    Raises HeadMissingError when `head` is not in the checkout.
    """
    if not base or is_zero_sha(base):
        return [], [], "base commit is empty or all-zeros (first push)"
    if not commit_exists(repo, base):
        return [], [], "base commit %s is not in this checkout" % base[:10]
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
    if not commit_exists(repo, head):
        raise HeadMissingError(
            "head commit %s is not in this checkout (check the ref that was "
            "checked out -- on pull_request this must be the PR head, not the "
            "merge ref)" % head[:10]
        )

<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
    effective = explicit_merge_base or merge_base(repo, base, head)
    if effective and effective != base:
        range_basis = ("merge-base %s of base tip %s and head %s"
                       % (effective[:10], base[:10], head[:10]))
    elif effective:
        range_basis = "base %s is already the merge base with %s" % (
            base[:10], head[:10])
    else:
        effective = base
        range_basis = (
            "MERGE BASE UNRESOLVED between %s and %s, so this range was measured "
            "from the base TIP. Commits another agent added to the base branch "
            "after this branch was cut will be reported as deletions: deepen the "
            "fetch if this is a false positive." % (base[:10], head[:10]))

    candidates = [p for p in deleted_paths(repo, effective, head) if is_protected(p, roots)]
    allowances = trailer_allowances(repo, effective, head)
<<<<<<< HEAD
=======
    candidates = [p for p in deleted_paths(repo, base, head) if is_protected(p, roots)]
    allowances = trailer_allowances(repo, base, head)
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
    for pattern in allow:
        allowances.append(("--allow", pattern))

    violations = []
    used = []
    for path in candidates:
        matched = [a for a in allowances if matches_allowance(path, a[1])]
        if matched:
            used.extend(matched)
        else:
            violations.append(path)
<<<<<<< HEAD
<<<<<<< HEAD
    return violations, used, None, range_basis, effective
=======
    return violations, used, None
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
    return violations, used, None, range_basis, effective
>>>>>>> origin/main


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
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
    parser.add_argument(
        "--merge-base",
        default=None,
        help="the common ancestor of --base and --head; when omitted it is "
             "resolved with git merge-base and the range is measured from it "
             "(without it a PR is diffed against the base TIP)",
    )
<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
    parser.add_argument("--quiet", action="store_true", help="only print on failure")
    args = parser.parse_args(argv)

    roots = normalise_roots(args.root or DEFAULT_ROOTS)

    try:
<<<<<<< HEAD
<<<<<<< HEAD
        violations, used, skipped, range_basis, effective_base = evaluate(
            args.repo, args.base, args.head, roots, args.allow,
            explicit_merge_base=args.merge_base,
=======
        violations, used, skipped = evaluate(
            args.repo, args.base, args.head, roots, args.allow
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
        violations, used, skipped, range_basis, effective_base = evaluate(
            args.repo, args.base, args.head, roots, args.allow,
            explicit_merge_base=args.merge_base,
>>>>>>> origin/main
        )
    except HeadMissingError as exc:
        print("PROTECTED PATH GUARD: cannot check this range: %s" % exc, file=sys.stderr)
        return 2
    except GitError as exc:
        print("PROTECTED PATH GUARD: could not evaluate range: %s" % exc, file=sys.stderr)
        return 2

    if skipped:
        print("PROTECTED PATH GUARD: skipped -- %s" % skipped)
        return 0

<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
    # Say which commit the range was measured from, on success as well as failure:
    # a green run that silently used the base tip is the false-negative twin of
    # the false positive this resolves.
    if range_basis and not args.quiet:
        if range_basis.startswith("MERGE BASE UNRESOLVED"):
            print("::warning title=protected-path-guard-no-merge-base::%s" % range_basis)

<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
    if not violations:
        if not args.quiet:
            print(
                "PROTECTED PATH GUARD: clean -- no unexplained deletions under %s"
                % ", ".join(roots)
            )
<<<<<<< HEAD
<<<<<<< HEAD
            if range_basis and not range_basis.startswith("MERGE BASE UNRESOLVED"):
                print("  range measured from %s" % range_basis)
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
            if range_basis and not range_basis.startswith("MERGE BASE UNRESOLVED"):
                print("  range measured from %s" % range_basis)
>>>>>>> origin/main
            for sha, pattern in used:
                print("  allowed by %s: %s" % (sha, pattern))
        return 0

    print(
        "PROTECTED PATH GUARD: %d protected path(s) deleted in %s..%s"
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
        % (len(violations), (effective_base or args.base)[:10], args.head[:10])
    )
    print("  range measured from %s" % (range_basis or "the supplied base"))
    for path in violations:
        origin = deleting_commit(args.repo, effective_base or args.base, args.head, path)
<<<<<<< HEAD
=======
        % (len(violations), args.base[:10], args.head[:10])
    )
    for path in violations:
        origin = deleting_commit(args.repo, args.base, args.head, path)
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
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
