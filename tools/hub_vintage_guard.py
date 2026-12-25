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


def _parse_iso_string(s: str) -> _dt.datetime | None:
    """Parse an ISO timestamp string to an aware datetime, or None if invalid."""
    try:
        text = s.strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        value = _dt.datetime.fromisoformat(text)
        if value.tzinfo is None:
            value = value.replace(tzinfo=_dt.timezone.utc)
        return value
    except Exception:
        return None


# Freshness marker keys, in priority order. A file is dated by the first key it
# carries: generated_at, then as_of, then run_ts, then the latest last_checked
# (row-level files such as active_picks.json stamp each row, not the root).
MARKER_KEYS = ("generated_at", "as_of", "run_ts", "last_checked")


# Row-identity keys for list-of-objects publishers (active_picks.json). A
# whole-file publisher replaces every row, so staleness is visible in WHICH rows
# it carries even when both copies agree on their newest stamp.
ROW_ID_KEYS = ("id", "pick_id", "signal_id", "trade_id", "row_key")
ROW_COMPOSITE_KEYS = ("ticker", "date")


def _row_keys(raw: str):
    """{row identity: that row's newest marker}, or None without a usable key."""
    try:
        data = json.loads(raw)
    except Exception:
        return None
    if not isinstance(data, list) or not data:
        return None
    rows = [r for r in data if isinstance(r, dict)]
    if len(rows) != len(data):
        return None

    def _ident(row):
        for k in ROW_ID_KEYS:
            if k in row:
                return "%s" % row[k]
        if all(k in row for k in ROW_COMPOSITE_KEYS):
            return "|".join("%s" % row[k] for k in ROW_COMPOSITE_KEYS)
        return None

    out = {}
    for row in rows:
        ident = _ident(row)
        if ident is None:
            return None
        stamp = None
        for k in MARKER_KEYS:
            v = row.get(k)
            dt = _parse_iso_string(v) if isinstance(v, str) else None
            if dt is not None and (stamp is None or dt > stamp):
                stamp = dt
        if ident not in out or (stamp is not None and (out[ident] is None or stamp > out[ident])):
            out[ident] = stamp
    return out


def row_set_reversion(local_raw: str, remote_raw: str):
    """(rows the working copy DROPS that `ref` still holds,
        rows the working copy RESURRECTS that `ref` deleted, with an older marker)

    Both are the signature of a stale whole-file overlay. Measured 2026-12-24:
    copy-trader commit 51f8bef9671c resurrected 26 deleted
    atr_percentile_gate_scanner rows (last_checked 19:03:36Z) and dropped 19
    rows another producer had just added, while both copies agreed on the
    newest last_checked - so a marker-max comparison alone passed the reversion.

    None when either side carries no row identity to compare.
    """
    local = _row_keys(local_raw)
    remote = _row_keys(remote_raw)
    if local is None or remote is None:
        return None
    newest = max((v for v in remote.values() if v is not None), default=None)
    if newest is None:
        return None
    dropped = len(set(remote) - set(local))
    resurrected = sum(
        1 for ident in set(local) - set(remote)
        if local[ident] is not None and local[ident] < newest
    )
    return (dropped, resurrected)



def _json_marker_max(raw: str) -> _dt.datetime | None:
    """Freshness marker of a JSON document, or None when it carries none."""
    try:
        data = json.loads(raw)
    except Exception:
        return None

    found = {key: [] for key in MARKER_KEYS}

    def _scan(obj):
        if isinstance(obj, dict):
            for k, v in obj.items():
                if k in found and isinstance(v, str):
                    dt = _parse_iso_string(v)
                    if dt is not None:
                        found[k].append(dt)
                _scan(v)
        elif isinstance(obj, list):
            for item in obj:
                _scan(item)

    _scan(data)
    for key in MARKER_KEYS:
        if found[key]:
            return max(found[key])
    return None


def _json_vintage(repo: str, path: str) -> _dt.datetime | None:
    """Latest freshness marker of the file on disk, or None when absent/none."""
    full = os.path.join(repo, path)
    if not os.path.exists(full):
        return None
    try:
        with open(full, "r", encoding="utf-8", errors="replace") as f:
            return _json_marker_max(f.read())
    except Exception:
        return None


