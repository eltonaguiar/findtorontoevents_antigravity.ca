"""Hash-chained JSONL append-only ledger (stdlib only)."""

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


def _last_hash(path):
    lines = _read_lines(path)
    if not lines:
        return ""
    return json.loads(lines[-1]).get("hash", "")


def append_mark(path, mark):
    payload = {k: v for k, v in mark.items() if k not in ("prev_hash", "hash")}
    prev_hash = _last_hash(path)
    digest = hashlib.sha256((prev_hash + canonical_json(payload)).encode()).hexdigest()
    line = json.dumps({**payload, "prev_hash": prev_hash, "hash": digest},
                      sort_keys=True, separators=(",", ":"))
    with open(path, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def read_marks(path):
    if not os.path.exists(path):
        return []
    marks = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                marks.append(json.loads(line))
    return marks


def verify_chain(path):
    if not os.path.exists(path):
        return (True, None, None)
    lines = _read_lines(path)
    prev_hash = ""
    for i, line in enumerate(lines):
        if not line:
            continue
        record = json.loads(line)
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
