#!/usr/bin/env python3
"""Deterministic tests for the integrity-gate invariants in tools/hub_flaw_audit.py.

Invariants 1, 3 and 4 are pure arithmetic over the two published artefacts, so they
are tested here on synthetic dicts: no 27 MB payload, no git, no network, no clock.

  1. ledger presence - a row claiming n>0 with no ledger trade, or a published n that
     disagrees with the ledger count;
  3. clustered statistic without a clock - a non-zero t built from one cluster;
  4. population identity - the closed trades the payload counts must be exactly the
     trade_ids trade_log.csv carries, with the same intraday / date_only / unknown split.

The point of the gate is that it names the delta rather than just failing, so most
assertions below check the message content, not only the count.

Run:
  python3 -m pytest tests/test_hub_flaw_audit_invariants.py -q
"""
import collections
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (ROOT, os.path.join(ROOT, "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import hub_flaw_audit as H  # noqa: E402


def row(rid, agent="zoo", n=3, t=2.5, clusters=3, stamps=None):
    """One hub strategy row carrying n closed trades."""
    stamps = stamps or ["intraday"] * n
    trades = [{"entry_ts": "2026-01-01T14:30:00", "exit_ts": "2026-01-02T14:30:00",
               "stamp": s} for s in stamps]
    return {"id": rid, "agent": agent,
            "evidence": {"n": n, "t": t, "n_clusters": clusters, "pf": 1.4,
                         "mean_net_pct": 0.1, "trades": trades}}


def csv_row(rid, idx, agent="zoo", stamp="intraday"):
    return {"trade_id": "%s:%s:%d" % (agent, rid, idx), "row_id": rid, "agent": agent,
            "entry_utc": "2026-01-01 14:30" if stamp == "intraday" else "2026-01-01 00:00",
            "stamp_kind": stamp}


def csv_for(rows):
    out = []
    for r in rows:
        for i, t in enumerate(r["evidence"]["trades"]):
            kind = "intraday" if "14:30" in str(t.get("entry_ts")) else "date_only"
            out.append(csv_row(r["id"], i, r.get("agent"), kind))
    return out


def hub_of(rows, tv=None):
    return {"generated_at": "2026-01-01T00:00:00Z",
            "timestamp_view": tv or H.population_identity(
                {"strategies": rows}, csv_for(rows)),
            "strategies": rows}


def kinds_view(rows, csv_rows):
    """timestamp_view as the renderer computes it from the payload."""
    c = collections.Counter(r["stamp_kind"] for r in csv_rows)
    return {"intraday_trades": c.get("intraday", 0),
            "date_only_trades": c.get("date_only", 0),
            "unknown_trades": c.get("unknown", 0)}


# --------------------------------------------------------------- invariant 4

def test_population_identity_passes_when_the_two_artifacts_agree():
    rows = [row("A", n=2), row("B", agent="hermes", n=2)]
    csv_rows = csv_for(rows)
    pop = H.population_identity(hub_of(rows, kinds_view(rows, csv_rows)), csv_rows)
    assert pop["ok"] is True
    assert pop["payload_trades"] == 4 == pop["csv_rows"]
    assert pop["missing_from_csv"] == 0
    assert pop["duplicate_ids"] == []


def test_population_identity_names_the_rows_whose_trades_never_reached_the_csv():
    """The real defect shape: a whole agent's trades counted but never exported."""
    rows = [row("KEPT", n=2), row("ABSENT", agent="hermes-ooshunt-nextgen", n=5)]
    csv_rows = csv_for([row("KEPT", n=2)])
    pop = H.population_identity({"strategies": rows}, csv_rows)
    assert pop["ok"] is False
    assert pop["missing_from_csv"] == 5
    assert pop["missing_by_row"] == {"ABSENT": 5}


def test_population_identity_detects_a_duplicated_trade_id():
    rows = [row("A", n=2)]
    csv_rows = csv_for(rows) + [csv_for(rows)[0]]
    pop = H.population_identity({"strategies": rows}, csv_rows)
    assert pop["duplicate_ids"] == ["zoo:A:0"]
    assert pop["ok"] is False


def test_population_identity_detects_ids_the_payload_does_not_carry():
    rows = [row("A", n=1)]
    csv_rows = csv_for(rows) + [csv_row("GHOST", 0)]
    pop = H.population_identity({"strategies": rows}, csv_rows)
    assert pop["extra_ids_not_in_payload"] == ["zoo:GHOST:0"]
    assert pop["ok"] is False


def test_population_identity_compares_the_stamp_split_not_just_the_total():
    """Equal totals with a different intraday/date_only split is still a defect."""
    rows = [row("A", n=1), row("B", n=1, stamps=["date_only"])]
    csv_rows = [csv_row("A", 0, stamp="date_only"), csv_row("B", 0, stamp="date_only")]
    tv = {"intraday_trades": 1, "date_only_trades": 1, "unknown_trades": 0}
    hub = {"strategies": rows, "timestamp_view": tv}
    pop = H.population_identity(hub, csv_rows)
    assert pop["payload_trades"] == pop["csv_rows"] == 2
    assert pop["ok"] is False
    assert pop["declared_kinds"]["intraday_trades"] == 1
    assert pop["csv_kinds"]["intraday"] == 0


# ----------------------------------------------------------------- the gate

def test_gate_is_clean_on_consistent_artifacts():
    rows = [row("A", n=2, t=3.1, clusters=2)]
    csv_rows = csv_for(rows)
    ledger = collections.Counter({"A": 2})
    gate, pop = H.gate_violations(hub_of(rows, kinds_view(rows, csv_rows)), ledger, csv_rows)
    assert gate == []
    assert pop["ok"] is True


def test_gate_flags_a_claim_with_no_ledger_behind_it():
    rows = [row("A", n=3)]
    csv_rows = csv_for(rows)
    gate, _ = H.gate_violations(hub_of(rows, kinds_view(rows, csv_rows)),
                                collections.Counter(), csv_rows)
    assert any("1 ledger-presence" in v and "A" in v for v in gate)


def test_gate_flags_a_published_n_that_disagrees_with_the_ledger():
    rows = [row("A", n=3)]
    csv_rows = csv_for(rows)
    gate, _ = H.gate_violations(hub_of(rows, kinds_view(rows, csv_rows)),
                                collections.Counter({"A": 2}), csv_rows)
    assert any("n != ledger count" in v and "n=3 ledger=2" in v for v in gate)


def test_gate_flags_a_clustered_t_built_from_one_cluster():
    rows = [row("A", n=3, t=2.4, clusters=1)]
    csv_rows = csv_for(rows)
    gate, _ = H.gate_violations(hub_of(rows, kinds_view(rows, csv_rows)),
                                collections.Counter({"A": 3}), csv_rows)
    assert any("3 clustered-t-without-clock" in v and "A" in v for v in gate)


def test_gate_flags_a_population_gap_and_names_the_worst_rows():
    rows = [row("KEPT", n=1), row("LOST", n=4)]
    csv_rows = csv_for([row("KEPT", n=1)])
    gate, _ = H.gate_violations(hub_of(rows, kinds_view(rows, csv_rows)),
                                collections.Counter({"KEPT": 1, "LOST": 4}), csv_rows)
    gap = [v for v in gate if "4 population-identity" in v]
    assert len(gap) == 1, gate
    assert "4 trade(s)" in gap[0] and "LOST x4" in gap[0]


def test_gate_reports_the_stamp_split_only_when_the_populations_already_agree():
    """A missing trade explains a kind-count difference; report one defect, not two."""
    rows = [row("A", n=2)]
    csv_rows = csv_for([row("A", n=1)])
    gate, _ = H.gate_violations(hub_of(rows, kinds_view(rows, csv_for(rows))),
                                collections.Counter({"A": 2}), csv_rows)
    assert len([v for v in gate if "4 population-identity" in v]) == 1


def test_gate_skips_invariant_4_when_no_trade_log_is_supplied():
    rows = [row("A", n=3)]
    gate, pop = H.gate_violations(hub_of(rows, kinds_view(rows, [])),
                                  collections.Counter({"A": 3}), None)
    assert pop is None
    assert not any("4 population-identity" in v for v in gate)
