"""Hold-clock alarm: fires once per new overrun, never on an unchanged count (offline)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

import hourly_lab_alarm as alarm  # noqa: E402


def _perf(tmp_path, breaches):
    p = tmp_path / "performance.json"
    p.write_text(json.dumps({"hold_clock": {
        "g1": {"breaches": 0, "hold_h": 30.0},
        "g2": {"breaches": breaches, "hold_h": 6.0},
    }}))
    return p


def _resolved(tmp_path, rows):
    p = tmp_path / "resolved.jsonl"
    p.write_text("".join(json.dumps(r) + "\n" for r in rows))
    return p


def _row(pid, hours, limit, book="g2", reason="TIME"):
    return {"pick_id": pid, "book": book, "family": "technical", "asset_class": "EQUITY",
            "hours": hours, "max_hold_h": limit, "exit_reason": reason}


def _run(tmp_path, perf, resolved, *extra):
    sys.argv = ["alarm", "--perf", str(perf), "--resolved", str(resolved),
                "--state", str(tmp_path / "state.json"), "--dry-run", *extra]
    return alarm.main()


def test_offenders_respect_each_rows_own_limit():
    rows = [_row("a", 5.9, 6.0), _row("b", 6.4, 6.0), _row("c", 2.0, 30.0, book="g1")]
    assert [r["pick_id"] for r in alarm.offenders(rows, "g2")] == ["b"]
    assert alarm.offenders(rows, "g1") == []


def test_no_alarm_when_the_count_does_not_increase(tmp_path, capsys):
    perf = _perf(tmp_path, 1)
    res = _resolved(tmp_path, [_row("b", 6.4, 6.0)])
    (tmp_path / "state.json").write_text(json.dumps({"breaches": {"g1": 0, "g2": 1}}))
    assert _run(tmp_path, perf, res) == 0
    assert "no new hold overruns" in capsys.readouterr().out


def test_new_overrun_publishes_the_offending_picks(tmp_path, capsys):
    perf = _perf(tmp_path, 2)
    res = _resolved(tmp_path, [_row("b", 6.4, 6.0), _row("c", 18.3, 6.0)])
    (tmp_path / "state.json").write_text(json.dumps({"breaches": {"g1": 0, "g2": 1}}))
    assert _run(tmp_path, perf, res) == 0
    out = capsys.readouterr().out
    assert "would publish notes/hourly-paper/" in out and "/alerts" in out
    assert "+1 new overrun(s), 2 total" in out
    assert "| c |" in out                      # the worst offender is listed
    assert "18.30" in out and "EQUITY" in out


def test_dry_run_does_not_advance_the_state(tmp_path, capsys):
    perf = _perf(tmp_path, 3)
    res = _resolved(tmp_path, [_row("b", 6.4, 6.0)])
    state = tmp_path / "state.json"
    state.write_text(json.dumps({"breaches": {"g1": 0, "g2": 1}}))
    _run(tmp_path, perf, res)
    assert json.loads(state.read_text())["breaches"] == {"g1": 0, "g2": 1}
