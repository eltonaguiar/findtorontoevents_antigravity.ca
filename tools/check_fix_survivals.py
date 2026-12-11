#!/usr/bin/env python3
"""Fail when a validated fix has silently disappeared from the tree.

This repo loses fixes: a `git add -A`, a `-X theirs` merge, or a hand-edit can drop a line
that another agent changed hours earlier, and nothing notices because the workflow that
carried the fix is still green. (The same failure mode is recorded in AGENTS.md as the
"silent file revert" hazard.)

Each entry in the manifest names a fix that was merged with a validating run id, the file it
lives in, a string that MUST still be present, and optionally a string that must be ABSENT
(the defect it removed). The check is deliberately textual: it does not re-review the fix, it
only asserts the tree still contains the change someone proved.

Usage:
  python tools/check_fix_survivals.py                 # exit 1 if any fix is missing
  python tools/check_fix_survivals.py --list          # show the manifest
  python tools/check_fix_survivals.py --self-test     # prove it detects a reverted fix
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_MANIFEST = os.path.join(os.path.dirname(HERE), "fixes", "survival_manifest.json")


def check(root, manifest_path):
    with open(manifest_path, encoding="utf-8") as fh:
        data = json.load(fh)
    results = []
    for entry in data.get("fixes", []):
        path = os.path.join(root, entry["path"])
        status, detail = "ok", ""
        if not os.path.exists(path):
            status, detail = "missing-file", entry["path"]
        else:
            with open(path, encoding="utf-8", errors="replace") as fh:
                body = fh.read()
            gone = [s for s in entry.get("must_contain", []) if s not in body]
            back = [s for s in entry.get("must_not_contain", []) if s in body]
            if gone:
                status, detail = "lost", f"missing {gone}"
            elif back:
                status, detail = "regressed", f"defect string returned: {back}"
        results.append((entry["id"], status, detail, entry.get("validated_run")))
    return results


def self_test():
    """A reverted fix must be caught; an intact one must pass. Fixtures only."""
    import tempfile
    root = tempfile.mkdtemp()
    os.makedirs(os.path.join(root, "w"), exist_ok=True)
    with open(os.path.join(root, "w", "good.yml"), "w", encoding="utf-8") as fh:
        fh.write("run: |\n  pushed=1\n  exit 1\n")
    with open(os.path.join(root, "w", "bad.yml"), "w", encoding="utf-8") as fh:
        fh.write("run: |\n  bash push.sh && break\n")          # the fix was reverted here
    with open(os.path.join(root, "w", "regressed.yml"), "w", encoding="utf-8") as fh:
        fh.write("run: |\n  new_line_kept\n  python t.py || echo 'no picks'\n")
    manifest = {
        "fixes": [
            {"id": "intact",    "path": "w/good.yml",      "must_contain": ["pushed=1"]},
            {"id": "reverted",  "path": "w/bad.yml",       "must_contain": ["pushed=1"]},
            {"id": "came-back", "path": "w/regressed.yml", "must_contain": ["new_line_kept"],
             "must_not_contain": ["|| echo 'no picks'"]},
            {"id": "deleted",   "path": "w/gone.yml",      "must_contain": ["x"]},
        ]
    }
    mp = os.path.join(root, "manifest.json")
    with open(mp, "w", encoding="utf-8") as fh:
        json.dump(manifest, fh)
    res = {r[0]: r[1] for r in check(root, mp)}
    want = {"intact": "ok", "reverted": "lost", "came-back": "regressed", "deleted": "missing-file"}
    problems = [f"{k}: expected {v}, got {res.get(k)}" for k, v in want.items() if res.get(k) != v]
    if problems:
        for p in problems:
            print(f"::error::self-test: {p}")
        return 1
    print("self-test OK: intact passes; reverted, regressed and deleted are all caught")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.path.dirname(HERE))
    ap.add_argument("--manifest", default=DEFAULT_MANIFEST)
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if not os.path.exists(a.manifest):
        print(f"::error::manifest not found: {a.manifest}")
        return 2
    if a.list:
        with open(a.manifest, encoding="utf-8") as fh:
            for e in json.load(fh).get("fixes", []):
                print(f"  {e['id']:<34} {e['path']}  run={e.get('validated_run')}")
        return 0
    results = check(a.root, a.manifest)
    bad = [r for r in results if r[1] != "ok"]
    for fid, status, detail, run in results:
        mark = "ok  " if status == "ok" else "FAIL"
        print(f"  {mark} {fid:<34} {status:<13} {detail[:90]}")
    if bad:
        for fid, status, detail, run in bad:
            print(f"::error title=fix survival::{fid} is {status} ({detail}) - it was merged with validating run "
                  f"{run}; re-apply it or record why it was intentionally removed")
        return 1
    print(f"all {len(results)} validated fixes are still in the tree")
    return 0


if __name__ == "__main__":
    sys.exit(main())
