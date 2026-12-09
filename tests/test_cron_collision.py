"""Invariant: two crons in one workflow must not fire at the same instant.

A workflow may declare several `schedule:` entries. When two of them match the same
minute, GitHub starts **two runs** for one logical fire. That is not a cosmetic
duplicate:

* `meme-scanner.yml` had `4 */2` and `4 */3`, so 00/06/12/18 started two runs that
  each ran the scan step (7 duplicate minutes in the last 40 runs, 2026-12-08).
* `deals-refresh.yml` had `41 14 * * 1` and `41 14 1 * *`, which collide whenever the
  1st is a Monday -- and because that workflow sets `cancel-in-progress: true` on a
  shared group, the second run *cancelled* the first instead of merely repeating it.
* `enhanced-ml-crypto.yml` had `38 2` and `38 */2`; both resolved to `train-quick`
  (the mode comes from `date -u +%H`), so two 90-minute training jobs ran nightly.

Multi-cron is legitimate when each cron drives a *different* job set. Those
workflows gate on the cron string (`github.event.schedule == '...'`) or route it
through `_schedule-fields.yml`, so the runs do different work. They are listed
explicitly in GATED below: adding a new one is a deliberate act, not an accident.

The scanner is checked for blindness (a minimum number of multi-cron workflows must
be seen) so that a broken regex fails the test instead of reporting "no collisions".
"""

from __future__ import annotations

import datetime as dt
import itertools
import re
from pathlib import Path

import pytest

WORKFLOWS = Path(__file__).resolve().parent.parent / ".github" / "workflows"

# Workflows that intentionally declare several crons, each gated to its own jobs.
# Verified by reading the file: every one of these branches on the cron value.
GATED = {
    "meme-scanner-v2.yml",         # scan / monitor / resolve, each on its own cron
    "asterdex-paper-trading.yml",  # trade skipped on the midnight cron by design
    "kimi-feb172026-live.yml",     # modes resolved via _schedule-fields.yml
    "master-automation-scheduler.yml",
    "backtest-and-deploy.yml",
    "torontoevent-backtest-and-deploy.yml",
    "claude-gainer-tracker.yml",
}

# A scanner that sees nothing must not pass. There are far more than this.
MIN_MULTI_CRON = 10

CRON_RE = re.compile(r"cron:\s*['\"]([^'\"]+)['\"]")
GATE_RE = re.compile(r"github\.event\.schedule|schedule-fields")


def _expand(field: str, lo: int, hi: int) -> set[int]:
    """Expand one cron field into the set of values it matches."""
    out: set[int] = set()
    for part in field.split(","):
        step = 1
        if "/" in part:
            part, _, step_s = part.partition("/")
            step = int(step_s)
        if part == "*":
            out |= set(range(lo, hi, step))
        elif "-" in part:
            a, _, b = part.partition("-")
            out |= set(range(int(a), int(b) + 1, step))
        else:
            out.add(int(part))
    return out


def fires(cron: str, start: dt.datetime, days: int = 120) -> set[dt.datetime]:
    """Every instant this cron fires within `days` of `start` (minute resolution)."""
    minute, hour, dom, month, dow = cron.split()
    minutes = _expand(minute, 0, 60)
    hours = _expand(hour, 0, 24)
    doms = _expand(dom, 1, 32)
    months = _expand(month, 1, 13)
    dows = _expand(dow, 0, 7)
    out: set[dt.datetime] = set()
    for offset in range(days):
        day = start + dt.timedelta(days=offset)
        if day.month not in months:
            continue
        # cron: day-of-month and day-of-week are OR'd when both are restricted
        dom_ok = day.day in doms
        dow_ok = (day.isoweekday() % 7) in dows or (7 in dows and day.isoweekday() == 7)
        if dom != "*" and dow != "*":
            if not (dom_ok or dow_ok):
                continue
        elif not (dom_ok and dow_ok):
            continue
        for h in hours:
            for m in minutes:
                out.add(day.replace(hour=h, minute=m, second=0, microsecond=0))
    return out


def _workflows() -> list[Path]:
    return sorted(p for p in WORKFLOWS.glob("*.yml") if p.is_file())


def test_scanner_is_not_blind():
    multi = [p for p in _workflows() if len(CRON_RE.findall(p.read_text(errors="replace"))) > 1]
    assert len(multi) >= MIN_MULTI_CRON, (
        f"only {len(multi)} multi-cron workflows found; the scanner is probably broken"
    )


@pytest.mark.parametrize("path", _workflows(), ids=lambda p: p.name)
def test_no_two_crons_fire_at_the_same_instant(path: Path):
    text = path.read_text(errors="replace")
    crons = CRON_RE.findall(text)
    if len(crons) < 2:
        pytest.skip("single cron")
    if path.name in GATED:
        pytest.skip("multi-cron scheduler, each cron gated to its own jobs")
    if GATE_RE.search(text):
        pytest.skip("gates on the cron value (event.schedule / schedule-fields)")

    start = dt.datetime(2026, 12, 9, 0, 0)
    sets = {c: fires(c, start) for c in crons}
    for a, b in itertools.combinations(sets, 2):
        overlap = sets[a] & sets[b]
        assert not overlap, (
            f"{path.name}: crons {a!r} and {b!r} both fire at "
            f"{sorted(overlap)[:3]} ({len(overlap)} shared instants). "
            "Two crons matching one minute start two runs; offset one of them."
        )


def test_gated_allowlist_entries_still_exist():
    """A stale allowlist entry would silently exempt a file that no longer needs it."""
    names = {p.name for p in _workflows()}
    missing = sorted(GATED - names)
    assert not missing, f"allowlist names workflows that do not exist: {missing}"


def test_every_allowlisted_workflow_actually_gates_on_its_cron():
    """The allowlist must not be a place to hide a collision.

    An entry earns its exemption only by branching on the cron value. A workflow
    with several crons that simply happen not to collide needs no exemption at all
    and must be checked like any other.
    """
    ungated = []
    for name in sorted(GATED):
        text = (WORKFLOWS / name).read_text(errors="replace")
        if not GATE_RE.search(text):
            ungated.append(name)
    assert not ungated, (
        "allowlisted but does not gate on its cron, so it must be checked: "
        f"{ungated}"
    )
