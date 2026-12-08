"""Invariant: a workflow may not branch on a schedule value it never receives.

Two spellings shipped this defect. The raw form compared
`github.event.schedule == '0 14 * * 0'` while the cron had been shifted to
`20 14 * * 0`, so the branch never ran again. The parsed form compares
`needs.schedule-fields.outputs.hour == '14'`, which is immune to the minute shift
but still names a firing that never happens when no cron resolves to that value -
and a skipped job is not a failed job, so both stay green.

These tests pin three things:

1. the scanner sees every parsed-field comparison in the text (a character-walk
   census, independent of the regex scanner, must agree) - a blind scanner fails
   instead of reporting "zero findings";
2. every guard the scanner finds is satisfiable by at least one declared cron,
   and every `&&`-joined pair is satisfied by the *same* cron;
3. the per-workflow guard counts are pinned, so deleting a guard fails even though
   a scanner that sees nothing and a workflow that declares nothing look alike.
"""

from __future__ import annotations

import re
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

# Parsed-field comparisons per workflow, pinned. Raise a number when you add a
# guard; never lower one to make a deletion pass.
MIN_GUARDS = {
    "automated-reporting.yml": 2,            # dow == '1' && hour == '9'
    "claude-gainer-tracker.yml": 2,          # dow == '0' && hour == '6'
    "kimi-feb172026-live.yml": 2,            # hour == '0' / hour == '*/4'
    "smart-money-tracker.yml": 6,            # 3 jobs x (dow, hour)
    "torontoevent-backtest-and-deploy.yml": 2,
    "worldclass-intelligence.yml": 4,        # 2 steps x (dow, hour)
    "worldclass-pipeline.yml": 2,
}


def _schedule_guards(text: str, path: str = "x.yml"):
    return [g for g in schedule_guard_lint.scan_output_guards(path, text) if g.is_schedule_field]


def _schedule_census(text: str):
    return [c for c in schedule_guard_lint.census_comparisons(text) if c[2] in schedule_guard_lint.SCHEDULE_OUTPUTS]


def assert_workflow_guards_are_live(name: str, text: str) -> None:
    """The invariant for one workflow, shared by the estate test and the mutations."""
    guards = _schedule_guards(text, name)
    census = _schedule_census(text)

    # 1. Vacuity is impossible: the scanner must see every comparison in the text.
    assert len(guards) == len(census), (
        f"{name}: scanner found {len(guards)} parsed-field guards but a character-walk "
        f"census found {len(census)} comparisons ({census}) - the scanner is blind to a spelling"
    )
    # 2. Pinned count: deleting a guard must fail, not shrink both numbers to zero.
    assert len(guards) >= MIN_GUARDS[name], (
        f"{name}: {len(guards)} parsed-field guards, expected >= {MIN_GUARDS[name]} - "
        f"a guard was deleted (census also found {len(census)})"
    )
    # 3. Every guard must match at least one declared cron.
    crons = schedule_guard_lint.schedule_block_crons(text)
    assert crons, f"{name} declares no cron"
    dead = [g for g in guards if not schedule_guard_lint.guard_satisfiable(g, crons)]
    assert dead == [], "\n".join(
        f"{name}:{g.line} needs.{g.job}.outputs.{g.field} {g.op} {g.value!r} is satisfied by no cron "
        f"of {crons}"
        for g in dead
    )
    # 4. The lint reports the same verdict (satisfiability + conjunctions + census).
    result = schedule_guard_lint.audit_text(name, text)
    assert result["findings"] == [], "\n".join(f"{f['line']}: [{f['kind']}] {f['message']}" for f in result["findings"])


def test_no_workflow_guards_on_a_cron_it_never_receives():
    report = schedule_guard_lint.audit_root(str(ROOT))
    assert report["workflows_scanned"] > 300, report["workflows_scanned"]
    assert report["findings"] == [], "\n".join(
        f"{f['workflow']}:{f['line']} [{f['kind']}] {f['message']}" for f in report["findings"]
    )


