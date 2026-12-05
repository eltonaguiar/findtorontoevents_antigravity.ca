#!/usr/bin/env python3
"""Move every cron entry off minute 0, deterministically.

GitHub documents the top of the hour as the busiest scheduling window, where
scheduled runs are the most likely to be delayed or dropped. This repo had 22
workflows firing at minute 0, several of them hourly, so they all competed for
the same dispatch slot.

POLICY (2026-12-05): the sweep covers EVERY cron entry, daily and weekly pins
included — there is no minute-0 exemption. An earlier revision moved only crons
that fire hourly or faster (`--high-frequency`), on the argument that a daily pin
"has the rest of the hour to itself". It does not: minute 0 is the busiest slot
of *every* hour, and 25 of this repo's dailies sat at :00 of hours that also
carry hourly work and the repo's own ~250 runs/hour. The cost of widening is one
minute field per entry — a daily 06:00 job becomes 06:23, which is immaterial for
day-granularity work and keeps the delay/drop risk off the worst slot. The gate
in .github/workflows/workflow-lint.yml therefore runs plain `--verify`, so a new
`0 6 * * *` fails the build exactly like a new `0 * * * *`.

Two minute-field shapes are rewritten, and only those:

    '0 ...'      -> '<m> ...'            (a pinned minute)
    '*/N ...'    -> '<off>-59/N ...'     (a step; same frequency, phase shifted)

Everything else — hour, day-of-month, month, day-of-week, quoting, CRLF — is
preserved byte for byte. Each workflow's minute is derived from a hash of its
filename, so the rewrite is idempotent and the schedule does not drift.

Usage:
    python3 tools/gha_stagger_minute_zero.py --dry-run
    python3 tools/gha_stagger_minute_zero.py
    python3 tools/gha_stagger_minute_zero.py --verify
"""

import argparse
import glob
import hashlib
import re
import sys

try:
    import yaml
except ImportError:  # pragma: no cover
    sys.exit("PyYAML required")

WORKFLOWS = ".github/workflows/*.yml"
# Minutes already popular in this repo are skipped so the fix does not create
# a new cluster at 7, 30 or 37.
POPULAR = {0, 7, 15, 30, 37, 45}
CANDIDATES = [m for m in range(1, 60) if m not in POPULAR]

# Matches a real list item:  <indent>- cron: '<minute> <rest>'
#
# Two constraints are load-bearing, and both were added after a crash on
# origin/main (2026-12-02): the previous pattern let the dash appear anywhere on
# the line and accepted any non-space minute, so this prose comment
#     -cron: a PR that touches the validation or
# matched, and `int('a')` blew up the whole run. A parser must not die on prose.
#   1. `^[ 	]*-[ 	]+cron:` — anchored to line start, dash then whitespace.
#   2. minute field restricted to cron characters, so a word can never match.
CRON_RE = re.compile(
    r"""^[ \t]*-(?P<sp>[ \t]+)cron:[ \t]*(?P<q>["']?)(?P<minute>[\d*,/\-]+)(?P<rest>[ \t]+[^"'\r\n]+)(?P=q)""",
    re.MULTILINE,
)
USED = set()


def stable_minute(path):
    """A deterministic, unused minute for this workflow."""
    digest = hashlib.sha256(path.encode("utf-8")).hexdigest()
    start = int(digest[:8], 16) % len(CANDIDATES)
    for step in range(len(CANDIDATES)):
        candidate = CANDIDATES[(start + step) % len(CANDIDATES)]
        if candidate not in USED:
            USED.add(candidate)
            return candidate
    return CANDIDATES[start]


def scheduled(path):
    try:
        doc = yaml.safe_load(open(path, encoding="utf-8", errors="replace")) or {}
    except yaml.YAMLError:
        return False
    on = doc.get("on", doc.get(True)) or {}
    return isinstance(on, dict) and "schedule" in on


def is_high_frequency(rest):
    """True when a cron fires hourly or faster (hour field `*` or `*/N`).

    Diagnostic scope only. This used to decide the sweep, on the theory that a
    daily pin "has the rest of the hour to itself" — see the module docstring for
    why that was wrong and why the default run now moves every entry. Kept so
    `--high-frequency --verify` can still answer "is anything hourly still on :00"
    while reviewing this change.
    """
    parts = (rest or "").split()
    if not parts:
        return False
    hour = parts[0].strip()
    return hour == "*" or bool(re.fullmatch(r"\*/\d+", hour))


def needs_move(minute_field):
    """True when the field can fire at minute 0."""
    if minute_field == "0":
        return True
    if re.fullmatch(r"\*/(\d{1,2})", minute_field):
        return True
    if minute_field == "*":
        return False  # every minute by design; 0 is unavoidable
    return 0 in expand_minutes(minute_field)


def new_minute_field(minute_field, minute):
    m = re.fullmatch(r"\*/(\d{1,2})", minute_field)
    if m:
        step = int(m.group(1))
        offset = minute % step or 1  # `or 1` keeps minute 0 out of the phase
        return f"{offset}-59/{step}"
    if minute_field == "0":
        return str(minute)
    # A list such as "30,0": swap the 0 element for this workflow's minute and
    # leave the rest of the list alone.
    return ",".join(str(minute) if part == "0" else part
                    for part in minute_field.split(","))


