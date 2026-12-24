"""Tests for tools/gha_sheet_lastrun.py (the Actions-sheet last-run writer).

The writer is deliberately offline-testable: it must never require Google
credentials, and the sheet's own column order is the contract being pinned.
"""
from __future__ import annotations

import base64
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from tools.gha_sheet_lastrun import (  # noqa: E402
    OWNED_COLUMNS,
    PROOF_WORKFLOWS,
    render_coms,
    render_tsv,
)


def test_owned_columns_match_the_live_sheet_shape():
    """Pinned to the header read from the live sheet on 2026-12-24.

    If someone reorders the sheet, this test is the tripwire: writing to the
    wrong index would silently scatter run data across 207 rows.
    """
    assert OWNED_COLUMNS == {
        "Trigger": 2,
        "CronPattern": 8,
        "AvgRunMin": 9,
        "LastRunAtEST": 13,
        "LastRunBranch": 14,
        "LastRunConclusion": 15,
    }


def test_tsv_header_leads_with_workflow_so_a_mis_paste_is_visible():
    out = render_tsv([{"Workflow": "mirror-site", "Trigger": "schedule"}])
    header = out.splitlines()[0]
    assert header.split("\t")[0] == "Workflow"


def test_tsv_columns_are_in_a_fixed_order_and_missing_keys_do_not_shift():
    """A missing field must render as an empty cell, never collapse the row.

    The failure this prevents: 207 pasted rows each one column left of target.
    """
    full = {"Workflow": "w", "Trigger": "schedule", "CronPattern": "1 * * * *",
            "AvgRunMin": 2.0, "LastRunAtEST": "2026-12-24 07:31 EST",
            "LastRunBranch": "main", "LastRunConclusion": "success"}
    partial = {"Workflow": "w2"}
    lines = render_tsv([full, partial]).splitlines()
    assert len(lines) == 3
    cells = lines[2].split("\t")
    assert len(cells) == 7
    assert cells[0] == "w2"
    assert all(c == "" for c in cells[1:])


def test_coms_payload_carries_the_column_map_not_a_positional_guess():
    import json
    payload = json.loads(render_coms([{"Workflow": "x"}], "o/r"))
    assert payload["kind"] == "gha_sheet_lastrun"
    assert payload["column_map"] == OWNED_COLUMNS
    assert payload["rows"][0]["Workflow"] == "x"


def test_proof_workflows_are_the_five_measured_on_2026_12_24():
    assert set(PROOF_WORKFLOWS) == {
        "dynamic-alpha-engine", "mirror-site", "ai-tournament-price-tracker",
        "taste-profile-scan", "refresh-creator-updates",
    }


def test_owned_columns_are_non_contiguous_so_a_single_paste_would_clobber():
    """The whole reason the plan exists: C,I,J,N,O,P are not adjacent.

    A flat block pasted at A lands in A..G and overwrites Category, Quadrant,
    Verdict and FinalState - the four columns a reviewer reads first.
    """
    from tools.gha_sheet_lastrun import OWNED_COLUMN_LETTERS
    letters = [OWNED_COLUMN_LETTERS[k] for k in
               ("Trigger", "CronPattern", "AvgRunMin", "LastRunAtEST",
                "LastRunBranch", "LastRunConclusion")]
    assert letters == ["C", "I", "J", "N", "O", "P"]
    # not contiguous
    assert any(ord(b) - ord(a) > 1 for a, b in zip(letters, letters[1:]))


def test_plan_labels_non_contiguous_rows_as_individual_cells():
    """Rows 14,144,245,348,414 are not adjacent; a range label invites fill-down.

    A fill-down would write derived values across ~400 rows this writer never
    looked at.
    """
    from tools.gha_sheet_lastrun import render_plan
    rows = [{"Workflow": "w", "sheet_row": n, "Trigger": "schedule"}
            for n in (14, 144, 245)]
    out = render_plan(rows)
    assert "NOT contiguous" in out
    assert "C14:schedule" in out.replace("\t", ":")
    assert "C14:C245" not in out


def test_plan_marks_a_missing_value_instead_of_emitting_an_empty_cell():
    """An empty cell in a paste block silently wipes what is already there."""
    from tools.gha_sheet_lastrun import render_plan
    out = render_plan([{"Workflow": "w", "sheet_row": 5, "AvgRunMin": ""}])
    assert "<blank: no API value>" in out


def test_api_failure_raises_rather_than_reporting_no_runs():
    """A rate limit is not 'no runs'.

    On 2026-12-24 17:42Z GitHub answered 403 for every runs call and the first
    version of this script emitted five blank columns - a paste would have wiped
    live values. The two conditions must stay distinguishable.
    """
    from tools.gha_sheet_lastrun import ApiUnavailable, _gh_json
    fake = [sys.executable, "-c",
            "import sys; sys.stderr.write('gh: API rate limit exceeded\\n'); sys.exit(1)"]
    with pytest.raises(ApiUnavailable):
        _gh_json(fake)


def test_a_404_is_genuinely_no_runs_not_an_error():
    """A retired workflow has no runs, and that is a legitimate empty answer."""
    from tools.gha_sheet_lastrun import _gh_json
    fake = [sys.executable, "-c",
            "import sys; sys.stderr.write('gh: Not Found (HTTP 404)\\n'); sys.exit(1)"]
    assert _gh_json(fake) == []

WORKFLOW_YAML = """\
name: Test
on:
  schedule:
    - cron: '0 * * * *'
    - cron: "22 */6 * * *"  # Every 6 hours
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - run: echo hi
"""