def ref_json_vintage(repo: str, ref: str, path: str) -> _dt.datetime | None:
    """Latest freshness marker of the file at `ref`, or None when it carries none."""
    if not blob_exists(repo, ref, path):
        return None
    return _json_marker_max(read_blob(repo, ref, path))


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


def stale_json_paths(repo: str, ref: str, candidates: list[str]) -> list[str]:
    """Caller-supplied whole-file JSON publishers whose on-disk copy carries a
    freshness marker older than `ref`'s blob of the SAME path.

    Files without a marker, absent at `ref`, or not older than it are left
    alone: they are what the caller intends to publish.
    """
    stale: list[str] = []
    for p in candidates:
        p = p.strip()
        if not p or not p.lower().endswith(".json"):
            continue
        local_dt = _json_vintage(repo, p)
        if local_dt is None:
            continue
        remote_dt = ref_json_vintage(repo, ref, p)
        if remote_dt is None:
            continue
        if local_dt < remote_dt:
            stale.append(p)
            print(
                "hub-vintage-guard: skip %s: working copy vintage %s is older than %s blob vintage %s"
                % (p, local_dt.isoformat(), ref, remote_dt.isoformat()),
                file=sys.stderr,
            )
            continue
        # Same-or-newer stamp is not enough: a stale working tree can carry a
        # NEWER marker while still reverting rows another producer owns.
        verdict = _row_set_stale(repo, ref, p)
        if verdict is not None:
            dropped, resurrected = verdict
            stale.append(p)
            print(
                "hub-vintage-guard: skip %s: working copy drops %d row(s) %s still holds and resurrects %d row(s) it deleted"
                % (p, dropped, ref, resurrected),
                file=sys.stderr,
            )
    return stale


def _row_set_stale(repo: str, ref: str, path: str):
    """Row-set verdict for one path, or None when it cannot be judged."""
    full = os.path.join(repo, path)
    if not os.path.exists(full):
        return None
    try:
        with open(full, "r", encoding="utf-8", errors="replace") as f:
            local_raw = f.read()
    except Exception:
        return None
    try:
        remote_raw = read_blob(repo, ref, path)
    except Exception:
        return None
    verdict = row_set_reversion(local_raw, remote_raw)
    if verdict is None or verdict == (0, 0):
        return None
    return verdict


def stale_paths(repo: str, ref: str, extra_candidates: list[str] | None = None) -> int:
    """Print the family paths whose on-disk copy is older than `ref`, one per line."""
    try:
        local = file_vintage(repo)
        remote = rev_vintage(repo, ref)
    except Exception as exc:
        print("hub-vintage-guard: ERROR cannot read hub vintage: %s" % exc, file=sys.stderr)
        return 2
    already = set()
    # Hub family is stale when the disk copy predates the reference.
    hub_stale = local is not None and remote is not None and local < remote
    if hub_stale:
        for path in HUB_FAMILY:
            if os.path.exists(os.path.join(repo, path)):
                print(path)
                already.add(path)
    # Caller-supplied whole-file publishers (CLI --json-file, or the
    # HUB_VINTAGE_GUARD_JSON_FILES comma list): keep origin's copy when the
    # disk copy's freshness marker (generated_at / as_of / run_ts /
    # last_checked) predates the reference's blob of the same path.
    candidates = list(extra_candidates or [])
    extra = os.environ.get("HUB_VINTAGE_GUARD_JSON_FILES", "")
    if extra:
        candidates.extend(extra.split(","))
    seen = set(already)
    for p in stale_json_paths(repo, ref, candidates):
        if p not in seen:
            seen.add(p)
            print(p)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Refuse to publish an older hub than the remote tip's.")
    parser.add_argument("--repo", default=".")
    parser.add_argument("--branch", default="main")
    parser.add_argument("--ref", default=None)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--no-amend", action="store_true")
    parser.add_argument("--stale-paths", action="store_true")
    parser.add_argument(
        "--json-file", action="append", default=[], metavar="PATH",
        help="caller-supplied JSON file to check for staleness against --ref (repeatable)",
    )
    args = parser.parse_args(argv)
    ref = args.ref or "origin/%s" % args.branch
    if args.stale_paths:
        return stale_paths(args.repo, ref, args.json_file)
    return run(args.repo, ref, apply=not args.check, amend=not args.no_amend)


if __name__ == "__main__":
    sys.exit(main())
