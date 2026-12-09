"""The prose must not disagree with the anchor canon the gate enforces.

The canon moved twice in two days (BOND 2026-12-06, PC-09 2026-12-08) and only
``tools/ci_anchor_gate.py`` moved with it: 27 markdown occurrences still said
``PC-09 11.9 LAGS`` and zero said ``10.7``, while ``progress_strategy_review.md``
called the retired pair "canonical".  A reader who believes the prose either
reports a correct hub as wrong or restores 11.9 and turns the gate red for the
wrong reason.  These tests pin the three things that stop that:

  * every anchor assertion OUTSIDE docs/strategy_hub/updates/ equals the gate's
    CANONICAL value (and the check really bites when one is reverted);
  * every historical log in docs/strategy_hub/updates/ carries the superseded
    notice, so its pre-2026-12-08 values read as history, not as canon;
  * the gate prints AUTHORITY_CHANGED, so a stale prompt is visibly stale, and it
    rejects a retired value outright -- no "accept both" compatibility mode.
"""
from __future__ import annotations

import json
import pathlib
<<<<<<< HEAD
=======
import re
>>>>>>> origin/main
import subprocess
import sys

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools import anchor_prose_check as prose                 # noqa: E402
from tools import ci_anchor_gate as gate                     # noqa: E402

UPDATES = REPO_ROOT / "docs" / "strategy_hub" / "updates"
PROGRESS = REPO_ROOT / "progress_strategy_review.md"
GATE = REPO_ROOT / "tools" / "ci_anchor_gate.py"


@pytest.fixture(scope="module")
def repo_scan():
    return prose.check(str(REPO_ROOT))


def _kinds(violations, kind):
    return [v for v in violations if v["kind"] == kind]


def test_no_current_markdown_asserts_a_retired_anchor_value(repo_scan):
    violations, scanned = repo_scan
    assert scanned > 1000, "the scan did not walk the repo (found %d markdown files)" % scanned
    mismatches = _kinds(violations, "mismatch")
    assert mismatches == [], (
        "markdown asserts anchor values the gate does not hold: "
        + "; ".join("%s:%d %s %s != %s" % (v["path"], v["line"], v["anchor"], v["value"],
                                           v["canon"]) for v in mismatches))


def test_every_historical_anchor_log_carries_the_superseded_notice(repo_scan):
    """The 25 true entries stay; what changes is that they are *labelled* history."""
    violations, _ = repo_scan
    assert _kinds(violations, "missing_notice") == []
    logs = sorted(UPDATES.glob("*.md"))
    assert logs, "no docs/strategy_hub/updates/*.md found"
    for path in logs:
        text = path.read_text(encoding="utf-8")
        assert prose.carries_notice(text), (
            "%s records pre-canon anchor values with no superseded notice" % path.name)
<<<<<<< HEAD
        assert gate.AUTHORITY_CHANGED in text, (
            "%s does not date the supersession (AUTHORITY_CHANGED %s)"
            % (path.name, gate.AUTHORITY_CHANGED))
=======
        # Each log dates ITS OWN supersession ("before <date>"), which is the date the
        # canon held when that log was written. Requiring the CURRENT
        # AUTHORITY_CHANGED here would force every canon move to rewrite every
        # historical log - a churn tax that makes the history less honest, not more
        # (2026-12-09: the canon moved and 20+ logs would have needed a false date).
        assert re.search(r"before \d{4}-\d{2}-\d{2}", text), (
            "%s does not date the supersession its notice describes" % path.name)
>>>>>>> origin/main


def test_the_check_bites_when_a_current_file_is_reverted(tmp_path):
    """Reverting progress_strategy_review.md to 11.9 must fail, not pass quietly."""
    # Re-derive the pre-fix document from today's file without depending on its
    # line wrapping: swap each canonical stamp back for the retired one.
    reverted = PROGRESS.read_text(encoding="utf-8")
    reverted = (reverted
<<<<<<< HEAD
                .replace("PC-09 10.7 BEATS", "PC-09 11.9 LAGS")
=======
                .replace("PC-09 9.4 BEATS", "PC-09 11.9 LAGS")
>>>>>>> origin/main
                .replace("BOND_TLT_TREND −0.1 BEATS", "BOND_TLT_TREND 8.7 LAGS"))
    assert "PC-09 11.9 LAGS" in reverted and "BOND_TLT_TREND 8.7 LAGS" in reverted, (
        "the progress file no longer states both canon stamps, so the revert cannot be built")
    copy = tmp_path / "progress_strategy_review.md"
    copy.write_text(reverted, encoding="utf-8")

    violations, scanned = prose.check(str(tmp_path))
    assert scanned == 1
    offenders = {(v["anchor"], v["value"]) for v in _kinds(violations, "mismatch")}
    assert ("PC-09", "11.9") in offenders, offenders
    assert ("BOND_TLT_TREND", "8.7") in offenders, offenders