RUNS_JSON = json.dumps([{
    "id": 1,
    "event": "schedule",
    "status": "completed",
    "conclusion": "success",
    "created_at": "2026-12-24T07:31:00Z",
    "run_started_at": "2026-12-24T07:31:00Z",
    "updated_at": "2026-12-24T07:33:00Z",
    "head_branch": "main",
    "head_sha": "0123456789abcdef",
}])


def _fake_gh(runner):
    """Build a subprocess.run replacement that dispatches on the gh URL."""
    def run(args, **kwargs):
        return runner(args)
    return run


def _contents_ok(args):
    payload = base64.b64encode(WORKFLOW_YAML.encode("utf-8")).decode("ascii")
    return subprocess.CompletedProcess(args, 0, stdout=payload, stderr="")


def _runs_ok(args):
    return subprocess.CompletedProcess(args, 0, stdout=RUNS_JSON, stderr="")


def test_workflow_crons_decodes_the_base64_content_and_returns_expressions(monkeypatch):
    """`gh api --jq .content` prints bare base64, not JSON.

    The bug this pins: the content call used to go through _gh_json(), whose
    json.loads() on a bare base64 string raised JSONDecodeError -> ApiUnavailable
    -> build_row's `crons = []` -> column I blank on every single row.
    """
    from tools.gha_sheet_lastrun import workflow_crons
    monkeypatch.setattr(
        "tools.gha_sheet_lastrun.subprocess.run",
        _fake_gh(lambda args: _contents_ok(args)),
    )
    assert workflow_crons("o/r", "test.yml") == ["0 * * * *", "22 */6 * * *"]


def test_workflow_crons_strips_a_trailing_yaml_comment_and_quotes(monkeypatch):
    """The quoted line must yield the bare expression, not the quoted text."""
    from tools.gha_sheet_lastrun import workflow_crons
    monkeypatch.setattr(
        "tools.gha_sheet_lastrun.subprocess.run",
        _fake_gh(lambda args: _contents_ok(args)),
    )
    crons = workflow_crons("o/r", "test.yml")
    assert all(not c.startswith(("'", '"')) for c in crons)
    assert all("#" not in c for c in crons)


def test_build_row_counts_the_crons_and_reports_the_schedule_trigger(monkeypatch):
    """Column I is the COUNT of cron entries; Trigger is 'schedule'."""
    from tools.gha_sheet_lastrun import build_row

    def runner(args):
        joined = " ".join(args)
        if "/contents/" in joined:
            return _contents_ok(args)
        return _runs_ok(args)

    monkeypatch.setattr(
        "tools.gha_sheet_lastrun.subprocess.run", _fake_gh(runner))
    row = build_row("test", "o/r", "test.yml")
    assert row["CronPattern"] == 2
    assert row["Trigger"] == "schedule"
    assert row["cron_expressions"] == "0 * * * *; 22 */6 * * *"


def test_workflow_crons_raises_api_unavailable_on_a_gh_failure(monkeypatch):
    """A non-404 gh failure is an error, not an empty string.

    It must not silently return "" (a lie about 'no crons') and it must not be
    swallowed into a blank column.
    """
    from tools.gha_sheet_lastrun import ApiUnavailable, workflow_crons

    def runner(args):
        return subprocess.CompletedProcess(
            args, 1, stdout="", stderr="gh: something broke\n")

    monkeypatch.setattr(
        "tools.gha_sheet_lastrun.subprocess.run", _fake_gh(runner))
    with pytest.raises(ApiUnavailable):
        workflow_crons("o/r", "test.yml")


def test_workflow_crons_treats_a_404_as_no_crons(monkeypatch):
    """A retired workflow file is a legitimate empty answer, like a 404 on runs."""
    from tools.gha_sheet_lastrun import workflow_crons

    def runner(args):
        return subprocess.CompletedProcess(
            args, 1, stdout="", stderr="gh: Not Found (HTTP 404)\n")

    monkeypatch.setattr(
        "tools.gha_sheet_lastrun.subprocess.run", _fake_gh(runner))
    assert workflow_crons("o/r", "gone.yml") == []


def test_workflow_crons_treats_empty_output_as_no_crons(monkeypatch):
    from tools.gha_sheet_lastrun import workflow_crons

    def runner(args):
        return subprocess.CompletedProcess(args, 0, stdout="  \n", stderr="")

    monkeypatch.setattr(
        "tools.gha_sheet_lastrun.subprocess.run", _fake_gh(runner))
    assert workflow_crons("o/r", "test.yml") == []


def test_workflow_crons_treats_malformed_base64_as_no_crons(monkeypatch):
    from tools.gha_sheet_lastrun import workflow_crons

    def runner(args):
        return subprocess.CompletedProcess(
            args, 0, stdout="!!!not base64!!!", stderr="")

    monkeypatch.setattr(
        "tools.gha_sheet_lastrun.subprocess.run", _fake_gh(runner))
    assert workflow_crons("o/r", "test.yml") == []


def test_build_row_leaves_cron_pattern_blank_when_the_api_is_unavailable(monkeypatch):
    """ApiUnavailable must degrade to a blank cell, never to a fake count."""
    from tools.gha_sheet_lastrun import build_row

    def runner(args):
        joined = " ".join(args)
        if "/contents/" in joined:
            return subprocess.CompletedProcess(
                args, 1, stdout="", stderr="gh: API rate limit exceeded\n")
        return _runs_ok(args)

    monkeypatch.setattr(
        "tools.gha_sheet_lastrun.subprocess.run", _fake_gh(runner))
    row = build_row("test", "o/r", "test.yml")
    assert row["CronPattern"] == ""
    assert row["Trigger"] == "schedule"
