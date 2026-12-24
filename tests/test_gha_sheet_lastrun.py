"""Tests for tools/gha_sheet_lastrun.py (the Actions-sheet last-run writer).

The writer is deliberately offline-testable: it must never require Google
credentials, and the sheet's own column order is the contract being pinned.
"""
from __future__ import annotations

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
