#!/usr/bin/env python3
"""Turn off `cancel-in-progress: true` for every scheduled GitHub workflow.

Why: for a data pipeline, cancelling the in-flight predecessor is work loss.
The newer run starts, the older dies mid-write, and GitHub files it as
`cancelled` — the conclusion every triage treats as noise. Queuing is the
correct behaviour for a writer; cancelling is correct for a superseded CI run
on a push.

The rewrite is line-level and idempotent: it only touches the value of
`cancel-in-progress:` inside a file whose `on:` already declares `schedule`.
Formatting, indentation, YAML anchors and unrelated keys are untouched, so the
diff is one line per workflow instead of a whole-file reformat.

Usage:
    python3 tools/gha_queue_scheduled_runs.py --dry-run
    python3 tools/gha_queue_scheduled_runs.py           # rewrite in place
    python3 tools/gha_queue_scheduled_runs.py --verify   # re-parse, assert none left
"""

import argparse
import glob
import re
import sys

try:
    import yaml
except ImportError:  # pragma: no cover
    sys.exit("PyYAML required: python3 -m pip install pyyaml")

WORKFLOW_GLOB = ".github/workflows/*.yml"
CANCEL_RE = re.compile(
    r"^(?P<lead>\s*-?\s*cancel-in-progress:\s*)(?P<value>[\"']?true[\"']?)(?P<tail>\s*(?:#.*)?)$",
    re.IGNORECASE,
)
COMMENT = "  # 2026-12-10: was true — scheduled runs must queue, not cancel their predecessor."


def triggers(wf_path):
    """Return the set of trigger names declared under `on:`."""
    with open(wf_path, encoding="utf-8", errors="replace") as fh:
        doc = yaml.safe_load(fh) or {}
    on = doc.get("on", doc.get(True)) or {}  # PyYAML 1.1 reads bare `on` as True
    if isinstance(on, str):
        return {on}
    if isinstance(on, list):
        return set(on)
    if isinstance(on, dict):
        return set(on.keys())
    return set()


def rewrite(path):
    """Rewrite one file; return (occurrences_changed, still_true)."""
    with open(path, encoding="utf-8", errors="replace") as fh:
        lines = fh.readlines()

    changed = 0
    out = []
    for line in lines:
        m = CANCEL_RE.match(line.rstrip("\n").rstrip("\r"))
        if not m:
            out.append(line)
            continue
        cr = "\r" if line.endswith("\r\n") else ""
        had_comment = bool(m.group("tail").strip())
        new_line = f"{m.group('lead')}false"
        if had_comment:
            new_line += m.group("tail")
        elif changed == 0:
            new_line += COMMENT
        out.append(new_line + cr + "\n")
        changed += 1

    if changed:
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.writelines(out)
    return changed, sum(1 for ln in out if CANCEL_RE.match(ln.rstrip()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args()

    scheduled = []
    for path in sorted(glob.glob(WORKFLOW_GLOB)):
        try:
            if "schedule" in triggers(path):
                scheduled.append(path)
        except yaml.YAMLError as exc:
            print(f"PARSE_FAIL {path}: {exc}")

    if args.verify:
        offenders = []
        for path in scheduled:
            with open(path, encoding="utf-8", errors="replace") as fh:
                for i, line in enumerate(fh, 1):
                    m = CANCEL_RE.match(line.rstrip())
                    if m:
                        offenders.append(f"{path}:{i}")
        print(f"scheduled workflows: {len(scheduled)}")
        print(f"still cancel-in-progress: true -> {len(offenders)}")
        for o in offenders[:20]:
            print("  ", o)
        return 1 if offenders else 0

    total_files = total_lines = 0
    for path in scheduled:
        changed, remaining = rewrite(path) if not args.dry_run else (0, 0)
        if args.dry_run:
            with open(path, encoding="utf-8", errors="replace") as fh:
                changed = sum(1 for ln in fh if CANCEL_RE.match(ln.rstrip()))
        if changed:
            total_files += 1
            total_lines += changed
            print(f"{'WOULD CHANGE' if args.dry_run else 'CHANGED'} {path} ({changed})")

    print(f"\nscheduled workflows scanned: {len(scheduled)}")
    print(f"files {'to change' if args.dry_run else 'changed'}: {total_files}")
    print(f"lines {'to change' if args.dry_run else 'changed'}: {total_lines}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
