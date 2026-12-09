#!/usr/bin/env python3
"""A regen that never wrote the hub must not pass as a clean run.

Why this exists
---------------
tools/strategy_hub.py can exit non-zero BEFORE it writes any artifact. The
fail-closed class-benchmark gate does exactly that: a class panel that is not
loadable (ES=F / IWC were absent from the CI panel refresh) aborts the run. The
exploration workflow then compared HEAD's hub with itself - panel freshness
PASS, anchor gate PASS ("hub is canonical") - committed everything except the
hub, and reported success.

Measured on the live pipeline: the published hub stayed at
`generated_at = 2026-12-08T12:15:39Z` across the 18:20Z and 00:36Z scheduled
runs while each run printed `strategy_hub.py ... FAILED (exit 1)` and the jobs
concluded green. Two code fixes (multi-leg legs[], evidence.dsr_gate) sat
unpublished for that entire window and looked like a deploy lag.

The contract here is deliberately narrow: a hub that carries the SAME
`generated_at` as the previous revision was not regenerated. A real run always
restamps it (strategy_hub.py writes the timestamp at write time), so the check
cannot fire on an honest no-op.

Usage
-----
    python3 tools/check_hub_regenerated.py                       # working hub vs git:HEAD
    python3 tools/check_hub_regenerated.py --previous /tmp/hub.json
    python3 tools/check_hub_regenerated.py --hub docs/strategy_hub/strategies_hub.json

Exit codes: 0 = stamp advanced, 1 = stamp did not advance (regen did not run),
2 = cannot evaluate (missing hub, unreadable JSON, git unavailable).
PAPER ONLY. No orders, no capital.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_HUB = os.path.join(ROOT, "docs", "strategy_hub", "strategies_hub.json")
DEFAULT_PREVIOUS = "git:HEAD"


def _stamp(payload):
    for key in ("generated_at", "generated_utc", "vintage"):
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _parse(stamp):
    """ISO-8601 -> naive UTC datetime, or None when the string is not a timestamp."""
    s = stamp.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        parsed = dt.datetime.fromisoformat(s)
    except ValueError:
        return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(dt.timezone.utc).replace(tzinfo=None)
    return parsed


def load_payload(ref):
    """Return (payload, source_label) for a path or a ``git:<rev>:<path>`` ref."""
    if ref.startswith("git:"):
        spec = ref[4:]
        rev, _, path = spec.partition(":")
        if not path:
            path = "docs/strategy_hub/strategies_hub.json"
        try:
            proc = subprocess.run(["git", "show", "%s:%s" % (rev, path)],
                                  cwd=ROOT, capture_output=True, text=True)
        except OSError as exc:
            # A host where bare `git` is not runnable must read as CANNOT EVALUATE
            # (exit 2), never as a traceback: the caller decides what a missing
            # previous revision means.
            raise RuntimeError("git is not runnable here: %s" % exc)
        if proc.returncode != 0:
            raise RuntimeError("git show %s:%s failed: %s"
                               % (rev, path, proc.stderr.strip()[:200]))
        return json.loads(proc.stdout), "%s:%s" % (rev, path)
    with open(ref, encoding="utf-8") as fh:
        return json.load(fh), ref


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--hub", default=DEFAULT_HUB)
    ap.add_argument("--previous", default=DEFAULT_PREVIOUS,
                    help="previous revision: git:<rev>[:<path>] or a file path")
    ap.add_argument("--allow-unchanged", action="store_true",
                    help="report, but exit 0, when the stamp did not advance")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    try:
        current, cur_src = load_payload(args.hub)
    except (OSError, ValueError) as exc:
        print("CANNOT EVALUATE: current hub %s unreadable: %s" % (args.hub, exc))
        return 2
    try:
        previous, prev_src = load_payload(args.previous)
    except (OSError, ValueError, RuntimeError) as exc:
        print("CANNOT EVALUATE: previous hub %s unreadable: %s" % (args.previous, exc))
        return 2

    cur_stamp = _stamp(current)
    prev_stamp = _stamp(previous)
    if not cur_stamp or not prev_stamp:
        print("CANNOT EVALUATE: missing generated_at (current=%r previous=%r)"
              % (cur_stamp, prev_stamp))
        return 2

    cur_dt, prev_dt = _parse(cur_stamp), _parse(prev_stamp)
    advanced = (cur_dt > prev_dt) if (cur_dt and prev_dt) else (cur_stamp != prev_stamp)

    result = {
        "protocol": "hub-regenerated/v1",
        "current": {"source": cur_src, "generated_at": cur_stamp,
                    "rows": len(current.get("strategies") or [])},
        "previous": {"source": prev_src, "generated_at": prev_stamp,
                     "rows": len(previous.get("strategies") or [])},
        "advanced": advanced,
        "checked_at": dt.datetime.now(dt.timezone.utc).isoformat(),
    }
    if args.json:
        print(json.dumps(result, indent=1))
    else:
        print("hub regeneration: current %s (%s) vs previous %s (%s) -> %s"
              % (cur_stamp, cur_src, prev_stamp, prev_src,
                 "ADVANCED" if advanced else "NOT REGENERATED"))

    if advanced:
        return 0
    print("FAIL: strategies_hub.json still carries the previous run's generated_at - "
          "the regen step exited before writing it (read its FAILED line), so the "
          "freshness/anchor gates just compared HEAD's hub with itself and the "
          "published board did not move.")
    return 0 if args.allow_unchanged else 1


if __name__ == "__main__":
    sys.exit(main())
