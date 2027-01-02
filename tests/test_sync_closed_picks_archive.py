"""Tests for tools/sync_closed_picks_archive.py (#2870 archive persistence)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.sync_closed_picks_archive import append_rows, row_key  # noqa: E402


def _hot(path: Path, rows) -> Path:
    path.write_text(json.dumps(rows), encoding="utf-8")
    return path


def test_append_is_idempotent_and_dedupes_by_id_and_hash(tmp_path: Path):
    hot = _hot(tmp_path / "hot.json", [
        {"id": "a::BTC", "pnl_pct": 0.01},
        {"symbol": "XYZ", "pnl_pct": -0.02},
    ])
    archive = tmp_path / "closed_picks.archive.jsonl"

    added, total = append_rows(hot, archive)
    assert (added, total) == (2, 2)
    lines = archive.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2

    # Second run sees the same rows and adds nothing.
    added, total = append_rows(hot, archive)
    assert (added, total) == (0, 2)
    assert len(archive.read_text(encoding="utf-8").splitlines()) == 2

    # A new row with a known id is skipped; a new id is appended.
    hot2 = _hot(tmp_path / "hot2.json", [
        {"id": "a::BTC", "pnl_pct": 0.99},
        {"id": "b::ETH", "pnl_pct": 0.03},
    ])
    added, total = append_rows(hot2, archive)
    assert (added, total) == (1, 2)
    assert len(archive.read_text(encoding="utf-8").splitlines()) == 3


def test_row_key_prefers_id_then_dedup_key_then_hash():
    assert row_key({"id": "x", "dedup_key": "y"}) == "id:x"
    assert row_key({"dedup_key": "y"}) == "dk:y"
    assert row_key({"symbol": "BTC"}).startswith("h:")


def test_dict_wrapper_with_picks_is_supported(tmp_path: Path):
    hot = tmp_path / "hot.json"
    hot.write_text(json.dumps({"picks": [{"id": "p1"}]}), encoding="utf-8")
    archive = tmp_path / "a.jsonl"
    assert append_rows(hot, archive) == (1, 1)


def test_workflow_targets_external_archive_repo():
    wf = (ROOT / ".github" / "workflows" / "closed-picks-archive-sync.yml").read_text(
        encoding="utf-8"
    )
    assert "findtorontoevents_antigravity.ca-archive-2026-05-23" in wf
    assert "closed_picks_archive" in wf
    assert "tools/sync_closed_picks_archive.py" in wf
    assert "github.event.inputs" in wf or "workflow_dispatch" in wf
