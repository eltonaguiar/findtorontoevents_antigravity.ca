#!/usr/bin/env python3
"""Refuse to publish an older strategy-hub board than the one on the remote tip.

A job that checked out main before the exploration cron regenerated the hub can
publish an older generated board. When that commit integrates with the newer tip
(a merge resolved with -X ours, or a replay of a stale index), the stale copy wins
for the multi-MB generated artifacts and the board moves BACKWARDS silently.
Measured 2026-12-09: main's hub went from generated_at 16:30:58Z / 106,791 fills
to 14:16:30Z / 106,790 fills in commit e61c7985, dropping the instrument_coverage
block the newer regen had published.

Modes
-----
default        restore the hub family from the reference into the index and the
               working tree, and amend the pending commit when HEAD itself still
               carries the older board. A job that legitimately regenerated the
               hub has a NEWER stamp and is untouched.
--check        report the comparison, never touch the tree (diagnostics).
--stale-paths  print the hub-family paths whose ON-DISK copy is older than the
               reference, one per line; empty when nothing is stale. For flows
               that build a tree from selected paths (safe_commit_push's
               index-only mode) so they can keep origin's copy instead.
--no-amend     restore index+worktree but leave HEAD alone (index-only flows).

A hub that cannot be parsed is a fail-closed error (exit 2): publishing a corrupt
board is worse than failing the step.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import subprocess
import sys

# Windows hosts carry a blocked MSYS git earlier on PATH; a caller that knows the
# real binary can pass it here without changing any other behaviour.
GIT_BIN = os.environ.get("GIT_BIN") or "git"

HUB = "docs/strategy_hub/strategies_hub.json"

# Written together from the same rows and stamped by the hub's own generated_at;
# restoring the hub alone would leave siblings describing different numbers.
HUB_FAMILY = (
    "docs/strategy_hub/strategies_hub.json",
    "docs/strategy_hub/strategies.html",
    "docs/strategy_hub/strategies.json",
    "docs/strategy_hub/drilldown_v4.html",
    "docs/strategy_hub/all_trades.csv",
    "docs/strategy_hub/all_trades.json",
    "docs/strategy_hub/trade_log.csv",
)


def _git(repo: str, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    proc = subprocess.run(
        [GIT_BIN, "-C", repo, *args], capture_output=True, text=True, timeout=300
    )
    if check and proc.returncode != 0:
        raise RuntimeError(
            "git %s failed (%d): %s"
            % (" ".join(args), proc.returncode, (proc.stderr or "").strip()[:400])
        )
    return proc


def blob_exists(repo: str, rev: str, path: str) -> bool:
    return _git(repo, "cat-file", "-e", "%s:%s" % (rev, path), check=False).returncode == 0


def read_blob(repo: str, rev: str, path: str) -> str:
    return _git(repo, "show", "%s:%s" % (rev, path)).stdout


def parse_vintage(raw: str) -> _dt.datetime:
    """Parse the hub's generated_at into an aware datetime.

    Accepts a full ISO stamp with an offset and a trailing Z; a naive stamp is
    read as UTC.
    """
    doc = json.loads(raw)
    stamp = doc.get("generated_at")
    if not isinstance(stamp, str) or not stamp.strip():
        raise ValueError("hub has no generated_at string")
    text = stamp.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    value = _dt.datetime.fromisoformat(text)
    if value.tzinfo is None:
        value = value.replace(tzinfo=_dt.timezone.utc)
    return value


def rev_vintage(repo: str, rev: str) -> _dt.datetime | None:
    """Vintage of the hub at a rev, or None when that rev carries no hub."""
    if not blob_exists(repo, rev, HUB):
        return None
    return parse_vintage(read_blob(repo, rev, HUB))


def has_index_hub(repo: str) -> bool:
    return _git(repo, "cat-file", "-e", ":" + HUB, check=False).returncode == 0


def index_vintage(repo: str) -> _dt.datetime | None:
    """Vintage of the hub staged in the index, or None when it is not staged."""
    if not has_index_hub(repo):
        return None
    return parse_vintage(_git(repo, "show", ":" + HUB).stdout)


def published_vintage(repo: str) -> _dt.datetime | None:
    """The vintage a plain `git push HEAD` would publish: the index if the hub is
    staged there (index-only flows), otherwise HEAD."""
    staged = index_vintage(repo)
    if staged is not None:
        return staged
    return rev_vintage(repo, "HEAD")


def file_vintage(repo: str) -> _dt.datetime | None:
    """Vintage of the hub as it sits on disk, or None when it is absent."""
    path = os.path.join(repo, HUB)
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        return parse_vintage(fh.read())


def restore_family(repo: str, ref: str, amend: bool) -> list[str]:
    """Check out the family from `ref`; return the paths that actually changed."""
    changed: list[str] = []
    for path in HUB_FAMILY:
        if not blob_exists(repo, ref, path):
            continue
        head_sha = _git(repo, "rev-parse", "HEAD:" + path, check=False).stdout.strip()
        ref_sha = _git(repo, "rev-parse", "%s:%s" % (ref, path), check=False).stdout.strip()
        index_sha = _git(repo, "rev-parse", ":" + path, check=False).stdout.strip()
        if ref_sha and ref_sha == head_sha and ref_sha == index_sha:
            continue
        _git(repo, "checkout", ref, "--", path)
        changed.append(path)
    if changed and amend:
        _git(repo, "commit", "--amend", "--no-edit", "--allow-empty")
    return changed


def run(repo: str, ref: str, apply: bool, amend: bool) -> int:
    if not blob_exists(repo, "HEAD", HUB) and not has_index_hub(repo):
        print("hub-vintage-guard: HEAD carries no %s - nothing to guard" % HUB)
        return 0
    if not blob_exists(repo, ref, HUB):
        print("hub-vintage-guard: %s carries no %s - nothing to compare" % (ref, HUB))
        return 0
    try:
        local = published_vintage(repo)
        remote = rev_vintage(repo, ref)
    except Exception as exc:  # fail closed: a corrupt hub must not be published
        print("hub-vintage-guard: ERROR cannot read hub vintage: %s" % exc, file=sys.stderr)
        return 2
    if local is None or remote is None:
        print("hub-vintage-guard: no hub on one side (local=%r remote=%r) - nothing to guard" % (local, remote))
        return 0

    if local >= remote:
        print(
            "hub-vintage-guard: OK local hub %s >= %s %s"
            % (local.isoformat(), ref, remote.isoformat())
        )
        return 0

    print(
        "hub-vintage-guard: STALE local hub %s is older than %s %s"
        % (local.isoformat(), ref, remote.isoformat())
    )
    if not apply:
        print("hub-vintage-guard: --check only, tree untouched")
        return 0

    changed = restore_family(repo, ref, amend)
    if not changed:
        print("hub-vintage-guard: nothing left to restore")
        return 0
    print(
        "hub-vintage-guard: restored %d path(s) from %s%s: %s"
        % (len(changed), ref, "" if amend else " (index only)", ", ".join(changed))
    )
    return 0


def stale_paths(repo: str, ref: str) -> int:
    """Print the family paths whose on-disk copy is older than `ref`, one per line."""
    try:
        local = file_vintage(repo)
        remote = rev_vintage(repo, ref)
    except Exception as exc:
        print("hub-vintage-guard: ERROR cannot read hub vintage: %s" % exc, file=sys.stderr)
        return 2
    if local is None or remote is None or local >= remote:
        return 0
    for path in HUB_FAMILY:
        if os.path.exists(os.path.join(repo, path)):
            print(path)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Refuse to publish an older hub than the remote tip's.")
    parser.add_argument("--repo", default=".")
    parser.add_argument("--branch", default="main")
    parser.add_argument("--ref", default=None)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--no-amend", action="store_true")
    parser.add_argument("--stale-paths", action="store_true")
    args = parser.parse_args(argv)
    ref = args.ref or "origin/%s" % args.branch
    if args.stale_paths:
        return stale_paths(args.repo, ref)
    return run(args.repo, ref, apply=not args.check, amend=not args.no_amend)


if __name__ == "__main__":
    sys.exit(main())