def rewrite(path, minute, dry_run=True, high_frequency_only=False):
    with open(path, encoding="utf-8", errors="replace", newline="") as fh:
        text = fh.read()
    changes = []

    def sub(m):
        field = m.group("minute")
        if not needs_move(field):
            return m.group(0)
        if high_frequency_only and not is_high_frequency(m.group("rest")):
            return m.group(0)
        replacement = new_minute_field(field, minute)
        changes.append((field, replacement))
        # The slice already ends after the opening quote, so re-adding q would
        # emit ''28 * * * *' — invalid YAML, which is how this was caught.
        prefix = m.group(0)[: m.start('minute') - m.start(0)]
        return f"{prefix}{replacement}{m.group('rest')}{m.group('q')}"

    new_text = CRON_RE.sub(sub, text)

    # Validate BEFORE writing, not after. The previous order parsed the file only
    # after writing it, so a bug that produced invalid YAML damaged the file and
    # then raised — it corrupted 1 of 23 files in a throwaway worktree on
    # 2026-12-02 (a doubled quote: ''28 * * * *'). Parsing the candidate text in
    # memory makes that impossible: on a parse error, skip the file and say so.
    if changes and not dry_run:
        try:
            yaml.safe_load(new_text)
        except yaml.YAMLError as exc:
            print(f"SKIP {path}: rewrite would produce invalid YAML ({type(exc).__name__})")
            return [], minute
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(new_text)
    return changes, minute


def expand_minutes(minute_field):
    """Minutes of the hour a cron minute field can fire at.

    Returns an empty set for anything that is not a cron minute field. Callers
    treat empty as "cannot say", not as an error: one unparseable line in one
    workflow must not abort a 400-file sweep.
    """
    if not re.fullmatch(r"[\d*,/\-]+", minute_field or ""):
        return set()
    if minute_field == "*":
        return set(range(60))
    out = set()
    for part in minute_field.split(","):
        if not re.fullmatch(r"[\d*/\-]+", part):
            continue
        step = 1
        if "/" in part:
            part, step_s = part.split("/", 1)
            step = int(step_s)
        if part == "*":
            start, end = 0, 59
        elif "-" in part:
            a, b = part.split("-", 1)
            start, end = int(a), int(b)
        else:
            start = end = int(part)
        out.update(range(start, end + 1, step))
    return out


def verify(high_frequency_only=False):
    offenders = []
    for path in sorted(glob.glob(WORKFLOWS)):
        try:
            doc = yaml.safe_load(open(path, encoding="utf-8", errors="replace")) or {}
        except yaml.YAMLError as exc:
            offenders.append(f"{path}: yaml {exc}")
            continue
        on = doc.get("on", doc.get(True)) or {}
        if not (isinstance(on, dict) and "schedule" in on):
            continue
        for entry in on.get("schedule") or []:
            cron = (entry or {}).get("cron")
            if not cron:
                continue
            field = cron.split()[0]
            if field == "*":
                continue  # every-minute by design; minute 0 is unavoidable
            if high_frequency_only and not is_high_frequency(" ".join(cron.split()[1:])):
                continue
            if 0 in expand_minutes(field):
                offenders.append(f"{path}: {cron}")
    print(f"scheduled crons that can still fire at minute 0: {len(offenders)}")
    if high_frequency_only:
        print("  (scope: hourly or faster only; daily/weekly pins exempt)")
    for o in offenders:
        print("  ", o)
    return 1 if offenders else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--high-frequency", action="store_true",
                    help="only crons that fire hourly or faster, where minute-0 "
                         "contention actually drops scheduled runs")
    args = ap.parse_args()
    if args.verify:
        return verify(high_frequency_only=args.high_frequency)

    # Two passes: decide who needs a minute first, so `USED` is only consumed
    # by workflows that actually move. One pass over 330 files exhausted the 54
    # free minutes and produced duplicate assignments (41 twice, 55 twice).
    targets = []
    for path in sorted(glob.glob(WORKFLOWS)):
        if not scheduled(path):
            continue
        with open(path, encoding="utf-8", errors="replace", newline="") as fh:
            text = fh.read()
        if any(needs_move(m.group("minute"))
               and (not args.high_frequency or is_high_frequency(m.group("rest")))
               for m in CRON_RE.finditer(text)):
            targets.append(path)

    total_files = total_entries = 0
    for path in targets:
        minute = stable_minute(path)
        changes, _ = rewrite(path, minute, dry_run=args.dry_run,
                             high_frequency_only=args.high_frequency)
        if changes:
            total_files += 1
            total_entries += len(changes)
            verb = "WOULD MOVE" if args.dry_run else "MOVED"
            detail = ", ".join(f"{a!r}->{b!r}" for a, b in changes)
            print(f"{verb} {path} minute {minute}: {detail}")

    print(f"\nfiles {'to change' if args.dry_run else 'changed'}: {total_files}")
    print(f"cron entries {'to move' if args.dry_run else 'moved'}: {total_entries}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
