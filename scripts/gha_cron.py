#!/usr/bin/env python3
"""Single source of truth for cron / schedule parsing across the GHA fleet.

Both `scripts/gha_workflow_audit.py` (failure/staleness audit) and
`scripts/gha_cadence_registry.py` (declared-vs-observed cadence) import from
here, so the repo has exactly one cron parser. Do NOT fork this logic into a
new script; import it.

Stdlib only (``re``), because the registry tool runs on stock runners without
``requests``.
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional

# A cron fires on a fixed calendar date (minute + hour + day-of-month + month
# all pinned). It can never be "late" again once that instant has passed.
_FIXED_DATE = re.compile(r"^\d+\s+\d+\s+\d+\s+\d+\s+\*$")

# ``*/N`` or ``a/N`` step forms ("every N", optionally from offset a).
_STEP = re.compile(r"^(?:\d+|\*)/(\d+)$")

_CRON_VALUE = re.compile(r"""cron:\s*['"]([^'"]+)['"]""")


<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
def dow_set(dow: str) -> set:
    """The weekdays a cron day-of-week field fires on (0/7 = Sunday).

    Shared with ``parse_fields`` so "is this the Sunday run?" and "how many days
    a week does this fire?" read the same field the same way. An unparseable
    field falls back to every day, matching the old counting behaviour.
    """
<<<<<<< HEAD
=======
def _dow_days(dow: str) -> int:
    """Count distinct weekdays in a cron day-of-week field."""
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
    days: set = set()
    for part in dow.split(","):
        part = part.strip()
        if not part:
            continue
<<<<<<< HEAD
<<<<<<< HEAD
        if part == "*":
            return set(range(7))
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
        if part == "*":
            return set(range(7))
>>>>>>> origin/main
        if "-" in part:
            a, _, b = part.partition("-")
            if a.isdigit() and b.isdigit():
                lo, hi = int(a), int(b)
                days.update(range(lo, hi + 1))
        elif part.isdigit():
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
            days.add(7 if int(part) == 7 else int(part))
    return {0 if d == 7 else d for d in days} or set(range(7))


def _dow_days(dow: str) -> int:
    """Count distinct weekdays in a cron day-of-week field."""
    return len(dow_set(dow))


def parse_fields(expr: str) -> Dict[str, str]:
    """Split the cron that fired into its five fields, plus branch helpers.

    ``github.event.schedule`` is the raw cron string, so a guard that compares it
    stops matching the moment the cron is shifted (the six DEAD_SCHEDULE_GUARD
    workflows all drifted off minute 0). Guards compare these fields instead:
    ``minute`` moves, ``dow``/``hour`` do not.

    Fields are returned verbatim (``*``, ``*/4``, ``1-5``) because the pattern is
    what distinguishes schedule entries that fire at the same clock time
    (``32 */2`` vs ``32 */4``). ``valid`` is false when no cron fired at all
    (a ``workflow_dispatch`` run), in which case every field is ``*``.
    """
    names = ("minute", "hour", "dom", "month", "dow")
    parts = (expr or "").split()
    fields: Dict[str, str] = dict(zip(names, parts)) if len(parts) == 5 else {n: "*" for n in names}
    days = dow_set(fields["dow"])
    fields["valid"] = "true" if len(parts) == 5 else "false"
    fields["is_sunday"] = "true" if 0 in days else "false"
    fields["is_weekend"] = "true" if days & {0, 6} else "false"
    fields["is_weekday"] = "true" if days & {1, 2, 3, 4, 5} else "false"
    fields["slot"] = f"dow={fields['dow']}/hour={fields['hour']}"
    return fields
<<<<<<< HEAD
=======
            days.add(int(part))
    return len(days) or 7
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main


def _n_values(field: str, maxv: int) -> Optional[int]:
    """Distinct firing values a comma/range/step field produces per cycle."""
    vals: set = set()
    for part in field.split(","):
        part = part.strip()
        if not part:
            continue
        if part == "*":
            return maxv + 1  # every value in the cycle
        m = _STEP.match(part)
        if m:
            step = int(m.group(1))
            base = part.split("/", 1)[0]
            if base == "*":
                vals.update(range(0, maxv + 1, step))
            elif base.isdigit():
                vals.update(range(int(base), maxv + 1, step))
            continue
        if "-" in part:
            a, _, b = part.partition("-")
            if a.isdigit() and b.isdigit():
                vals.update(range(int(a), int(b) + 1))
            continue
        if part.isdigit():
            vals.add(int(part))
    return len(vals) if vals else None


def cron_interval_hours(expr: str) -> Optional[float]:
    """Approximate firing interval (hours) for a 5-field cron expression.

    Returns the shortest plausible interval the expression declares, or None
    when the shape is too unusual to trust. This drives drift detection, not
    exact scheduling, so we deliberately err toward the *shortest* interval: a
    workflow that declares "every 15 minutes" must be flagged if it only runs
    every 6 hours.

    Shapes handled (by frequency in this repo):
      ``M * * * *``            hourly
      ``*/N * * * *``          every N minutes
      ``a/N * * * *``          every N minutes from offset a
      ``a,b * * * *``          n times per hour
      ``M H * * *``            daily
      ``M */N * * *``          every N hours
      ``M a,b,c * * *``        n fixed hours per day
      ``M H * * DOW``          weekdays (weekly / n-per-week)
      ``M H DOM * *``          monthly
      ``M H */N * *``          every N days
      ``M H D */N *``          every N months (quarterly etc.)
      ``M H D M *``            fixed date (one-off; interval is None)
    """
    parts = expr.split()
    if len(parts) != 5:
        return None
    minute, hour, dom, month, dow = parts

    # ---- highest-frequency shapes: minute/hour granularity, no day/month ----
    if dom == "*" and month == "*" and dow == "*":
        if minute == "*" and hour == "*":
            return 1.0 / 60.0
        s = _STEP.match(minute)
        if s and hour == "*":
            return int(s.group(1)) / 60.0
        if hour == "*":
            if "," in minute:
                n = _n_values(minute, 59)
                if n:
                    return 1.0 / n
            return 1.0  # single fixed minute, hourly
        s = _STEP.match(hour)
        if s:
            return float(s.group(1))
        if "," in hour or "-" in hour:
            n = _n_values(hour, 23)
            if n:
                return 24.0 / n
        if hour.isdigit():
            return 24.0
        return None

    # ---- weekday-restricted schedules (dom and month wild) ----
    if dom == "*" and month == "*" and dow != "*":
        days = _dow_days(dow)
        if "," in hour or "/" in hour or "-" in hour:
            hcount = _n_values(hour, 23) or 1
        else:
            hcount = 1
        return 24.0 * 7.0 / (days * hcount)

    # ---- day-of-month schedules (monthly-ish) ----
    if month == "*" and dow == "*" and dom != "*":
        s = _STEP.match(dom)
        if s:
            return 24.0 * float(s.group(1))
        n = _n_values(dom, 31)
        if n:
            return 24.0 * 30.44 / n
        return None

    # ---- month-restricted schedules (quarterly / yearly / fixed date) ----
    if dow == "*" and dom.isdigit():
        sm = _STEP.match(month)
        if sm:
            return 24.0 * 30.44 * float(sm.group(1))
        if month.isdigit():
            # Fully pinned calendar date: one-off, flagged separately.
            return None

    return None


def extract_crons(text: str) -> List[str]:
    """Return every cron expression that is NOT inside a comment line.

    Commented-out ``# - cron: "*/15 * * * *"`` lines are the classic
    false-alarm source: a workflow that *looks* 15-minutely but whose live
    schedule is something else. We strip them before parsing.
    """
    out: List[str] = []
    for raw in text.splitlines():
        line = raw.lstrip()
        if line.startswith("#"):
            continue
        for cron in _CRON_VALUE.findall(line):
            expr = cron.strip()
            if expr and expr not in out:
                out.append(expr)
    return out


def cron_oneoff(crons: List[str]) -> bool:
    """True when every cron is a fully pinned calendar date (fires once)."""
    return bool(crons) and all(_FIXED_DATE.match(c) for c in crons)


def min_cron_interval_hours(crons: List[str]) -> Optional[float]:
    """Shortest declared interval across a workflow's crons (None if unknown)."""
    intervals = [i for i in (cron_interval_hours(c) for c in crons) if i]
    return min(intervals) if intervals else None


