#!/usr/bin/env python3
"""Guard for the shared provenance-gate definition (issue #2338).

tools/weekly_scorecard.py --strict calls provenance_resolver.gate_problems(st, picks, res).
That function was documented as extracted into the shared resolver but was never
defined, so the weekly gate recorded "module 'provenance_resolver' has no attribute
'gate_problems'" as a note and passed. These tests pin the exported signature and
the gate's pass/fail boundary, and that cmd_gate still exits the same way.
"""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
for p in (str(REPO), str(REPO / "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)

import provenance_resolver as pr  # noqa: E402


def _st(**kw):
    st = {"n_emitted": 0, "n_resolved": 0, "n_forward": 0, "pct_forward": None,
          "resolution_chain_ok": True}
    st.update(kw)
    return st


def _pick(seq, days_ago):
    created = datetime.now(timezone.utc) - timedelta(days=days_ago)
    return {"seq": seq, "created_at": created.isoformat()}


def test_gate_problems_is_exported_with_the_documented_shape():
    assert callable(pr.gate_problems)
    problems, verdict = pr.gate_problems(_st(), [], [])
    assert problems == [] and isinstance(verdict, str)


def test_nothing_emitted_passes():
    problems, verdict = pr.gate_problems(_st(), [], [])
    assert problems == []
    assert verdict.startswith("PASS")


def test_too_few_resolved_passes():
    picks = [_pick(i, 2) for i in range(5)]
    res = [{"pick_seq": i} for i in range(3)]
    problems, verdict = pr.gate_problems(
        _st(n_emitted=5, n_resolved=3, pct_forward=100.0), picks, res)
    assert problems == []
    assert verdict.startswith("PASS")


def test_low_pct_forward_is_a_problem_once_measurable():
    n = pr.MIN_RESOLVED
    picks = [_pick(i, 2) for i in range(n + 5)]
    res = [{"pick_seq": i} for i in range(n)]
    problems, _verdict = pr.gate_problems(
        _st(n_emitted=n + 5, n_resolved=n, pct_forward=80.0), picks, res)
    assert any("pct_forward" in p for p in problems), problems


def test_starved_resolver_is_a_problem_even_below_min_resolved():
    picks = [_pick(i, 60) for i in range(4)]
    problems, _verdict = pr.gate_problems(_st(n_emitted=4, n_resolved=0), picks, [])
    assert any("starved" in p for p in problems), problems


def test_cmd_gate_still_exits_1_on_low_pct_forward(monkeypatch, capsys):
    n = pr.MIN_RESOLVED
    picks = [_pick(i, 2) for i in range(n)]
    res = [{"pick_seq": i} for i in range(n)]
    st = _st(n_emitted=n, n_resolved=n, pct_forward=80.0)
    monkeypatch.setattr(pr, "compute_status", lambda: st)
    monkeypatch.setattr(pr, "read_jsonl",
                        lambda p: picks if Path(p) == Path(pr.PICKS) else res)
    assert pr.cmd_gate() == 1
    assert "GATE: FAIL" in capsys.readouterr().out