def test_the_same_retired_value_is_exempt_inside_a_labelled_log(tmp_path):
    """History is allowed to hold old numbers -- only when it says so."""
    logdir = tmp_path / "docs" / "strategy_hub" / "updates"
    logdir.mkdir(parents=True)
    body = ("# Cycle 9\n\nAnchors unchanged canonical (N07 8.6 LAGS, "
            "PC-09 11.9 LAGS, BOND_TLT_TREND 8.7 LAGS).\n")
    (logdir / "2026-12-06-log.md").write_text(body, encoding="utf-8")

    violations, _ = prose.check(str(tmp_path))
    assert [v["kind"] for v in violations] == ["missing_notice"], violations

    (logdir / "2026-12-06-log.md").write_text(
        "# Cycle 9\n\n" + prose.superseded_notice() + "\n" + body, encoding="utf-8")
    violations, _ = prose.check(str(tmp_path))
    assert violations == [], violations


def test_a_trade_count_beside_a_row_id_is_not_an_anchor_assertion(tmp_path):
    """`| PENNY | PC-09 | 154 / 11.27 / 4.27 |` is a count, not a stamp."""
    table = ("# Audit\n\n| class | id | n / mean / t |\n|---|---|---|\n"
             "| PENNY | PC-09 | 154 / 11.27 / 4.27 |\n"
             "| BOND | BOND_TLT_TREND | 21 / 2.60 / 1.03 |\n")
    (tmp_path / "audit.md").write_text(table, encoding="utf-8")
    violations, _ = prose.check(str(tmp_path))
    assert violations == [], violations


def test_progress_file_states_the_current_canon_and_names_the_authority():
    text = PROGRESS.read_text(encoding="utf-8")
<<<<<<< HEAD
    assert "PC-09 10.7 BEATS" in text
=======
    assert "PC-09 9.4 BEATS" in text
>>>>>>> origin/main
    assert "BOND_TLT_TREND −0.1 BEATS" in text
    assert "tools/ci_anchor_gate.py" in text
    assert "11.9" not in text, "the retired PC-09 stamp is back in the progress file"


def test_gate_prints_its_canon_changed_date():
    out = subprocess.run([sys.executable, str(GATE), "--print-canon"],
                         cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr
    doc = json.loads(out.stdout)
    assert doc["authority"] == "tools/ci_anchor_gate.py"
<<<<<<< HEAD
    assert doc["authority_changed"] == gate.AUTHORITY_CHANGED == "2026-12-08"
    assert doc["anchors"]["PC-09"]["bench"] == 10.7
=======
    assert doc["authority_changed"] == gate.AUTHORITY_CHANGED == "2026-12-09"
    assert doc["anchors"]["PC-09"]["bench"] == 9.4
>>>>>>> origin/main
    assert doc["anchors"]["BOND_TLT_TREND"]["bench"] == -0.1
    assert gate.AUTHORITY_CHANGED in gate.canon_banner()


def test_gate_rejects_a_hub_that_still_carries_the_retired_stamp(tmp_path):
    """No compatibility mode: 11.9 must fail the same way a missing row does."""
    def row(aid, bench, verdict):
        return {"id": aid, "benchmark": {"bench_ann_pct": bench, "verdict": verdict,
                                         "ann_method": "test", "overlapping_holds": False}}

    hub = {"strategies": [row("HERMES-N07", 8.6, "LAGS_BENCHMARK"),
                          row("PC-09", 11.9, "LAGS_BENCHMARK"),
                          row("BOND_TLT_TREND", -0.1, "BEATS_BENCHMARK"),
                          row("ETF-SWEEP-1", 9.0, "BEATS_BENCHMARK")]}
    path = tmp_path / "hub.json"
    path.write_text(json.dumps(hub), encoding="utf-8")
    out = subprocess.run([sys.executable, str(GATE), str(path)],
                         cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=120)
    assert out.returncode == 1, out.stdout
    assert "PC-09" in out.stdout and "MISMATCH" in out.stdout
    assert "GATE FAILURES DETECTED" in out.stdout
