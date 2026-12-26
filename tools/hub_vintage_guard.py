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
from pathlib import Path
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
# Text fields that make a row identifiable when it has no id.
ROW_COMPOSITE_TEXT_KEYS = ("source_system", "strategy", "symbol", "ticker", "date")

# Row-level freshness stamps, newest wins. `last_checked` is the guard's own
# marker; created_at/discovered_at/timestamp/entry_time are the lifecycle
# stamps read by alpha_engine/prune_active_picks.is_expired. A row carrying
# only created_at/timestamp is still dated (previously it got None).
ROW_STAMP_KEYS = ("last_checked", "created_at", "discovered_at", "timestamp", "entry_time")

# The guard lives in tools/; the identity convention and the pruner live in
# alpha_engine/. Resolve the repo root from this file so both are importable
# under `python tools/...` and when the guard is copied into a test repo.
_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))
try:
    from alpha_engine.prune_active_picks import is_expired as _prune_is_expired
except Exception:  # pragma: no cover - isolated checkout without alpha_engine
    _prune_is_expired = None
try:
    from alpha_engine.active_picks_store import pick_identity as _pick_identity
except Exception:  # pragma: no cover - isolated checkout without alpha_engine
    _pick_identity = None


def _row_identity(row):
    """Stable identity tuple for one row, or None when the row identifies nothing.

    Uses the repo's identity convention (alpha_engine/active_picks_store.py
    pick_identity): an explicit id wins; otherwise the composite
    source_system|strategy|symbol|direction|price. ``ticker``/``date`` are
    appended so non-pick list publishers (which carry those instead of symbol)
    are covered too. A present-but-null or empty id is ignored - it used to
    collapse every such row into the identity "None". A row with no id and no
    composite field at all is skipped by the caller rather than abandoning the
    whole file.
    """
    if not isinstance(row, dict):
        return None
    ticker = str(row.get("ticker") or "").strip().upper()
    date = str(row.get("date") or "").strip()
    for k in ROW_ID_KEYS:
        v = row.get(k)
        if v is not None and str(v).strip() != "":
            return ("id", k, str(v), ticker, date)
    has_composite = any(
        row.get(k) is not None and str(row.get(k)).strip() != ""
        for k in ROW_COMPOSITE_TEXT_KEYS
    )
    if not has_composite:
        return None
    if _pick_identity is not None:
        return tuple(_pick_identity(row)) + (ticker, date)
    raw_dir = str(row.get("direction") or row.get("signal_type") or "LONG").upper()
    direction = "SHORT" if raw_dir in ("SHORT", "SELL") else "LONG"
    price = 0.0
    for field in ("entry_price", "entry", "price"):
        try:
            value = float(row.get(field))
        except (TypeError, ValueError):
            continue
        if value:
            price = round(value, 8)
            break
    return (
        "composite",
        str(row.get("source_system") or "").strip().lower(),
        str(row.get("strategy") or "").strip().lower(),
        str(row.get("symbol") or "").strip().upper(),
        direction,
        price,
        ticker,
        date,
    )


def _row_stamp(row) -> _dt.datetime | None:
    """Newest row-level freshness stamp, or None when the row carries none."""
    stamp = None
    for k in ROW_STAMP_KEYS:
        v = row.get(k)
        dt = _parse_iso_string(v) if isinstance(v, str) else None
        if dt is not None and (stamp is None or dt > stamp):
            stamp = dt
    return stamp


def _row_stamps(row) -> dict:
    """{stamp field: parsed datetime} for the stamp fields this row carries."""
    out = {}
    for k in ROW_STAMP_KEYS:
        v = row.get(k)
        dt = _parse_iso_string(v) if isinstance(v, str) else None
        if dt is not None:
            out[k] = dt
    return out


def _newest_by_field(rows) -> dict:
    """{stamp field: newest value carried by `rows` for that field}."""
    horizon = {}
    for row in rows:
        for k, dt in _row_stamps(row).items():
            if k not in horizon or dt > horizon[k]:
                horizon[k] = dt
    return horizon


def _row_is_superseded(row, added_horizon, local_horizon) -> bool:
    """True when the local copy added rows and the dropped row is no newer than
    them in every stamp field it carries.

    A rolling publisher (bybit_picks, coinglass_picks, momentum_picks) replaces
    its whole batch with a newer one: the rows it drops are older than the rows
    it added, so they are superseded, not lost. A stale overlay drops rows it
    never saw, which are newer than what it carries - the incident 51f8bef9671c
    dropped rows stamped 21:19Z while the newest row it added was 19:03Z.
    Requiring the added rows to dominate the dropped one is what separates the
    two; a drop with no added rows, or whose dropped row is newer than anything
    added, still counts. A row with no stamp cannot be proven superseded.
    """
    if not added_horizon:
        return False
    stamps = _row_stamps(row)
    if not stamps:
        return False
    for k, dt in stamps.items():
        ref = added_horizon.get(k)
        if ref is None:
            ref = local_horizon.get(k)
        if ref is None or dt > ref:
            return False
    return True


