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
