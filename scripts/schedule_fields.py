#!/usr/bin/env python3
"""Parse the cron expression that triggered a workflow into its five fields.

Why this exists
---------------
`github.event.schedule` is the *raw cron string* that fired. Guards used to compare
that string (`github.event.schedule == '0 14 * * 0'`), so the moment someone shifted
the cron off minute 0 to dodge top-of-hour congestion the guard stopped matching and
the branch silently never ran again - six production workflows shipped that defect.

Downstream `if:` guards now compare the parsed fields (`dow == '0' && hour == '14'`),
which a minute shift cannot break. The parser is the single place that knows how a
cron string maps to fields, so the workflow, the reusable `_schedule-fields.yml`
resolver and the test all agree by construction.

Usage:
    python3 scripts/schedule_fields.py --schedule '20 14 * * 0'
    python3 scripts/schedule_fields.py --schedule '20 14 * * 0' --github-output "$GITHUB_OUTPUT"
    python3 scripts/schedule_fields.py --schedule '20 14 * * 0' --json

A workflow_dispatch run has no `github.event.schedule`; every field then resolves to
`*` so guards that test an explicit hour/day (e.g. "is this the Sunday run?") do not
fire by accident, while guards that explicitly allow manual runs keep working.
"""

from __future__ import annotations

import argparse
import json
import sys

FIELDS = ("minute", "hour", "dom", "month", "dow")


def _int_set(field: str, lo: int, hi: int) -> set[int]:
    """Expand a cron field (``*``, ``*/n``, ``a-b``, ``a-b/n``, ``a,b``) to values."""
    values: set[int] = set()
    for part in field.split(","):
        part = part.strip()
        if not part:
            continue
        step = 1
        if "/" in part:
            part, _, raw_step = part.partition("/")
            step = int(raw_step) if raw_step.isdigit() and int(raw_step) > 0 else 1
        if part in ("*", "?"):
            start, end = lo, hi
        elif "-" in part:
            raw_start, _, raw_end = part.partition("-")
            start, end = int(raw_start), int(raw_end)
        elif part.isdigit():
            start = end = int(part)
        else:
            continue
        if start > end:
            start, end = end, start
        values.update(range(start, end + 1, step))
    return values


def parse_cron(expr: str) -> dict[str, str]:
    """Return the five fields of ``expr`` verbatim, plus derived flags.

    The fields are kept as written (``*``, ``*/4``, ``1-5``) rather than expanded:
    a guard asks "which schedule fired", and the field pattern is what distinguishes
    the entries of a workflow whose crons overlap in clock time.
    """
    parts = (expr or "").split()
    fields = dict(zip(FIELDS, parts)) if len(parts) == 5 else {f: "*" for f in FIELDS}
    fields["valid"] = "true" if len(parts) == 5 else "false"
    days = _int_set(_normalise_dow(fields["dow"]), 0, 6) if fields["dow"] != "*" else set(range(7))
    fields["is_sunday"] = "true" if 0 in days else "false"
    fields["is_weekend"] = "true" if days & {0, 6} else "false"
    fields["is_weekday"] = "true" if days & {1, 2, 3, 4, 5} else "false"
    # Human-readable branch key for step summaries and logs, e.g. "dow=0/hour=14".
    fields["slot"] = f"dow={fields['dow']}/hour={fields['hour']}"
    return fields


def _normalise_dow(field: str) -> str:
    """Cron allows 7 for Sunday; fold it onto 0 so both spellings agree."""
    out = []
    for part in field.split(","):
        out.append("0" if part.strip() == "7" else part)
    return ",".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--schedule", default="", help="value of github.event.schedule")
    ap.add_argument("--github-output", help="append KEY=VALUE lines to this file")
    ap.add_argument("--json", action="store_true", help="print JSON instead of KEY=VALUE")
    args = ap.parse_args(argv)

    fields = parse_cron(args.schedule)
    if args.json:
        print(json.dumps(fields, indent=2, sort_keys=True))
    else:
        for key, value in fields.items():
            print(f"{key}={value}")
    if args.github_output:
        with open(args.github_output, "a", encoding="utf-8") as fh:
            for key, value in fields.items():
                fh.write(f"{key}={value}\n")
    # Surfacing the decision in the job summary is what makes a skipped branch
    # visible on the run page instead of only in the audit's dead-guard diff.
    print(
        f"schedule={args.schedule!r} -> slot={fields['slot']} "
        f"(sunday={fields['is_sunday']}, weekday={fields['is_weekday']}, valid={fields['valid']})",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
