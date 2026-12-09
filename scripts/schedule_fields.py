#!/usr/bin/env python3
"""Resolve the cron that triggered a workflow into parsed fields.

``github.event.schedule`` is the *raw cron string* that fired. Guards used to
compare that string (`github.event.schedule == '0 14 * * 0'`), so the moment a
cron was shifted off minute 0 the guard stopped matching and the branch silently
never ran again - six production workflows shipped that defect.

This is the CLI wrapper: the parser itself lives in ``scripts/gha_cron.py``, the
repo's single cron parser (see its docstring: "Do NOT fork this logic"). Guards
branch on the parsed fields via ``.github/workflows/_schedule-fields.yml``.

Usage:
    python3 scripts/schedule_fields.py --schedule '20 14 * * 0'
    python3 scripts/schedule_fields.py --schedule '20 14 * * 0' --github-output "$GITHUB_OUTPUT"
    python3 scripts/schedule_fields.py --schedule '20 14 * * 0' --json

A workflow_dispatch run has no ``github.event.schedule``; every field then
resolves to ``*`` so a guard testing an explicit hour/day ("is this the Sunday
run?") stays false, while guards that allow manual runs keep working.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gha_cron import parse_fields  # noqa: E402

# Kept as an alias because the tests and the resolver both speak of "parsing the
# schedule"; there is one implementation, in gha_cron.
parse_cron = parse_fields


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Resolve github.event.schedule into fields")
    ap.add_argument("--schedule", default="", help="value of github.event.schedule")
    ap.add_argument("--github-output", help="append KEY=VALUE lines to this file")
    ap.add_argument("--json", action="store_true", help="print JSON instead of KEY=VALUE")
    args = ap.parse_args(argv)

    fields = parse_fields(args.schedule)
    if args.json:
        print(json.dumps(fields, indent=2, sort_keys=True))
    else:
        for key, value in fields.items():
            print(f"{key}={value}")
    if args.github_output:
        with open(args.github_output, "a", encoding="utf-8") as fh:
            for key, value in fields.items():
                fh.write(f"{key}={value}\n")
    # The decision belongs on the run page, not only in the audit's diff.
    print(
        f"schedule={args.schedule!r} -> slot={fields['slot']} "
        f"(sunday={fields['is_sunday']}, weekday={fields['is_weekday']}, valid={fields['valid']})",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