def _index_rows(raw: str):
    """{row identity: row}, or None when the document is not a list of objects.

    Rows with no identity are skipped individually; a file is only unjudgeable
    when it is not a list of objects or not one row can be identified.
    """
    try:
        data = json.loads(raw)
    except Exception:
        return None
    if not isinstance(data, list) or not data:
        return None
    rows = [r for r in data if isinstance(r, dict)]
    if len(rows) != len(data):
        return None
    out = {}
    for row in rows:
        ident = _row_identity(row)
        if ident is None:
            continue
        prev = out.get(ident)
        if prev is None:
            out[ident] = row
            continue
        prev_stamp = _row_stamp(prev)
        stamp = _row_stamp(row)
        if stamp is not None and (prev_stamp is None or stamp > prev_stamp):
            out[ident] = row
    return out or None


def _row_keys(raw: str):
    """{row identity: that row's newest stamp}, or None without a usable row."""
    indexed = _index_rows(raw)
    if indexed is None:
        return None
    return {ident: _row_stamp(row) for ident, row in indexed.items()}


def row_is_expired(row, now: _dt.datetime) -> bool:
    """True when alpha_engine/prune_active_picks.is_expired would expire this row.

    The pruner is the single source of truth ("Expiry, not erasure",
    active_picks_store.merge_write prune_expired=True). When that module is
    absent (an isolated checkout with no alpha_engine) nothing is treated as
    expired, which can only make the guard more cautious, never let a revert through.
    """
    if _prune_is_expired is None or not isinstance(row, dict):
        return False
    try:
        return bool(_prune_is_expired(row, now))
    except Exception:
        return False


def _row_set_counts(local_raw: str, remote_raw: str, now: _dt.datetime | None = None):
    """(dropped, resurrected) between the working copy and `ref`, or None.

    Shared by both public modes: --stale-paths refuses a copy that DROPS live
    rows, the push path (run) refuses one that RESURRECTS deleted rows.
    """
    local_rows = _index_rows(local_raw)
    remote_rows = _index_rows(remote_raw)
    if local_rows is None or remote_rows is None:
        return None
    remote_newest = max(
        (s for s in (_row_stamp(r) for r in remote_rows.values()) if s is not None),
        default=None,
    )
    if remote_newest is None:
        return None
    when = now if now is not None else _dt.datetime.now(_dt.timezone.utc)
    added_rows = [row for ident, row in local_rows.items() if ident not in remote_rows]
    added_horizon = _newest_by_field(added_rows)
    local_horizon = _newest_by_field(local_rows.values())
    dropped = sum(
        1
        for ident, row in remote_rows.items()
        if ident not in local_rows
        and not row_is_expired(row, when)
        and not _row_is_superseded(row, added_horizon, local_horizon)
    )
    resurrected = sum(
        1
        for ident, row in local_rows.items()
        if ident not in remote_rows
        and _row_stamp(row) is not None
        and _row_stamp(row) < remote_newest
    )
    return (dropped, resurrected)


def row_set_reversion(local_raw: str, remote_raw: str, now: _dt.datetime | None = None):
    """(rows the working copy DROPS that `ref` still holds,
        rows the working copy RESURRECTS that `ref` deleted, with an older stamp)

    Both are the signature of a stale whole-file overlay. Measured 2026-12-24:
    copy-trader commit 51f8bef9671c resurrected 26 deleted
    atr_percentile_gate_scanner rows (last_checked 19:03:36Z) and dropped 19
    rows another producer had just added, while both copies agreed on the
    newest last_checked - so a marker-max comparison alone passed the reversion.

    Only rows that are still LIVE count as dropped: rows the pruner would expire
    (expires_at in the past, or past the asset-class hold window) are excluded,
    because pruning them is the house policy ("Expiry, not erasure",
    active_picks_store.merge_write prune_expired=True) and must not be refused.
    Rows superseded by strictly newer rows the local copy added are excluded too
    (see _row_is_superseded): that is a rolling publisher, not a reversion.

    None when the rows cannot be identified or nothing was lost.
    """
    counts = _row_set_counts(local_raw, remote_raw, now)
    if counts is None or counts[0] == 0:
        return None
    return counts


def row_set_reversion_for_push(local_raw: str, remote_raw: str, now: _dt.datetime | None = None):
    """(dropped, resurrected) when the copy RESURRECTS rows `ref` deleted.

    The push path sees every producer's write, so it cannot use the
    --stale-paths rule (refuse on dropped rows): a routine push drops rows all
    the time - the outcome resolver closes picks (measured 2026-12-26, commit
    769c6929ea4d: 71 -> 63 rows, 8 dropped, 0 resurrected) and the pruner
    archives expired ones. Bringing back a row `ref` deleted is never routine:
    measured 2026-12-24, copy-trader commit 51f8bef9671c resurrected 26
    atr_percentile_gate_scanner rows, and the ml-reviver merger re-added 8
    July-dated rows every 2h (#2823). So only a resurrection is refused here.
    """
    counts = _row_set_counts(local_raw, remote_raw, now)
    if counts is None or counts[1] == 0:
        return None
    return counts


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