def test_outputs_form_guards_are_counted_not_assumed():
    """The count the earlier claim got wrong: the estate must report >= 11, not 0."""
    report = schedule_guard_lint.audit_root(str(ROOT))
    assert report["parsed_field_guards"] >= 11, report["parsed_field_guards"]
    assert report["parsed_field_guards"] == report["parsed_field_comparisons"], (
        f"scanner saw {report['parsed_field_guards']} guards but the census saw "
        f"{report['parsed_field_comparisons']} comparisons"
    )
    for name, expected in MIN_GUARDS.items():
        rel = f".github/workflows/{name}"
        got = report["per_workflow"][rel]["parsed_field_guards"]
        assert got == expected, f"{rel}: {got} parsed-field guards, pinned {expected}"


def test_lint_prints_the_counts_it_inspected(capsys):
    """'Zero findings' must never again be readable as 'zero checks'."""
    assert schedule_guard_lint.main(["--root", str(ROOT)]) == 0
    out = capsys.readouterr().out
    assert "outputs-form guards" in out, out
    assert "parsed-field comparisons in text" in out, out
    assert "workflows scanned" in out, out
    m = re.search(r"(\d+) outputs-form guards", out)
    assert m and int(m.group(1)) >= 11, out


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

    # The control: real guards, each satisfiable, counted against a census.
    assert_workflow_guards_are_live(name, text)

    assert "_schedule-fields.yml" in text, f"{name} does not use the shared resolver"
    assert "needs: [schedule-fields]" in text or "schedule-fields]" in text, (
        f"{name} does not depend on the resolver job"
    )
    assert "needs.schedule-fields.outputs." in text, f"{name} never reads the parsed fields"


def _mutate_first_guard(text: str) -> str:
    """Rewrite the first parsed-field guard's compared value to a value no cron has."""
    guard = _schedule_guards(text)[0]
    line = guard.text_line
    pattern = re.compile(r"(['\"])" + re.escape(guard.value) + r"\1")
    mutated, n = pattern.subn(lambda m: m.group(1) + "99" + m.group(1), line, count=1)
    assert n == 1, f"could not mutate {guard.field} {guard.op} {guard.value!r} on line {guard.line}"
    lines = text.splitlines(keepends=True)
    lines[guard.line - 1] = mutated + ("\n" if not mutated.endswith("\n") else "")
    return "".join(lines)


def _mutate_first_guard_field(text: str) -> tuple[str, str]:
    """Rewrite the first parsed-field guard's field name (``hour`` -> ``hourx``)."""
    guard = _schedule_guards(text)[0]
    line = guard.text_line
    marker = f"outputs.{guard.field}"
    assert marker in line, f"could not find {marker} on line {guard.line}"
    typo = f"{guard.field}x"
    mutated = line.replace(marker, f"outputs.{typo}", 1)
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines(keepends=True)
    lines[guard.line - 1] = mutated + newline
    return "".join(lines), typo


@pytest.mark.parametrize("name", FIXED)
def test_mutating_a_guard_to_an_unsatisfiable_value_fails_both(name):
    """The earlier test passed this: guards=0 made dead=[] before any check ran."""
    text = (WORKFLOWS / name).read_text(encoding="utf-8")
    mutated = _mutate_first_guard(text)

    # The lint must name the guard and the crons it checked.
    result = schedule_guard_lint.audit_text(name, mutated)
    dead = [f for f in result["findings"] if f["kind"] in ("dead-parsed-field", "dead-conjunction")]
    assert dead, f"{name}: mutating a guard to an impossible value produced no finding"

    # And the invariant assertion the test above uses must fail, not pass.
    with pytest.raises(AssertionError):
        assert_workflow_guards_are_live(name, mutated)


def test_lint_alone_rejects_a_misspelled_schedule_output_field(tmp_path, capsys):
    """A field typo must fail the lint itself, not only the invariant assertions.

    Before the field check, ``outputs.hours`` on a resolver-calling job was demoted
    to an "other job-output" comparison: rc 0, "0 findings", and only
    ``assert_workflow_guards_are_live`` (the suite around this lint) noticed the
    parsed-field count drifting 20 -> 19.
    """
    name = "claude-gainer-tracker.yml"
    text = (WORKFLOWS / name).read_text(encoding="utf-8")
    mutated, typo = _mutate_first_guard_field(text)
    assert f"outputs.{typo}" in mutated

    wfdir = tmp_path / ".github" / "workflows"
    wfdir.mkdir(parents=True)
    (wfdir / name).write_text(mutated, encoding="utf-8")

    # The lint's own exit code, exactly what the three lint-only call sites read.
    rc = schedule_guard_lint.main(["--root", str(tmp_path)])
    out = capsys.readouterr().out
    assert rc != 0, out
    assert "unknown-output-field" in out, out
    assert f"outputs.{typo}" in out, out  # names the offending field
    assert "is not one of them" in out, out  # names the declared set

    result = schedule_guard_lint.audit_text(name, mutated)
    assert [f["kind"] for f in result["findings"]] == ["unknown-output-field"]
    finding = result["findings"][0]
    assert finding["field"] == typo
    assert finding["declared"] == sorted(schedule_guard_lint.SCHEDULE_OUTPUTS)
    # The typo is reported, not silently re-bucketed as a foreign job output.
    assert len(result["unknown_field_guards"]) == 1
    assert len(result["census_unknown"]) == 1


