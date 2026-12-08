"""A rule that cannot measure must still be a row on the hub, never a gap.

The bug this pins: tools/unblock_rules.py declares 7 rules, but the committed
docs/strategy_hub/submissions/buffy_unblocked.json carried 3. A rule that raised
was printed to stdout and skipped, so the four TLT-dependent bond rules (455
trades) left no trace in the artifact at all. tlt_bars() also built its panel
filename by hand instead of resolving it through tools/panel_paths.py, and read
`Date`/`open` against a file that spells them `date`/`close`.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import unblock_rules  # noqa: E402


def _rules(fn_for):
    """RULES with every implementation replaced by fn_for(rid)."""
    return [(rid, cls, name, note, fn_for(rid))
            for rid, cls, name, note, _fn in unblock_rules.RULES]


def test_the_artifact_keeps_every_declared_rule():
    assert len(unblock_rules.RULES) == 7  # the number the artifact must carry

    def boom():
        raise KeyError("open")

    doc, strategies = unblock_rules.run_rules(_rules(lambda rid: boom))
    assert len(doc["rules"]) == len(strategies) == len(unblock_rules.RULES)
    assert set(doc["rules"]) == {rid for rid, *_ in unblock_rules.RULES}
    for entry in doc["rules"].values():
        assert entry["status"] == "BLOCKED_ON_DATA"
        assert entry["stats"]["n"] == 0


def test_a_raising_rule_carries_its_error_instead_of_vanishing():
    def boom():
        raise KeyError("open")

    def empty():
        return []

    doc, strategies = unblock_rules.run_rules(
        _rules(lambda rid: boom if rid == "BD-02" else empty))
    # The single assertion that catches the whole class of bug.
    assert len(doc["rules"]) == len(unblock_rules.RULES)

    bad = doc["rules"]["BD-02"]
    assert bad["status"] == "BLOCKED_ON_DATA"
    assert bad["error"].startswith("KeyError") and "open" in bad["error"]

    rows = {s["id"]: s for s in strategies}
    assert len(rows) == len(unblock_rules.RULES)
    assert rows["BD-02"]["status"] == "BLOCKED_ON_DATA"
    assert rows["BD-02"]["evidence"]["n"] == 0
    assert rows["BD-02"]["evidence"]["error"] == bad["error"]
    assert rows["BD-02"]["error"] == bad["error"]

    # The other six still measure normally - one broken feed does not poison the run.
    for rid in doc["rules"]:
        if rid == "BD-02":
            continue
        assert doc["rules"][rid]["status"] == "OBSERVE"
        assert "error" not in rows[rid]


def test_panel_bars_reads_capitalised_and_lowercase_columns(tmp_path, monkeypatch):
    cap = tmp_path / "TLT_1d.csv"
    cap.write_text("Date,Adj Close,close,high,low,open,volume\n"
                   "2020-01-02 04:00:00,1,2,3,1,1.5,10\n"
                   "2020-01-03 04:00:00,1,4,5,1,3.5,10\n")
    monkeypatch.setattr(unblock_rules, "panel_file", lambda sym: str(cap))
    assert unblock_rules.panel_bars("TLT") == [("2020-01-02", 1.5, 2.0),
                                               ("2020-01-03", 3.5, 4.0)]


def test_panel_bars_trades_close_to_close_on_a_close_only_panel(tmp_path, monkeypatch):
    low = tmp_path / "TLT_1d.csv"
    low.write_text("date,close\n2020-01-02,2.0\n2020-01-03,4.0\n")
    monkeypatch.setattr(unblock_rules, "panel_file", lambda sym: str(low))
    assert unblock_rules.panel_bars("TLT") == [("2020-01-02", 2.0, 2.0),
                                               ("2020-01-03", 4.0, 4.0)]


def test_panel_bars_raises_when_the_panel_has_no_file(monkeypatch):
    """Missing feed must reach the hub as BLOCKED_ON_DATA, not as n=0 'no trades'."""
    monkeypatch.setattr(unblock_rules, "panel_file", lambda sym: None)
    with pytest.raises(FileNotFoundError):
        unblock_rules.panel_bars("TLT")


def test_overlap_guard_rejects_a_date_format_mismatch():
    bars = [("2020-01-02", 1.0, 1.0), ("2020-01-03", 1.0, 1.0)]
    with pytest.raises(ValueError, match="date formats differ"):
        unblock_rules._require_overlap(bars, {"2020-01-02 00:00:00": 1.0}, "T10Y2Y")
