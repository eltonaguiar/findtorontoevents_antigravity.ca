#!/usr/bin/env python3
"""snapshot.py — freeze the three hub artefacts this study quotes.

The hub regenerates docs/strategy_hub/ every few minutes, so a report that
quotes live numbers cannot be reproduced an hour later. This copies the exact
files into research/bond_forex_challenge/snapshot/ and records sha256 + mtime +
generated_at in snapshot/MANIFEST.json. Everything downstream reads the
snapshot, never the live tree.

Usage:
  python3 snapshot.py            # create snapshot if absent
  python3 snapshot.py --force    # re-copy and rewrite the manifest
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import shutil

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
HUB = os.path.join(ROOT, "docs", "strategy_hub")
HERE = os.path.dirname(os.path.abspath(__file__))
SNAP = os.path.join(HERE, "snapshot")

FILES = ["trade_log.csv", "strategies_hub.json", "audit_summary.json"]


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def take(force=False):
    os.makedirs(SNAP, exist_ok=True)
    manifest = {"taken_at": dt.datetime.now(dt.timezone.utc).isoformat(),
                "files": {}}
    for name in FILES:
        src = os.path.join(HUB, name)
        dst = os.path.join(SNAP, name)
        if os.path.exists(dst) and not force:
            continue
        shutil.copyfile(src, dst)
    for name in FILES:
        dst = os.path.join(SNAP, name)
        manifest["files"][name] = {
            "sha256": sha(dst),
            "bytes": os.path.getsize(dst),
            "live_mtime": dt.datetime.fromtimestamp(
                os.path.getmtime(os.path.join(HUB, name)),
                dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "snapshot_mtime": dt.datetime.fromtimestamp(
                os.path.getmtime(dst), dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
    hub = json.load(open(os.path.join(SNAP, "strategies_hub.json")))
    aud = json.load(open(os.path.join(SNAP, "audit_summary.json")))
    manifest["hub_generated_at"] = hub.get("generated_at")
    manifest["audit_generated_at"] = aud.get("generated_at")
    manifest["hub_closed_trade_count"] = hub.get("closed_trade_count")
    with open(os.path.join(SNAP, "MANIFEST.json"), "w") as fh:
        json.dump(manifest, fh, indent=1)
    return manifest


def manifest():
    path = os.path.join(SNAP, "MANIFEST.json")
    if not os.path.exists(path):
        return take()
    return json.load(open(path))


def path(name):
    return os.path.join(SNAP, name)


if __name__ == "__main__":
    import sys
    m = take(force="--force" in sys.argv)
    print(json.dumps(m, indent=1))
