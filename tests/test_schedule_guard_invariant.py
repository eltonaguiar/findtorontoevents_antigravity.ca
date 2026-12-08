"""Invariant: a workflow may not branch on a `github.event.schedule` it never receives.

Six production workflows (plus a seventh caught by the same lint) compared the raw
cron string in a guard while their `cron:` entries had been shifted off minute 0 to
dodge top-of-hour congestion. The guard never matched again, the branch never ran,
and the workflow stayed green - a skipped job is not a failed job.

The fix is not "update the six literals": that recreates the defect on the next
minute shift. The guards now branch on parsed fields (`dow`/`hour`) resolved by
`.github/workflows/_schedule-fields.yml`, and this test pins the invariants so the
string form cannot come back.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import schedule_fields  # noqa: E402
import schedule_guard_lint  # noqa: E402

WORKFLOWS = ROOT / ".github" / "workflows"
RESOLVER = WORKFLOWS / "_schedule-fields.yml"

# The six workflows named in the census, plus claude-gainer-tracker.yml whose
# `contains(schedule, '0 6 * * 0')` guard could never match its `1 6 * * 0` cron.
FIXED = [
    "automated-reporting.yml",
    "claude-gainer-tracker.yml",
    "kimi-feb172026-live.yml",
    "smart-money-tracker.yml",
    "torontoevent-backtest-and-deploy.yml",
    "worldclass-intelligence.yml",
    "worldclass-pipeline.yml",
]


def test_no_workflow_guards_on_a_cron_it_never_receives():
    report = schedule_guard_lint.audit_root(str(ROOT))
    assert report["workflows_scanned"] > 300, report
    assert report["findings"] == [], "\n".join(
        f"{f['workflow']}:{f['line']} guards on {f['guard']!r} but declares {f['crons']}"
        for f in report["findings"]
    )


def test_lint_catches_every_spelling_that_was_in_the_wild():
    text = """
on:
  schedule:
    - cron: '20 14 * * 0'
    - cron: '32 */4 * * *'
jobs:
  a:
    if: github.event.schedule == '0 14 * * 0'
  b:
    if: github.event.schedule != '0 14 * * 0'
  c:
    if: contains(github.event.schedule || '', '0 6 * * 0')
  d:
    steps:
      - run: |
          if [ "${{ github.event.schedule }}" = "0 0 * * *" ]; then echo x; fi
"""
    crons = schedule_guard_lint.cron_list(text)
    dead = {g.literal for g in schedule_guard_lint.scan_text("x.yml", text) if not g.matches(crons)}
    assert dead == {"0 14 * * 0", "0 6 * * 0", "0 0 * * *"}


def test_lint_accepts_a_guard_that_matches_a_declared_cron():
    text = """
on:
  schedule:
    - cron: '20 14 * * 0'
jobs:
  a:
    if: github.event.schedule == '20 14 * * 0'
"""
    crons = schedule_guard_lint.cron_list(text)
    assert [g.literal for g in schedule_guard_lint.scan_text("x.yml", text) if not g.matches(crons)] == []


@pytest.mark.parametrize(
    "shifted,original",
    [
        ("20 14 * * 0", "0 14 * * 0"),   # smart-money / worldclass Sunday
        ("8 15 * * 0", "0 15 * * 0"),    # worldclass-pipeline Sunday
        ("22 6 * * *", "0 6 * * *"),     # torontoevent daily 06:00
        ("40 9 * * 1", "0 9 * * 1"),     # automated-reporting Monday
        ("32 0 * * *", "0 0 * * *"),     # kimi midnight
    ],
)
def test_minute_shift_does_not_change_the_parsed_branch(shifted, original):
    """The exact defect: the minute moved, everything the guard tests did not."""
    a, b = schedule_fields.parse_cron(shifted), schedule_fields.parse_cron(original)
    for field in ("hour", "dom", "month", "dow"):
        assert a[field] == b[field], field
    assert a["minute"] != b["minute"] or shifted.split()[0] == "0"


def test_manual_dispatch_has_no_schedule_branch():
    fields = schedule_fields.parse_cron("")
    assert fields["valid"] == "false"
    # No explicit hour/day, so "is this the Sunday run?" guards stay false.
    assert fields["hour"] == "*" and fields["dow"] == "*"


def test_sunday_guard_still_recognises_a_sunday_cron():
    fields = schedule_fields.parse_cron("55 14 * * 0")
    assert (fields["dow"], fields["hour"], fields["is_sunday"]) == ("0", "14", "true")
    weekday = schedule_fields.parse_cron("30 11 * * 1-5")
    assert (weekday["dow"], weekday["hour"], weekday["is_sunday"]) == ("1-5", "11", "false")


@pytest.mark.parametrize("name", FIXED)
def test_fixed_workflows_branch_on_parsed_fields(name):
    path = WORKFLOWS / name
    text = path.read_text(encoding="utf-8")
    crons = schedule_guard_lint.cron_list(text)
    guards = schedule_guard_lint.scan_text(str(path), text)

    assert crons, f"{name} declares no cron"
    dead = [g for g in guards if not g.matches(crons)]
    assert dead == [], f"{name} still has a dead guard: {dead}"

    assert "_schedule-fields.yml" in text, f"{name} does not use the shared resolver"
    assert "needs: [schedule-fields]" in text or "schedule-fields]" in text, (
        f"{name} does not depend on the resolver job"
    )
    assert "needs.schedule-fields.outputs." in text, f"{name} never reads the parsed fields"


def test_resolver_declares_the_outputs_the_guards_read():
    text = RESOLVER.read_text(encoding="utf-8")
    for output in ("minute", "hour", "dom", "month", "dow"):
        assert f"{output}:" in text, f"_schedule-fields.yml is missing the {output!r} output"
    # Both the workflow_call contract and the job must expose them, or `needs.*`
    # resolves to an empty string and every guard silently reads ''.
    assert text.count("jobs.resolve.outputs.hour") == 1
    assert "hour: ${{ steps.parse.outputs.hour }}" in text
