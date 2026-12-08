#!/usr/bin/env python3
"""One ladder, not two: the remint tool's rung must be the generator's rung.

The defect these pin
--------------------
`docs/strategy_hub/cluster_count_recompute.json` reported 86 rows whose "ladder
rung changes" after the entry-date cluster fix re-minted `t`. Only 13 of them had
a changed `n_clusters`: the other 73 carried an IDENTICAL `t_before`/`t_after`,
60 of them "moved up" and 11 reached PROVEN. A rung cannot move on unchanged
statistics.

`tools/remint_hub_clusters.py` called `strategy_hub.ladder(n, mean, t, pf)`
directly and compared that to the row's published STATUS. Neither half of that is
the generator's policy:

  1. `ladder()` is uncapped. The hub publishes `ladder_of()`, which caps
     FORWARD/PROVEN at CANDIDATE on non-paper evidence and at OBSERVE for a
     family-proxy measurement;
  2. `ladder()` reads its PROVEN hurdle from the module global TRIAL_COUNT, which
     is 0 in a fresh process - so `max(3.0, trial_hurdle(0))` silently restores
     the retired fixed 3.0 threshold instead of this board's ~3.30;
  3. a rung is not a verdict: the DSR/PBO gate, the out-of-sample split, the
     staleness pass and the quarantine registry all run after the ladder, so
     "rung != published status" is gate behaviour, not drift.

Run:
  python -m pytest tests/test_remint_ladder_parity.py -q
"""
import copy
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (ROOT, os.path.join(ROOT, "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import strategy_hub as SH           # noqa: E402
import remint_hub_clusters as RM    # noqa: E402
import hub_ladder_drift_audit as AU  # noqa: E402

HUB = os.path.join(ROOT, "docs", "strategy_hub", "strategies_hub.json")
PAPER = ("PAPER_FORWARD", "LIVE_PAPER")


@pytest.fixture(scope="module")
def hub_rows():
    with open(HUB, encoding="utf-8") as fh:
        return json.load(fh)["strategies"]


def ledger_rows(rows):
    return [r for r in rows if ((r.get("evidence") or {}).get("trades") or [])]


def reference_rung(row, hurdle):
    """The generator's published rung, re-derived here WITHOUT calling ladder_of.

    Deliberately an independent implementation of the documented policy: if the
    tool re-implements (or forgets) one of these caps, this disagrees.
    """
    ev = row.get("evidence") or {}
    fw = ev.get("forward") or {}
    if ((fw.get("n") or 0) >= 100 and (fw.get("mean_net_pct") or 0) > 0
            and (fw.get("t") or 0) >= 2 and (fw.get("pf") or 0) >= 1.2):
        return "FORWARD"
    n = ev.get("n") or 0
    if not n:
        return "OBSERVE"
    if not isinstance(ev.get("mean_net_pct"), (int, float)):
        return "ACCUMULATING"
    st = SH.ladder(n, ev["mean_net_pct"], ev.get("t"), ev.get("pf"), hurdle=hurdle)
    if st in ("FORWARD", "PROVEN") and str(row.get("tier") or "").upper() not in PAPER:
        st = "CANDIDATE"
    if str(ev.get("measure_note") or "").startswith("family-proxy"):
        st = "OBSERVE"
    return st


# --------------------------------------------------------------------- (1)
def test_the_tool_binds_the_board_multiplicity_before_reading_the_ladder(hub_rows):
    """An unbound tool scores every row against the retired 3.0 PROVEN floor."""
    trials, hurdle = RM.bind_board_trial_count(hub_rows)
    assert trials == len(ledger_rows(hub_rows)) >= 200
    assert hurdle == pytest.approx(max(3.0, SH.trial_hurdle(trials)))
    assert hurdle > 3.2, "the board's hurdle must be stricter than the 3.0 floor"
    # a PROVEN-shaped statistic at t=3.10 must NOT be PROVEN on this board
    assert SH.ladder(400, 1.0, 3.10, 1.4, hurdle=hurdle) == "FORWARD"
    assert SH.ladder(400, 1.0, 3.10, 1.4, hurdle=3.0) == "PROVEN"


# --------------------------------------------------------------------- (2)
def test_rung_matches_the_generator_on_every_published_row(hub_rows):
    """The parity check: tool rung == generator rung on identical inputs."""
    rows = ledger_rows(hub_rows)
    _trials, hurdle = RM.bind_board_trial_count(rows)
    disagree = []
    for row in rows:
        want = reference_rung(row, hurdle)
        got = RM.ladder_rung(row)
        if got != want:
            disagree.append((row.get("id"), got, want))
    assert disagree == [], "%d/%d rows disagree: %s" % (
        len(disagree), len(rows), disagree[:8])


def test_the_audit_agrees_with_the_tool_on_every_rung(hub_rows):
    """Three call sites, one ladder: audit, tool and reference all agree."""
    rows = ledger_rows(hub_rows)
    _trials, hurdle = RM.bind_board_trial_count(rows)
    bad = [(r.get("id"), AU.generator_rung(r), RM.ladder_rung(r))
           for r in rows if AU.generator_rung(r) != RM.ladder_rung(r)]
    assert bad == [], bad[:8]
    bad_ref = [(r.get("id"), AU.generator_rung(r), reference_rung(r, hurdle))
               for r in rows if AU.generator_rung(r) != reference_rung(r, hurdle)]
    assert bad_ref == [], bad_ref[:8]


# --------------------------------------------------------------------- (3)
def test_backtest_evidence_cannot_reach_forward_or_proven(hub_rows):
    """The cap the old report skipped, on a synthetic PROVEN-shaped row."""
    row = {"id": "SYNTH", "tier": None,
           "evidence": {"n": 500, "mean_net_pct": 2.0, "t": 5.0, "pf": 2.0,
                        "trades": [{"entry_ts": "2024-01-02T14:30:00",
                                    "net_pct": 2.0, "tier": "BACKTEST"}]}}
    tb = {"n": 500, "t": 5.0, "t_exact": 5.0, "mean_net_pct": 2.0}
    status, rung, _fals = RM.t_dependent_status(row, tb)
    assert rung == "CANDIDATE"
    assert status == "CANDIDATE"
    # and the same row on paper-forward evidence legitimately reaches PROVEN
    row["tier"] = "PAPER_FORWARD"
    _status, rung, _fals = RM.t_dependent_status(row, tb)
    assert rung == "PROVEN"


def test_a_family_proxy_is_capped_at_observe():
    row = {"id": "SYNTH-PROXY", "tier": "PAPER_FORWARD",
           "evidence": {"n": 500, "mean_net_pct": 2.0, "t": 5.0, "pf": 2.0,
                        "measure_note": "family-proxy: one cell of a 146-cell sweep",
                        "trades": [{"entry_ts": "2024-01-02T14:30:00",
                                    "net_pct": 2.0, "tier": "PAPER_FORWARD"}]}}
    tb = {"n": 500, "t": 5.0, "t_exact": 5.0, "mean_net_pct": 2.0}
    status, rung, _fals = RM.t_dependent_status(row, tb)
    assert rung == "OBSERVE"
    assert status == "OBSERVE"


# --------------------------------------------------------------------- (4)
def _hub_with(status, ev):
    return {"strategies": [{"id": "SYNTH-DRIFT", "name": "synthetic", "status": status,
                            "tier": "BACKTEST", "evidence": ev}]}


def test_rung_move_needs_the_statistics_to_move():
    """The 69-row shape: `distinct_entry_dates` is repaired, `t` is identical.

    The old report counted this as a ladder rung change because it compared the
    rung to the STATUS. The tool must report rung_moves_t_only = False and leave
    the published status alone.
    """
    trades = [{"entry_date": "2024-01-0%d" % (i + 2), "net_pct": v, "tier": "BACKTEST"}
              for i, v in enumerate((1.0, -0.5, 2.0))]
    tb = SH.cluster_t_block(trades)
    # published statistics are already the reminted ones; only the cluster COUNT
    # is wrong (the shipped defect: n_clusters=1 over three distinct dates)
    ev = {"n": tb["n"], "mean_net_pct": tb["mean_net_pct"], "pf": 2.0,
          "t": tb["t"], "n_clusters": 1, "distinct_entry_dates": 1,
          "trades": trades}
    hub = _hub_with("OBSERVE", ev)
    before = copy.deepcopy(hub)
    rows, _violations = RM.remint(hub, apply=False, verbose=False)
    assert len(rows) == 1
    r = rows[0]
    assert "t" not in r["changed_keys"], r["changed_keys"]   # t did not move
    assert r["t_before"] == r["t_after"]
    assert r["rung_moves_t_only"] is False
    assert r["ladder_rung_published"] == r["ladder_rung_t_only"]
    assert hub == before                                   # nothing applied


def test_a_recovered_t_that_crosses_a_threshold_is_a_rung_move():
    """The control: when `t` really moves, the rung move is reported."""
    trades = [{"entry_date": "2024-01-0%d" % (i + 2), "net_pct": v, "tier": "BACKTEST"}
              for i, v in enumerate((3.0, 3.2, 2.9, 3.1, 3.3, 3.0, 2.8, 3.4,
                                     3.0, 2.9, 3.2, 3.1, 3.0, 3.3, 2.9, 3.2,
                                     3.1, 3.0, 3.3, 2.8, 3.4, 3.0, 2.9, 3.2,
                                     3.1, 3.0, 3.3, 2.9, 3.2, 3.1, 3.0, 3.0))]
    ev = {"n": 32, "mean_net_pct": 3.1, "pf": 99.0, "t": None,
          "n_clusters": 1, "distinct_entry_dates": 1, "trades": trades}
    hub = _hub_with("OBSERVE", ev)
    rows, _violations = RM.remint(hub, apply=False, verbose=False)
    assert len(rows) == 1
    r = rows[0]
    assert r["t_before"] is None and r["t_after"] is not None
    assert r["rung_moves_t_only"] is True
    assert r["ladder_rung_published"] == "ACCUMULATING"
    assert r["ladder_rung_t_only"] == "CANDIDATE"


# --------------------------------------------------------------------- (5)
def test_no_published_row_reaches_proven(hub_rows):
    """The board has no PROVEN row and must not gain one from a reporting tool."""
    rows = ledger_rows(hub_rows)
    RM.bind_board_trial_count(rows)
    proven = [(r.get("id"), RM.ladder_rung(r)) for r in rows
              if RM.ladder_rung(r) == "PROVEN"]
    assert proven == [], proven


def test_the_published_board_publishes_no_forward_or_proven(hub_rows):
    """Guard the other direction: the tier cap is what keeps the board honest."""
    statuses = {r.get("status") for r in hub_rows}
    assert "PROVEN" not in statuses
    assert "FORWARD" not in statuses


# --------------------------------------------------------------------- (6)
def test_the_report_separates_rung_moves_from_gate_behaviour():
    """End to end on the published hub: no false rung moves, gates named."""
    with open(HUB, encoding="utf-8") as fh:
        hub = json.load(fh)
    rows, _violations = RM.remint(hub, apply=False, verbose=False)
    # The in-tree hub has already been reminted, so only genuine changes appear;
    # every reported rung move must be backed by a t that actually moved.
    for r in rows:
        if r["rung_moves_t_only"]:
            assert r["t_before"] != r["t_after"]
    # and the rung is never above what the generator publishes for these stats
    bad = [r["id"] for r in rows if r["ladder_rung_t_only"] == "PROVEN"]
    assert bad == [], bad
