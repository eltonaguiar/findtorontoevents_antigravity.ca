#!/usr/bin/env python3
"""Repair `github.event.schedule == '<cron>'` job conditions after a cron move.

The problem this exists for
    Several workflows gate a job on which cron fired:

        if: github.event.schedule == '0 * * * *'

    That string is matched literally against the cron entry that triggered the
    run. Move the cron (for example off minute 0, which GitHub documents as the
    busiest slot) and the condition can never be true again: the job is skipped
    on every run, forever, and GitHub reports the run as **success**. Nothing
    fails, so no monitor notices.

    On 2026-12-02 a stagger pass moved 40 cron entries off minute 0 and left 19
    such conditions across 12 workflows comparing against strings that no longer
    existed — including all four of `master-automation-scheduler.yml`. This tool
    is the repair, and `--verify` is the check that it cannot recur.

What it does
    For each reference that does not match any cron in that workflow, it tries
    the inverse of the stagger transform (minute 0 -> the workflow's hashed
    minute; `*/N` -> `off-59/N`). If exactly one current cron matches, the
    reference is rewritten. If nothing matches, the reference is reported as
    pre-existing damage and left alone.

Usage
    python3 tools/gha_fix_schedule_conditions.py --dry-run
    python3 tools/gha_fix_schedule_conditions.py
    python3 tools/gha_fix_schedule_conditions.py --verify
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
POPULAR = {0, 7, 15, 30, 37, 45}
CANDIDATES = [m for m in range(1, 60) if m not in POPULAR]
REF_RE = re.compile(r"""(github\.event\.schedule\s*==\s*)(['"])([^'"]+)\2""")


def stagger_minute(path):
    """The same minute `gha_stagger_minute_zero.py` assigns to this workflow."""
    digest = hashlib.sha256(path.encode("utf-8")).hexdigest()
    return CANDIDATES[int(digest[:8], 16) % len(CANDIDATES)]


def workflow_crons(doc):
    on = doc.get("on", doc.get(True)) or {}
    if not isinstance(on, dict):
        return set()
    return {c.get("cron") for c in (on.get("schedule") or [])
            if isinstance(c, dict) and c.get("cron")}


def resolve_by_rest(old, crons):
    """Match a stale reference to a current cron that differs only in the minute.

    The stagger tool hands out minutes from a shared pool, so a workflow's minute
    is NOT always reproducible from its filename alone (a collision moves it to
    the next free slot). Recomputing the hash therefore missed real cases — it
    proposed `2 */3` for a workflow that actually got `3 */3`.

    Matching on the other four fields is invertible regardless: if exactly one
    current cron has the same hour/day/month/day-of-week and a non-zero minute,
    that is the entry the reference was meant to name.
    """
    old_parts = old.split()
    if len(old_parts) != 5:
        return []
    old_rest = tuple(old_parts[1:])
    matches = []
    for cron in crons:
        parts = cron.split()
        if len(parts) != 5 or tuple(parts[1:]) != old_rest:
            continue
        if parts[0] in ("0", "*"):
            continue
        matches.append(cron)
    return matches


def transforms_for(old, minute):
    """Candidate rewrites of `old`, mirroring the stagger transform."""
    parts = old.split()
    if len(parts) != 5:
        return []
    minute_field, rest = parts[0], " ".join(parts[1:])
    out = []
    if minute_field == "0":
        out.append(f"{minute} {rest}")
    m = re.fullmatch(r"\*/(\d{1,2})", minute_field)
    if m:
        step = int(m.group(1))
        out.append(f"{minute % step or 1}-59/{step} {rest}")
    if minute_field == "*":
        out.append(f"{minute} {rest}")  # every-minute -> pinned is also plausible
    # A list containing 0, e.g. "30,0".
    if "," in minute_field and "0" in minute_field.split(","):
        out.append(",".join(str(minute) if p == "0" else p
                            for p in minute_field.split(",")) + " " + rest)
    return out


def repair(path, dry_run=True):
    with open(path, encoding="utf-8", errors="replace", newline="") as fh:
        text = fh.read()
    try:
        doc = yaml.safe_load(text) or {}
    except yaml.YAMLError as exc:
        return [], [(None, f"yaml: {exc}")]
    crons = workflow_crons(doc)
    if not crons:
        return [], []
    minute = stagger_minute(path)

    fixed, unresolved = [], []

    def sub(m):
        old = m.group(3)
        # Never rewrite a reference that lives inside a comment: fix notes and
        # history entries quote the old cron on purpose (this file's own addendum
        # on asterdex does). Only live YAML is repaired.
        line_start = text.rfind("\n", 0, m.start()) + 1
        if "#" in text[line_start:m.start()]:
            return m.group(0)
        if old in crons:
            return m.group(0)
        candidates = [c for c in transforms_for(old, minute) if c in crons]
        if len(candidates) != 1:
            # Fall back to the invertible match: same four fields, different minute.
            candidates = resolve_by_rest(old, crons)
        if len(candidates) == 1:
            fixed.append((old, candidates[0]))
            return f"{m.group(1)}{m.group(2)}{candidates[0]}{m.group(2)}"
        unresolved.append((old, sorted(crons)))
        return m.group(0)

    new_text = REF_RE.sub(sub, text)

    # A dead clause is often superseded by a live one for the same cron. Rewriting
    # it then yields two identical `schedule == '<x>' ||` lines — harmless to YAML,
    # but it hides the fact that the original clause was dead, and it doubles the
    # evidence anyone reads later. Collapse exact duplicate clauses inside one
    # multi-line condition. (Found on analyst-tracker.yml: the '*/15' clause
    # already had a live twin, so the rewrite produced '28 * * * *' twice.)
    seen, deduped = set(), []
    dupes = 0
    for line in new_text.splitlines(keepends=True):
        key = line.strip()
        if key.startswith("github.event.schedule ==") and key.endswith("||"):
            if key in seen:
                dupes += 1
                continue
            seen.add(key)
        else:
            seen.clear()
        deduped.append(line)
    if dupes:
        new_text = "".join(deduped)
        fixed.append((f"{dupes} duplicate clause(s)", "collapsed"))

    if (fixed or dupes) and not dry_run:
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(new_text)
        yaml.safe_load(open(path, encoding="utf-8", errors="replace"))
    return fixed, unresolved


def verify():
    broken = []
    for path in sorted(glob.glob(WORKFLOWS)):
        raw = open(path, encoding="utf-8", errors="replace").read()
        refs = []
        for m in REF_RE.finditer(raw):
            line_start = raw.rfind("\n", 0, m.start()) + 1
            before = raw[line_start:m.start()]
            # A reference inside a comment documents history (and this file's own
            # fix notes quote the old value). Only live YAML counts.
            if "#" in before:
                continue
            refs.append(m.group(3))
        if not refs:
            continue
        try:
            doc = yaml.safe_load(raw) or {}
        except yaml.YAMLError:
            continue
        crons = workflow_crons(doc)
        if not crons:
            continue
        for ref in sorted(set(refs)):
            if ref not in crons:
                broken.append(f"{path}: if schedule == '{ref}' (schedule: {sorted(crons)})")
    print(f"job conditions referencing a cron that cannot fire: {len(broken)}")
    for b in broken:
        print("  ", b)
    return 1 if broken else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args()
    if args.verify:
        return verify()

    total_fixed = total_unresolved = files = 0
    for path in sorted(glob.glob(WORKFLOWS)):
        fixed, unresolved = repair(path, dry_run=args.dry_run)
        if fixed:
            files += 1
            total_fixed += len(fixed)
            verb = "WOULD FIX" if args.dry_run else "FIXED"
            print(f"{verb} {path}")
            for old, new in fixed:
                print(f"    '{old}' -> '{new}'")
        for old, crons in unresolved:
            total_unresolved += 1
            print(f"UNRESOLVED {path}: '{old}' matches none of {crons}")

    print(f"\nfiles {'to fix' if args.dry_run else 'fixed'}: {files}")
    print(f"conditions {'to fix' if args.dry_run else 'fixed'}: {total_fixed}")
    print(f"pre-existing / unresolved references: {total_unresolved}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