def test_unknown_output_field_on_a_non_resolver_job_stays_other():
    """Genuinely foreign outputs (``needs.gate.outputs.run``) must stay non-findings."""
    text = """
on:
  schedule:
    - cron: '40 8 * * *'
jobs:
  gate:
    runs-on: ubuntu-latest
    outputs:
      run: ${{ steps.check.outputs.run }}
    steps:
      - run: echo hi
  a:
    needs: [gate]
    if: needs.gate.outputs.run == 'yes'
    runs-on: ubuntu-latest
    steps:
      - run: echo hi
"""
    result = schedule_guard_lint.audit_text("other.yml", text)
    assert result["findings"] == []
    assert result["unknown_field_guards"] == []
    assert result["census_unknown"] == []
    assert len(result["output_guards"]) == 1


@pytest.mark.parametrize("name", FIXED)
def test_deleting_a_guard_fails_the_per_workflow_count(name):
    text = (WORKFLOWS / name).read_text(encoding="utf-8")
    guards = _schedule_guards(text, name)
    assert guards, name
    drop = guards[0].line
    kept = [line for i, line in enumerate(text.splitlines(keepends=True), 1) if i != drop]
    deleted = "".join(kept)
    assert _schedule_guards(deleted, name) == [] or len(_schedule_guards(deleted, name)) < MIN_GUARDS[name]

    with pytest.raises(AssertionError):
        assert_workflow_guards_are_live(name, deleted)


def test_scanner_ignores_interpolations_and_shell_redirection():
    """Only comparisons count; `${{ outputs.hour }}` alone or `>> file` do not."""
    text = """
on:
  schedule:
    - cron: '40 8 * * *'
jobs:
  schedule-fields:
    uses: ./.github/workflows/_schedule-fields.yml
    with:
      schedule: ${{ github.event.schedule }}
  a:
    steps:
      - run: |
          echo "hour is ${{ needs.schedule-fields.outputs.hour }}" >> $GITHUB_STEP_SUMMARY
      - run: |
          if [ "${{ needs.schedule-fields.outputs.hour }}" = "8" ]; then echo ok; fi
"""
    guards = _schedule_guards(text)
    assert len(guards) == 1, [(g.line, g.field, g.op, g.value) for g in guards]
    assert len(_schedule_census(text)) == 1


def test_a_workflow_with_no_guard_is_a_finding_not_a_pass():
    """Wiring the resolver and branching on nothing makes the fields decorative."""
    text = """
on:
  schedule:
    - cron: '40 8 * * *'
jobs:
  schedule-fields:
    uses: ./.github/workflows/_schedule-fields.yml
    with:
      schedule: ${{ github.event.schedule }}
  a:
    runs-on: ubuntu-latest
    steps:
      - run: echo hi
"""
    result = schedule_guard_lint.audit_text("unused.yml", text)
    assert [f["kind"] for f in result["findings"]] == ["unused-resolver"]


def test_resolver_declares_the_outputs_the_guards_read():
    text = RESOLVER.read_text(encoding="utf-8")
    for output in ("minute", "hour", "dom", "month", "dow"):
        assert f"{output}:" in text, f"_schedule-fields.yml is missing the {output!r} output"
    # Both the workflow_call contract and the job must expose them, or `needs.*`
    # resolves to an empty string and every guard silently reads ''.
    assert text.count("jobs.resolve.outputs.hour") == 1
    assert "hour: ${{ steps.parse.outputs.hour }}" in text
