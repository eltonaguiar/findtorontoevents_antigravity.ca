#!/usr/bin/env python3
"""Record what was deployed where, in git, so a live page can be attributed.

The /audit payload is published to three targets (findtorontoevents.ca over FTP,
torontoevent.net, and GitHub Pages) and nothing in the repo said which one was
updated by which run, from which commit, with which bytes. A live page could not be
attributed to a run, a commit or a payload hash.

This writes docs/audit_deploy.json: one record per deploy, newest last, capped at
KEEP records. Each record carries the payload identity (generated_at, sha256, bytes),
the run identity (GITHUB_RUN_ID, GITHUB_SHA, actor, workflow) when present, and the
generated_at observed on each surface after the deploy.

Usage:
    python tools/record_audit_deploy.py --payload audit_dashboard/data/dashboard_data.json
    python tools/record_audit_deploy.py --payload ... --no-fetch     # offline
    python tools/record_audit_deploy.py --payload ... --url https://host/audit/data/dashboard_data.json

Exit codes: 0 recorded, 2 usage/read error. A surface that cannot be read is
recorded as null with the error, never omitted - an unattributed surface is the thing
this file exists to expose.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request

SURFACES = (
    "https://findtorontoevents.ca/audit/data/dashboard_data.json",
    "https://torontoevent.net/audit/data/dashboard_data.json",
    "https://eltonaguiar.github.io/findtorontoevents_antigravity.ca/audit/data/dashboard_data.json",
)
GEN_RE = re.compile(r'"generated_at"\s*:\s*"([^"]+)"')
HEAD_BYTES = 256 * 1024
KEEP = 50


def payload_identity(path: str) -> dict:
    raw = open(path, "rb").read()
    head = raw[:HEAD_BYTES].decode("utf-8", "replace")
    m = GEN_RE.search(head)
    return {"path": path, "bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "generated_at": m.group(1) if m else None}


def probe(url: str, timeout: int = 30) -> dict:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "audit-deploy-ledger/1"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            head = resp.read(HEAD_BYTES).decode("utf-8", "replace")
        m = GEN_RE.search(head)
        return {"url": url, "generated_at": m.group(1) if m else None, "error": None}
    except Exception as exc:  # noqa: BLE001 - any failure is recorded, not hidden
        return {"url": url, "generated_at": None, "error": str(exc)[:200]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--payload", required=True)
    ap.add_argument("--out", default="docs/audit_deploy.json")
    ap.add_argument("--url", action="append", default=None, help="surface to probe; repeatable")
    ap.add_argument("--no-fetch", action="store_true", help="skip probing (offline/seed)")
    ap.add_argument("--timeout", type=int, default=30)
    a = ap.parse_args(argv)

    if not os.path.exists(a.payload):
        print(f"FAILED: {a.payload} not found", file=sys.stderr)
        return 2
    ident = payload_identity(a.payload)
    # A 0-byte or stamp-less payload would record sha256-of-nothing as if it were a
    # deploy. That is worse than no record: it attributes a live page to a payload
    # that never existed. Refuse instead of writing.
    if ident["bytes"] == 0:
        print(f"FAILED: {a.payload} is 0 bytes - not recording an empty payload",
              file=sys.stderr)
        return 2
    if not ident["generated_at"]:
        print(f"FAILED: no top-level generated_at in the first {HEAD_BYTES} bytes of "
              f"{a.payload} - refusing to record an unidentifiable payload", file=sys.stderr)
        return 2
    urls = a.url or list(SURFACES)
    surfaces = ([] if a.no_fetch
                else [probe(u, a.timeout) for u in urls])

    record = {
        "recorded_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "run": {"id": os.environ.get("GITHUB_RUN_ID"),
                "sha": os.environ.get("GITHUB_SHA"),
                "run_number": os.environ.get("GITHUB_RUN_NUMBER"),
                "actor": os.environ.get("GITHUB_ACTOR"),
                "workflow": os.environ.get("GITHUB_WORKFLOW")},
        "payload": ident,
        "surfaces": surfaces,
    }

    data = {"schema": "audit-deploy-ledger/v1",
            "note": "One record per /audit deploy. Attribute a live page by matching its "
                    "generated_at against a record's payload.generated_at, then read the run "
                    "and payload sha256 from that record. A surface with generated_at null "
                    "either could not be read (error set) or was not probed.",
            "records": []}
    if os.path.exists(a.out):
        try:
            data = json.load(open(a.out, encoding="utf-8"))
        except Exception:  # noqa: BLE001 - a corrupt ledger must not silence the record
            print(f"[warn] {a.out} was unreadable; starting a new ledger", file=sys.stderr)
    data.setdefault("records", []).append(record)
    data["records"] = data["records"][-KEEP:]
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
        fh.write("\n")

    print(f"audit-deploy-ledger: recorded payload {ident['sha256'][:12]} "
          f"({ident['bytes']} bytes, generated_at {ident['generated_at']}) in {a.out}")
    for s in surfaces:
        state = s["generated_at"] or f"UNREADABLE ({s['error']})"
        print(f"  {s['url']}: {state}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