def run(repo: str, ref: str, apply: bool, amend: bool, json_files: list[str] | None = None) -> int:
    """Hub vintage guard, then the row-set check for caller-named JSON files.

    `json_files` is what safe_push.sh passes (--json-file): whole-file publishers
    committed alongside the hub whose rows must not be reverted on a push.
    """
    rc = _run_hub(repo, ref, apply, amend)
    if rc != 0:
        return rc
    return _run_json_files(repo, ref, apply, amend, json_files or [])


def _run_hub(repo: str, ref: str, apply: bool, amend: bool) -> int:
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


def _json_file_verdict(repo: str, ref: str, path: str):
    """Push verdict for one caller-named JSON file, or None when it cannot be judged.

    Judges what the push would publish (HEAD's blob) against `ref`'s blob.
    """
    if path in HUB_FAMILY or not blob_exists(repo, ref, path):
        return None
    try:
        local_raw = read_blob(repo, "HEAD", path)
    except Exception:
        return None
    try:
        remote_raw = read_blob(repo, ref, path)
    except Exception:
        return None
    return row_set_reversion_for_push(local_raw, remote_raw)


def _run_json_files(
    repo: str, ref: str, apply: bool, amend: bool, json_files: list[str]
) -> int:
    """Restore caller-named whole-file JSON publishers that revert rows.

    Same rule as --stale-paths but for a push: refuse only a copy that
    RESURRECTS rows `ref` deleted (see row_set_reversion_for_push), because a
    push that only drops rows is a normal close/prune. A file that cannot be
    read or has no row identity is skipped, never failed: this is a last-line
    guard, not a validator.
    """
    candidates = [p for p in json_files if p]
    extra = os.environ.get("HUB_VINTAGE_GUARD_JSON_FILES", "")
    if extra:
        candidates.extend(extra.split(","))

    restored: list[str] = []
    for path in candidates:
        path = (path or "").strip()
        if not path or not path.lower().endswith(".json"):
            continue
        verdict = _json_file_verdict(repo, ref, path)
        if verdict is None:
            continue
        dropped, resurrected = verdict
        print(
            "hub-vintage-guard: %s reverts %s: drops %d row(s) it still holds and "
            "resurrects %d row(s) it deleted" % (path, ref, dropped, resurrected),
            file=sys.stderr,
        )
        if not apply:
            continue
        if _git(repo, "checkout", ref, "--", path, check=False).returncode != 0:
            print(
                "hub-vintage-guard: ERROR cannot restore %s from %s" % (path, ref),
                file=sys.stderr,
            )
            return 2
        restored.append(path)

    if restored:
        print(
            "hub-vintage-guard: restored %d JSON publisher(s) from %s%s: %s"
            % (len(restored), ref, "" if amend else " (index only)", ", ".join(restored))
        )
        if amend:
            _git(repo, "commit", "--amend", "--no-edit", "--allow-empty", check=False)
    return 0


def stale_json_paths(repo: str, ref: str, candidates: list[str]) -> list[str]:
    """Caller-supplied whole-file JSON publishers whose on-disk copy is older
    than, or reverts rows of, `ref`'s blob of the SAME path.

    Two independent tests, either one refuses the copy:
      * freshness marker: the disk copy's generated_at / as_of / run_ts /
        last_checked predates `ref`'s;
      * row set: the disk copy drops still-live rows `ref` holds (or resurrects
        rows `ref` deleted) - evaluated even when neither side carries a
        marker, so a file whose rows only carry created_at / timestamp is judged.
    A file that is not a list of objects with identities, or that only adds
    rows or prunes expired ones, is what the caller intends to publish.
    """
    stale: list[str] = []
    for p in candidates:
        p = p.strip()
        if not p or not p.lower().endswith(".json"):
            continue
        local_dt = _json_vintage(repo, p)
        remote_dt = ref_json_vintage(repo, ref, p)
        if local_dt is not None and remote_dt is not None and local_dt < remote_dt:
            stale.append(p)
            print(
                "hub-vintage-guard: skip %s: working copy vintage %s is older than %s blob vintage %s"
                % (p, local_dt.isoformat(), ref, remote_dt.isoformat()),
                file=sys.stderr,
            )
            continue
        # Same-or-newer stamp (or no marker at all) is not enough: a stale
        # working tree can carry a NEWER marker while still reverting rows
        # another producer owns.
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
        help=(
            "caller-supplied JSON file to check against --ref (repeatable): with "
            "--stale-paths, refuse a copy that drops live rows; in the default push "
            "mode, refuse a copy that resurrects rows --ref deleted"
        ),
    )
    args = parser.parse_args(argv)
    ref = args.ref or "origin/%s" % args.branch
    if args.stale_paths:
        return stale_paths(args.repo, ref, args.json_file)
    return run(args.repo, ref, apply=not args.check, amend=not args.no_amend, json_files=args.json_file)


if __name__ == "__main__":
    sys.exit(main())
