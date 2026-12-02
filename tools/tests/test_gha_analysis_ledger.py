"""Tests for tools/gha_analysis_ledger.py.

The ledger's job is to stop a second agent spending 1,200 API calls on data the
first one already pulled. That only works if `have` is trustworthy: it must
report stale entries as stale and never lose a line.
"""

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools import gha_analysis_ledger as led  # noqa: E402


def test_record_appends_and_never_rewrites(tmp_path):
    ledger = str(tmp_path / "l.jsonl")
    led.record({"kind": "runs", "repo": "a/b", "calls": 4}, ledger)
    led.record({"kind": "runs", "repo": "a/b", "calls": 2}, ledger)

    entries = led.load(ledger)
    assert [e["calls"] for e in entries] == [4, 2]
    assert len(Path(ledger).read_text().splitlines()) == 2


def test_record_hashes_the_artifact(tmp_path):
    ledger = str(tmp_path / "l.jsonl")
    artifact = tmp_path / "out.json"
    artifact.write_text('{"ok": true}')

    entry = led.record({"kind": "analysis", "artifact": str(artifact)}, ledger)

    assert entry["artifact_exists"] is True
    assert len(entry["artifact_sha256_16"]) == 16


def test_missing_artifact_is_recorded_not_hidden(tmp_path):
    ledger = str(tmp_path / "l.jsonl")
    entry = led.record({"kind": "logs", "artifact": str(tmp_path / "gone.zip")}, ledger)
    assert entry["artifact_exists"] is False
    assert entry["artifact_sha256_16"] is None


def test_have_reports_recent_entry(tmp_path, capsys):
    ledger = str(tmp_path / "l.jsonl")
    led.record({"kind": "runs", "repo": "a/b", "calls": 4}, ledger)

    code = led.main(["--ledger", ledger, "have", "--kind", "runs", "--repo", "a/b",
                     "--max-age-min", "60"])

    assert code == 0
    out = capsys.readouterr().out
    assert "runs" in out and "a/b" in out


def test_have_reports_stale_entry_as_missing(tmp_path, capsys):
    ledger = str(tmp_path / "l.jsonl")
    old = (datetime.now(timezone.utc) - timedelta(hours=5)).isoformat(timespec="seconds")
    led.record({"kind": "runs", "repo": "a/b", "ts": old}, ledger)

    code = led.main(["--ledger", ledger, "have", "--kind", "runs", "--max-age-min", "60"])

    assert code == 3
    assert "fetch it" in capsys.readouterr().out


def test_have_ignores_a_different_repo(tmp_path):
    ledger = str(tmp_path / "l.jsonl")
    led.record({"kind": "runs", "repo": "a/b"}, ledger)
    assert led.main(["--ledger", ledger, "have", "--repo", "c/d"]) == 3


def test_corrupt_line_does_not_destroy_the_ledger(tmp_path):
    ledger = tmp_path / "l.jsonl"
    ledger.write_text('{"kind": "runs", "calls": 1}\nnot json at all\n{"kind": "logs"}\n')

    entries = led.load(str(ledger))

    assert [e["kind"] for e in entries] == ["runs", "logs"]


def test_summary_totals_calls_and_latest(tmp_path):
    entries = [
        {"kind": "runs", "calls": 4, "ts": "2026-12-02T05:00:00+00:00"},
        {"kind": "runs", "calls": 6, "ts": "2026-12-02T06:00:00+00:00"},
        {"kind": "logs", "calls": 1, "ts": "2026-12-02T04:00:00+00:00"},
    ]
    s = led.summary(entries)
    assert s["calls_spent"] == 11
    assert s["by_kind"] == {"runs": 2, "logs": 1}
    assert s["latest"]["runs"]["calls"] == 6


def test_have_finds_an_entry_written_with_the_other_vocabulary(tmp_path, capsys):
    """The repo already holds entries using recorded_at/recorded_by/workflow."""
    ledger = tmp_path / "l.jsonl"
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    ledger.write_text(json.dumps({
        "kind": "log", "recorded_at": now, "recorded_by": "unknown",
        "workflow": "signal-recorder", "run_id": "46810000000",
        "artifact": "reports/x.md"}) + "\n")

    code = led.main(["--ledger", str(ledger), "have", "--kind", "log", "--max-age-min", "60"])

    assert code == 0
    assert "signal-recorder" in capsys.readouterr().out


def test_cli_accepts_the_kinds_already_in_the_ledger(tmp_path):
    ledger = str(tmp_path / "l.jsonl")
    for kind in ("latest", "log", "runs"):
        assert led.main(["--ledger", ledger, "record", "--kind", kind]) == 0
    assert len(led.load(ledger)) == 3


def test_scope_matches_workflow_and_run_id(tmp_path):
    entries = [{"kind": "log", "workflow": "signal-recorder", "run_id": "77",
                "recorded_at": "2026-12-02T06:00:00+00:00"}]
    assert led.find(entries, scope="signal-recorder")
    assert led.find(entries, scope="77")
    assert not led.find(entries, scope="unrelated")


def test_markdown_status_documents_the_protocol(tmp_path):
    ledger = str(tmp_path / "l.jsonl")
    led.record({"kind": "runs", "repo": "a/b", "calls": 4, "artifact": "/tmp/x.json"}, ledger)
    entries = led.load(ledger)
    md = led._md(entries)
    assert "GHA analysis ledger" in md
    assert "have --kind" in md
    assert "5 API" not in md  # no invented totals