def parse_schedule(text: str) -> Dict[str, object]:
    """Parse the ``on:`` block of a workflow file without a YAML dependency.

    PyYAML maps bare ``on:`` to True (YAML 1.1) and the repo has no yaml pin,
    so a regex pass over the top block is safer and dependency-free here.

    Returns a dict with:
        triggers        list of trigger keys (schedule, workflow_dispatch, ...)
        crons           list of cron expressions (comments stripped)
        declared_hours  shortest declared interval, or None
        paths_filtered  True when a ``paths:`` / ``paths-ignore:`` filter exists
        oneoff          True when every cron is a fixed calendar date
    """
    triggers: List[str] = []
    # `on:` is sometimes written quoted (`'on':` / `"on":`) — YAML requires the
    # quote because `on` is a YAML 1.1 boolean. Match all three spellings.
    inline_list = re.search(r"^['\"]?on['\"]?:\s*\[([^\]]*)\]", text, re.M)
    if inline_list:
        triggers = [t.strip() for t in inline_list.group(1).split(",") if t.strip()]
    else:
        single = re.search(r"^['\"]?on['\"]?:\s*([A-Za-z_]+)\s*(?:#.*)?$", text, re.M)
        if single:
            triggers = [single.group(1)]
        else:
            on_match = re.search(r"^['\"]?on['\"]?:\s*(?:#.*)?$", text, re.M)
            if on_match:
                block: List[str] = []
                for line in text[on_match.end():].splitlines():
                    if line.startswith((" ", "\t")):
                        block.append(line)
                    elif line.strip() == "":
                        continue
                    else:
                        break
                for line in block:
                    m = re.match(r"^(?:  |\t)([A-Za-z_]+):", line)
                    if m and m.group(1) not in triggers:
                        triggers.append(m.group(1))

    crons = extract_crons(text)
    declared = min_cron_interval_hours(crons)

    # A push/PR workflow with a `paths:` filter only fires for its own subtree,
    # so "latest run is on an older SHA" is expected, not a defect.
    paths_filtered = bool(re.search(r"^\s{2,}paths(-ignore)?:", text, re.M))

    return {
        "triggers": triggers,
        "crons": crons,
        "declared_hours": declared,
        "paths_filtered": paths_filtered,
        "oneoff": cron_oneoff(crons),
    }
