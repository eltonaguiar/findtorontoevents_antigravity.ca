"""Hash-chained JSONL append-only ledger (stdlib only).

The chain detects edits, insertions and middle deletions. It cannot by itself
detect truncation of the tail, so `anchor_head()` / `verify_anchor()` keep the
head hash and line count outside the ledger (commit the anchor file to git or
store it anywhere the writer does not control). Appends take an exclusive
`flock` and fsync, so concurrent writers cannot fork the chain.
"""

import fcntl
import hashlib
import json
import os
import shutil


def canonical_json(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def _read_lines(path):
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        return f.read().splitlines()


def _parse_line(line):
    """Return the record as a dict, or None for a blank/malformed line."""
    if not line.strip():
        return None
    try:
        record = json.loads(line)
    except (json.JSONDecodeError, ValueError):
        return None
    return record if isinstance(record, dict) else None


def _last_hash(path):
    for line in reversed(_read_lines(path)):
        record = _parse_line(line)
        if record is not None:
            return record.get("hash", "")
    return ""


def append_mark(path, mark):
    payload = {k: v for k, v in mark.items() if k not in ("prev_hash", "hash")}
    with open(path, "a", encoding="utf-8") as f:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        try:
            prev_hash = _last_hash(path)
            digest = hashlib.sha256(
                (prev_hash + canonical_json(payload)).encode()).hexdigest()
            line = json.dumps({**payload, "prev_hash": prev_hash, "hash": digest},
                              sort_keys=True, separators=(",", ":"))
            f.write(line + "\n")
            f.flush()
            os.fsync(f.fileno())
        finally:
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)


def read_marks(path):
    """Valid marks only; blank or malformed lines are skipped."""
    marks = []
    for line in _read_lines(path):
        record = _parse_line(line)
        if record is not None:
            marks.append(record)
    return marks


def verify_chain(path):
    """(ok, first_bad_index, reason). Never raises on malformed content."""
    if not os.path.exists(path):
        return (True, None, None)
    prev_hash = ""
    for i, line in enumerate(_read_lines(path)):
        if not line.strip():
            continue
        record = _parse_line(line)
        if record is None:
            return (False, i, "malformed JSON line")
        stored_hash = record.get("hash")
        stored_prev = record.get("prev_hash")
        if stored_prev != prev_hash:
            return (False, i, "prev_hash mismatch: expected %r, got %r" % (prev_hash, stored_prev))
        payload = {k: v for k, v in record.items() if k not in ("prev_hash", "hash")}
        expected = hashlib.sha256((prev_hash + canonical_json(payload)).encode()).hexdigest()
        if stored_hash != expected:
            return (False, i, "hash mismatch: expected %r, got %r" % (expected, stored_hash))
        prev_hash = stored_hash
    return (True, None, None)


def anchor_head(path, anchor_path):
    """Record the current head hash + mark count outside the ledger."""
    count = sum(1 for line in _read_lines(path) if line.strip())
    data = {"count": count, "head_hash": _last_hash(path)}
    tmp = anchor_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(json.dumps(data, sort_keys=True) + "\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, anchor_path)
    return data


def verify_anchor(path, anchor_path):
    """(ok, reason). Detects a truncated or rewritten tail that the chain misses."""
    if not os.path.exists(anchor_path):
        return (False, "no anchor file")
    with open(anchor_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    lines = [line for line in _read_lines(path) if line.strip()]
    count = int(data.get("count", 0))
    if count == 0:
        return (True, None)
    if len(lines) < count:
        return (False, "truncated: %d marks < anchored %d" % (len(lines), count))
    record = _parse_line(lines[count - 1])
    if record is None or record.get("hash") != data.get("head_hash"):
        return (False, "head hash changed at anchored index %d" % (count - 1))
    return (True, None)


if __name__ == "__main__":
    path = "/tmp/ledger_selfcheck.jsonl"
    if os.path.exists(path):
        os.remove(path)
    append_mark(path, {"coin": "BTC", "side": "BUY", "price": 115500})
    append_mark(path, {"coin": "ETH", "side": "SELL", "price": 4350})
    append_mark(path, {"coin": "SOL", "side": "BUY", "price": 236})
    ok, idx, reason = verify_chain(path)
    print("initial:", ok, idx, reason)

    edit_path = "/tmp/ledger_edit.jsonl"
    shutil.copyfile(path, edit_path)
    marks = read_marks(edit_path)
    marks[1]["price"] = 9999
    with open(edit_path, "w", encoding="utf-8") as f:
        for m in marks:
            f.write(json.dumps(m, sort_keys=True, separators=(",", ":")) + "\n")
    ok, idx, reason = verify_chain(edit_path)
    print("edited:", ok, idx, reason)

    del_path = "/tmp/ledger_delete.jsonl"
    shutil.copyfile(path, del_path)
    lines = _read_lines(del_path)
    del lines[1]
    with open(del_path, "w", encoding="utf-8") as f:
        for line in lines:
            f.write(line + "\n")
    ok, idx, reason = verify_chain(del_path)
    print("deleted:", ok, idx, reason)

    anchor = "/tmp/ledger_anchor.json"
    anchor_head(path, anchor)
    trunc_path = "/tmp/ledger_trunc.jsonl"
    shutil.copyfile(path, trunc_path)
    lines = _read_lines(trunc_path)
    del lines[-1]
    with open(trunc_path, "w", encoding="utf-8") as f:
        for line in lines:
            f.write(line + "\n")
    print("truncated chain:", verify_chain(trunc_path))
    print("truncated anchor:", verify_anchor(trunc_path, anchor))
