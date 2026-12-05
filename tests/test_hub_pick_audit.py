#!/usr/bin/env python3
"""Deterministic tests for tools/hub_pick_audit.py (the strategy-hub pick audit).

Every test is built on synthetic in-memory rows: no CSV, no network, no MySQL,
no clock. The point of the suite is to pin the three behaviours the audit page's
credibility rests on, so a future edit cannot quietly change what a published
number means:

  1. stats() clusters on the ENTRY DATE (six symbols opened the same day are one
     bet), so the clustered t must come out below the trade-level t.
  2. dup_flags() counts a trade as a duplicate on outcome-bearing fields only,
     and deliberately ignores trade_id.
  3. ladder_recheck() re-derives the status word with the generator's OWN
     ladder()/ladder_of(), separates hub-managed states from real
     contradictions, and reports the rung the row would hold if the ladder read
     this audit's deduped, clustered numbers.

Run:
  python3 -m pytest tests/test_hub_pick_audit.py -q
"""
import csv
import json
import math
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (ROOT, os.path.join(ROOT, "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import hub_pick_audit as A  # noqa: E402


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def trade(row_id="X-01", symbol="SPY", entry="2026-01-01T14:30:00Z",
          exit_utc="2026-01-05T20:00:00Z", side="LONG", gross=1.0, net=0.9,
          reason="target", hold=4.0, trade_id=None):
    return {"trade_id": trade_id, "row_id": row_id, "agent": "zoo", "row": "t",
            "symbol": symbol, "side": side, "entry_utc": entry,
            "entry_et": "2026-01-01 09:30", "exit_utc": exit_utc,
            "exit_et": "2026-01-05 15:00", "hold_days": hold,
            "gross_pct": gross, "net_pct": net, "cost_bps_rt": 10.0,
            "exit_reason": reason, "tier": "BACKTEST", "stamp_kind": "utc"}


def day_trades(n_days, per_day, base=1.0, spread=1.0):
    """n_days entry dates, `per_day` symbols each, deterministic returns.

    Within a date every symbol has the SAME net, which is the cleanest way to
    force the clustering effect: replicating each daily observation k times
    leaves the mean and sd unchanged but multiplies the iid t by sqrt(k).
    """
    out = []
    for d in range(n_days):
        day = "2026-%02d-%02dT14:30:00Z" % (d // 28 + 1, d % 28 + 1)
        val = base + spread * ((d % 3) - 1)          # cycles: 0.0, 1.0, 2.0
        for i in range(per_day):
            out.append(trade(symbol="S%d" % i, entry=day, gross=val, net=val))
    return out


def hub_row(rid="T-01", status="CANDIDATE", tier="BACKTEST", n=120,
            mean=0.4, t=2.2, pf=1.3, **kw):
    row = {"id": rid, "name": rid, "asset_class": "EQUITY", "status": status,
           "tier": tier, "evidence": {"n": n, "mean_net_pct": mean, "t": t,
                                      "pf": pf, "t_source": "trade_level"}}
    ev = row["evidence"]
    for key in ("measure_note", "forward", "trades", "t_source"):
        if key in kw:
            ev[key] = kw.pop(key)
    row.update(kw)
    return row


# --------------------------------------------------------------------------
# import contract
# --------------------------------------------------------------------------
def test_ladder_is_imported_not_reimplemented():
    """The audit must reuse the generator's ladder, never its own thresholds."""
    assert A.LADDER_IMPORT_ERROR is None, A.LADDER_IMPORT_ERROR
    assert A.LADDER_SRC == "tools/strategy_hub.py:ladder_of()"
    assert A.LADDER_OF is not None and A.LADDER is not None
    # and it really is the hub's object, not a local copy
    import strategy_hub as H
    assert A.LADDER is H.ladder and A.LADDER_OF is H.ladder_of


def test_hub_managed_states_are_declared_outside_the_ladder():
    assert set(A.HUB_MANAGED).isdisjoint(A.LADDER_STATES)
    assert A.LADDER_STATES == ("PROVEN", "FORWARD", "CANDIDATE", "ACCUMULATING",
                               "OBSERVE", "ELIMINATED")


# --------------------------------------------------------------------------
# stats(): entry-date clustering is the whole point
# --------------------------------------------------------------------------
def test_stats_empty_has_no_inventions():
    assert A.stats([]) == {"n": 0}


def test_stats_skips_missing_net_and_cannot_test_one_point():
    """net_pct is already coerced by load_csv()/_f(); stats() only skips None."""
    rows = [trade(net=None), trade(net=1.0)]
    s = A.stats(rows)
    assert s["n"] == 1 and s["n_clusters"] == 1
    assert s["mean_net_pct"] == 1.0 and s["win_rate"] == 100.0
    assert s["t"] is None and s["t_clustered"] is None   # one point, no test
    assert A._f("nope") is None     # that coercion is _f()'s job


def test_stats_clusters_on_entry_date_not_trade():
    """Same calendar day at different times is ONE cluster."""
    rows = [trade(entry="2026-01-01T09:30:00Z"),
            trade(entry="2026-01-01T15:45:00Z"),
            trade(entry="2026-01-02T11:00:00Z")]
    assert A.stats(rows)["n_clusters"] == 2


def test_stats_clustered_t_is_lower_than_trade_level_t():
    """6 symbols per day: the iid t is inflated by ~sqrt(6)."""
    rows = day_trades(60, per_day=6)
    s = A.stats(rows)
    assert s["n"] == 360 and s["n_clusters"] == 60
    assert s["t"] is not None and s["t_clustered"] is not None
    assert s["t_clustered"] < s["t"], (s["t_clustered"], s["t"])
    # With every date's symbols sharing one net, the two t's differ only by the
    # ddof of each sample, so the inflation is exactly sqrt((n-1)/(k-1)) --
    # a hair over sqrt(per_day). Pin the closed form, not a vague inequality.
    expect = math.sqrt((s["n"] - 1) / (s["n_clusters"] - 1))
    assert s["t"] / s["t_clustered"] == pytest.approx(expect, rel=1e-3)
    assert expect > math.sqrt(6)


def test_stats_profit_factor_and_sign_convention():
    rows = [trade(net=2.0), trade(net=-1.0), trade(net=0.0)]
    s = A.stats(rows)
    assert s["pf"] == 2.0                       # 2.0 gross wins / 1.0 losses
    assert s["win_rate"] == pytest.approx(33.3)  # 0.0 is not a win


def test_stats_no_losses_means_no_profit_factor():
    s = A.stats([trade(net=1.0), trade(net=2.0)])
    assert s["pf"] is None


# --------------------------------------------------------------------------
# halves(): split-half on the row's own exported history
# --------------------------------------------------------------------------
def test_halves_refuses_thin_samples():
    assert A.halves(day_trades(10, per_day=1)) is None       # < 20 points
    # 24 points but 20 of them on one date -> one side has < 10
    rows = [trade(entry="2026-01-01T14:00:00Z", net=1.0) for _ in range(20)]
    rows += [trade(entry="2026-02-%02dT14:00:00Z" % (i + 1), net=1.0)
             for i in range(4)]
    assert A.halves(rows) is None


def test_halves_detects_sign_flip():
    good = [trade(entry="2026-01-%02dT14:00:00Z" % (i + 1), net=1.0)
            for i in range(12)]
    bad = [trade(entry="2026-02-%02dT14:00:00Z" % (i + 1), net=-1.0)
           for i in range(12)]
    h = A.halves(good + bad)
    assert h is not None and h["sign_stable"] is False
    assert h["first"]["mean"] > 0 > h["second"]["mean"]
    assert h["cut"] >= "2026-02-01"


def test_halves_stable_when_both_sides_positive():
    rows = [trade(entry="2026-0%d-%02dT14:00:00Z" % (i // 28 + 1, i % 28 + 1),
                  net=1.0 + (i % 3)) for i in range(24)]
    h = A.halves(rows)
    assert h is not None and h["sign_stable"] is True
    assert h["first"]["n"] >= 10 and h["second"]["n"] >= 10


# --------------------------------------------------------------------------
# dup_flags(): outcome-bearing fields only
# --------------------------------------------------------------------------
def test_dup_flags_ignores_trade_id():
    """Two records of the same trade with different trade_ids are ONE trade."""
    a = trade(trade_id="T-01-0")
    b = trade(trade_id="T-01-1")
    assert A.dup_flags([a, b]) == 2
    assert a["dup_of"] == 2 and b["dup_of"] == 2


def test_dup_flags_separates_different_outcomes():
    a = trade(net=0.9)
    b = trade(net=0.8)                       # different net_pct
    c = trade(symbol="QQQ")                  # different symbol
    d = trade(exit_utc="2026-01-06T20:00:00Z")
    assert A.dup_flags([a, b, c, d]) == 0
    assert all(t["dup_of"] == 1 for t in (a, b, c, d))


def test_dup_flags_counts_three_occurrences():
    rows = [trade(), trade(), trade()]
    assert A.dup_flags(rows) == 3
    assert rows[0]["dup_of"] == 3


def test_dup_fields_exclude_trade_id():
    assert "trade_id" not in A.DUP_FIELDS
    assert set(A.DUP_FIELDS) <= set(trade().keys())


# --------------------------------------------------------------------------
# price_return_check(): the printed prices must reproduce the printed return
# --------------------------------------------------------------------------
def test_price_check_reconciles_long_and_short():
    rows = [hub_row("OK-01", trades=[
        {"entry_px": 100.0, "exit_px": 110.0, "gross_pct": 10.0, "side": "LONG"},
        {"entry_px": 100.0, "exit_px": 90.0, "gross_pct": 10.0, "side": "SHORT"},
    ])]
    per_row, tot, bad, spread = A.price_return_check(rows)
    assert per_row == {} and tot == 2 and bad == 0
    assert spread["checked"] == 2 and spread["unreconciled"] == 0
    assert spread["median_gap_pp"] is None


def test_price_check_flags_unreconciled_return():
    rows = [hub_row("BAD-01", trades=[
        {"entry_px": 100.0, "exit_px": 110.0, "gross_pct": 10.0, "side": "LONG"},
        {"entry_px": 100.0, "exit_px": 110.0, "gross_pct": 12.0, "side": "LONG"},
    ])]
    per_row, tot, bad, spread = A.price_return_check(rows)
    assert tot == 2 and bad == 1
    assert per_row["BAD-01"] == {"checked": 2, "unreconciled": 1,
                                 "worst_gap_pp": 2.0}
    assert spread["max_gap_pp"] == 2.0 and spread["median_gap_pp"] == 2.0


def test_price_check_skips_rows_without_prices():
    rows = [hub_row("GAP-01", trades=[
        {"entry_px": None, "exit_px": 110.0, "gross_pct": 10.0},
        {"entry_px": 0.0, "exit_px": 110.0, "gross_pct": 10.0},
        {"entry_px": 100.0, "exit_px": 110.0, "gross_pct": None},
    ])]
    per_row, tot, bad, spread = A.price_return_check(rows)
    assert (tot, bad, per_row) == (0, 0, {})


# --------------------------------------------------------------------------
# ladder_recheck(): the generator's own ladder, three questions kept apart
# --------------------------------------------------------------------------
def test_ladder_recheck_agreement_is_not_a_finding():
    r = A.ladder_recheck(hub_row("A-01", status="CANDIDATE"))
    assert r["kind"] == "evidence"
    assert r["recomputed"] == "CANDIDATE" and r["conflict"] is False
    assert r["rung_drop"] is False


def test_ladder_recheck_hub_managed_is_not_a_contradiction():
    for status in A.HUB_MANAGED:
        r = A.ladder_recheck(hub_row("M-01", status=status, n=0, mean=None,
                                     t=None, pf=None))
        assert r["kind"] == "hub_managed", status
        assert r["conflict"] is False, status


def test_ladder_recheck_zero_evidence_is_no_evidence():
    r = A.ladder_recheck(hub_row("N-01", status="OBSERVE", n=0, mean=None,
                                 t=None, pf=None))
    assert r["kind"] == "no_evidence"
    assert r["recomputed"] == "OBSERVE" and r["conflict"] is False


def test_ladder_recheck_flags_real_contradiction():
    """Published PROVEN on 10 trades: the generator's ladder says ACCUMULATING."""
    r = A.ladder_recheck(hub_row("P-01", status="PROVEN", n=10, mean=0.1,
                                 t=0.4, pf=1.1))
    assert r["kind"] == "evidence"
    assert r["recomputed"] == "ACCUMULATING" and r["conflict"] is True


def test_ladder_recheck_backtest_forward_rung_is_capped():
    """n=120/t=2.2/pf=1.3 ladders to FORWARD, but BACKTEST evidence caps it."""
    row = hub_row("C-01", status="CANDIDATE")
    assert A.LADDER(120, 0.4, 2.2, 1.3) == "FORWARD"
    assert A.ladder_recheck(row)["recomputed"] == "CANDIDATE"
    out = A.ladder_recheck(row, audit_stats={"n": 120, "mean_net_pct": 0.4,
                                             "t_clustered": 2.2, "pf": 1.3})
    assert out["on_audit_evidence"] == "CANDIDATE"
    # a PAPER_FORWARD row is allowed to keep the rung
    fw = A.ladder_recheck(hub_row("C-02", tier="PAPER_FORWARD"),
                          audit_stats={"n": 120, "mean_net_pct": 0.4,
                                       "t_clustered": 2.2, "pf": 1.3})
    assert fw["on_audit_evidence"] == "FORWARD"


def test_ladder_recheck_rung_drop_on_clustered_t():
    """Deduped + clustered evidence must be able to cost a row its rung."""
    out = A.ladder_recheck(
        hub_row("D-01", status="CANDIDATE"),
        audit_stats={"n": 120, "mean_net_pct": 0.4, "t_clustered": 1.1,
                     "pf": 1.3})
    assert out["recomputed"] == "CANDIDATE"
    assert out["on_audit_evidence"] == "ACCUMULATING"
    assert out["rung_drop"] is True


def test_ladder_recheck_no_rung_drop_when_audit_evidence_agrees():
    out = A.ladder_recheck(
        hub_row("D-02", status="CANDIDATE"),
        audit_stats={"n": 120, "mean_net_pct": 0.4, "t_clustered": 2.1,
                     "pf": 1.3})
    assert out["on_audit_evidence"] == "CANDIDATE" and out["rung_drop"] is False


def test_ladder_recheck_family_proxy_forces_observe():
    """A family-proxy measurement can only ever be OBSERVE, in both paths."""
    row = hub_row("F-01", status="CANDIDATE",
                  measure_note="family-proxy: measured on the family ledger")
    out = A.ladder_recheck(row, audit_stats={"n": 120, "mean_net_pct": 0.4,
                                             "t_clustered": 2.2, "pf": 1.3})
    assert out["recomputed"] == "OBSERVE"
    assert out["on_audit_evidence"] == "OBSERVE"
    assert out["rung_drop"] is False
    # publishing CANDIDATE over a proxy measurement is a real contradiction
    assert out["conflict"] is True


def test_ladder_recheck_triggered_falsifier_forces_eliminated():
    row = hub_row("E-01", status="CANDIDATE", falsifier_state="TRIGGERED")
    assert A.ladder_recheck(row)["recomputed"] == "ELIMINATED"
    out = A.ladder_recheck(row, audit_stats={"n": 120, "mean_net_pct": 0.4,
                                             "t_clustered": 2.2, "pf": 1.3})
    assert out["on_audit_evidence"] == "ELIMINATED"


def test_ladder_recheck_evidence_block_carries_what_a_reader_needs():
    r = A.ladder_recheck(hub_row("V-01", t_source="clustered",
                                 forward={"n": 5, "mean_net_pct": 0.2},
                                 measure_note="exact ledger"))
    ev = r["evidence"]
    assert ev["n"] == 120 and ev["t_source"] == "clustered"
    assert ev["forward_n"] == 5 and ev["tier"] == "BACKTEST"
    assert ev["measure_note"] == "exact ledger"


# --------------------------------------------------------------------------
# build() end-to-end against a synthetic hub snapshot (no live docs/strategy_hub)
# --------------------------------------------------------------------------
CSV_COLS = ["trade_id", "agent", "row_id", "row", "symbol", "side", "entry_utc",
            "entry_et", "exit_utc", "exit_et", "hold_days", "gross_pct",
            "net_pct", "cost_bps_rt", "exit_reason", "tier", "stamp_kind"]


def write_snapshot(tmpdir, extra_dup_rows=0, declare_clustered_t=False):
    """A tiny but complete hub snapshot: trade_log.csv + strategies_hub.json."""
    eq1 = day_trades(20, per_day=2)                      # 40 trades, 20 dates
    eq2 = day_trades(6, per_day=1)                       # 6 trades
    if extra_dup_rows:                                   # replay eq2 verbatim
        eq2 = eq2 + [dict(x, trade_id="%s-%d" % (x["row_id"], i))
                     for i, x in enumerate(eq2)]
    for i, t in enumerate(eq1):
        t["trade_id"] = "EQ-01-%d" % i
        t["row_id"] = "EQ-01"
    for i, t in enumerate(eq2):
        t["row_id"] = "EQ-02"

    s_eq1 = A.stats(eq1)
    rows = [
        hub_row("EQ-01", status="CANDIDATE", n=s_eq1["n"],
                t=s_eq1["t_clustered"] if declare_clustered_t else s_eq1["t"],
                mean=s_eq1["mean_net_pct"], pf=s_eq1["pf"],
                code_path="tools/hub_pick_audit.py",
                source_doc="tests/test_hub_pick_audit.py"),
        hub_row("EQ-02", status="ACCUMULATING", n=len(eq2), t=None,
                mean=1.0, pf=None, code_path="tools/not_here.py",
                source_doc="docs/does/not/exist.md"),
        hub_row("BD-01", status="BLOCKED_ON_DATA", n=0, mean=None, t=None,
                pf=None, blocked_reason="no curve feed", asset_class="BOND"),
    ]
    payload = {"generated_at": "2026-12-05T00:40:38Z", "strategies": rows,
               "open_picks": [{"row_id": "EQ-01", "symbol": "S0"}],
               "status_counts": {"CANDIDATE": 1, "ACCUMULATING": 1,
                                 "BLOCKED_ON_DATA": 1},
               "class_performance": {"EQUITY": {"strategies": 2,
                                                "with_closed_evidence": 2,
                                                "closed_n": 46,
                                                "mean_net_pct": 1.5,
                                                "pooled_t": 8.0}},
               "class_baseline_leaderboard": [
                   {"id": "EQ-01", "excess_pct": 1.2},
                   {"id": "BD-01", "excess_pct": None}]}

    csv_path = os.path.join(str(tmpdir), "trade_log.csv")
    with open(csv_path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_COLS, extrasaction="ignore")
        w.writeheader()
        for t in eq1 + eq2:
            w.writerow(t)
    json_path = os.path.join(str(tmpdir), "strategies_hub.json")
    with open(json_path, "w") as fh:
        json.dump(payload, fh)
    return csv_path, json_path, s_eq1


@pytest.fixture
def snapshot(tmp_path, monkeypatch):
    csv_path, json_path, s_eq1 = write_snapshot(tmp_path)
    monkeypatch.setattr(A, "CSV_PATH", csv_path)
    monkeypatch.setattr(A, "HUB_JSON", json_path)
    return csv_path, json_path, s_eq1


def test_build_recomputes_from_the_log_not_the_declared_numbers(snapshot):
    ledger, summary, _csv, _payload = A.build()
    assert summary["hub_rows"] == 3
    assert summary["csv_trades"] == 46
    assert summary["rows_with_trades"] == 2
    eq1 = next(r for r in ledger if r["id"] == "EQ-01")
    assert eq1["recomputed"]["n"] == 40 and eq1["recomputed"]["n_clusters"] == 20
    assert eq1["declared"]["n"] == 40
    assert eq1["span"] and eq1["span"].startswith("2026-01-01")
    # code_path resolves to a real .py, the other two flags fire
    assert "NO_CODE" not in eq1["flags"]
    eq2 = next(r for r in ledger if r["id"] == "EQ-02")
    assert "NO_CODE" in eq2["flags"] and "SOURCE_DOC_MISSING" in eq2["flags"]


def test_build_detects_declared_t_basis(snapshot):
    ledger, summary, _csv, _payload = A.build()
    basis = {r["id"]: r["t_basis"] for r in ledger}
    assert basis["EQ-01"] == "trade-level"
    assert basis["EQ-02"] == "none" and basis["BD-01"] == "none"
    assert summary["t_basis_counts"]["trade-level"] == 1
    assert summary["t_basis_counts"]["none"] == 2


def test_build_detects_clustered_t_basis(tmp_path, monkeypatch):
    """When the row declares the clustered t, the audit must say so."""
    csv_path, json_path, _s = write_snapshot(tmp_path, declare_clustered_t=True)
    monkeypatch.setattr(A, "CSV_PATH", csv_path)
    monkeypatch.setattr(A, "HUB_JSON", json_path)
    _ledger, summary, _csv, _payload = A.build()
    assert summary["t_basis_counts"]["clustered"] == 1


def test_build_counts_duplicate_records(snapshot):
    _ledger, summary, _csv, _payload = A.build()
    assert summary["duplicate_trades"] == 0
    assert summary["rows_with_duplicates"] == 0


def test_build_sees_dups_when_the_log_replays_a_row(tmp_path, monkeypatch):
    csv_path, json_path, _s = write_snapshot(tmp_path, extra_dup_rows=1)
    monkeypatch.setattr(A, "CSV_PATH", csv_path)
    monkeypatch.setattr(A, "HUB_JSON", json_path)
    _ledger, summary, _csv, _payload = A.build()
    assert summary["duplicate_trades"] == 12        # 6 originals + 6 replays
    assert summary["rows_with_duplicates"] == 1
    assert summary["top_dup_rows"][0]["id"] == "EQ-02"


def test_build_ladder_block_separates_conflict_from_hub_managed(snapshot):
    _ledger, summary, _csv, _payload = A.build()
    lad = summary["ladder"]
    assert lad["import_error"] is None
    assert lad["source"] == "tools/strategy_hub.py:ladder_of()"
    assert lad["rows_evidence"] == 2
    assert lad["rows_hub_managed"] == 1        # BD-01 BLOCKED_ON_DATA
    assert lad["rows_no_evidence"] == 0
    assert lad["rows_status_conflict"] == 0 and lad["rows_rung_drop"] == 0
    assert lad["recomputed_counts"]["CANDIDATE"] == 1


def test_build_class_rollup_exposes_the_universe_size(snapshot):
    _ledger, summary, _csv, _payload = A.build()
    roll = summary["class_rollup"]
    assert set(roll) == {"EQUITY", "BOND"}
    assert roll["EQUITY"]["trades"] == 46
    # 46 records across only two symbols: the rollup exists to show that
    assert roll["EQUITY"]["symbols"] == 2
    assert roll["EQUITY"]["recomputed"]["n"] == 46
    assert roll["EQUITY"]["declared"]["closed_n"] == 46
    assert roll["EQUITY"]["dead_rows"] == []
    assert roll["EQUITY"]["rows_with_trades"] == 2
    assert roll["BOND"]["trades"] == 0 and roll["BOND"]["rows"] == 1
    assert roll["BOND"]["blocked_rows"] == ["BD-01"]


def test_build_ranked_sorts_on_clustered_dedup_t(snapshot):
    _ledger, summary, _csv, _payload = A.build()
    ranked = summary["ranked"]
    assert [r["id"] for r in ranked] == ["EQ-01", "EQ-02"]
    top = ranked[0]
    assert top["n"] == 40 and top["clusters"] == 20 and top["dup"] == 0
    assert top["t_clustered_dedup"] == top["t_clustered"]
    assert all(r["id"] != "BD-01" for r in ranked)   # n=0 never ranks


def test_render_leaves_no_template_tokens(snapshot):
    ledger, summary, _csv, payload = A.build()
    page = A.render(ledger, summary, payload)
    assert "@@" not in page
    assert "EQ-01" in page and summary["csv_sha256"] in page
    assert page.startswith("<!doctype html>")


def test_cli_check_canary_passes_then_catches_drift(tmp_path, monkeypatch):
    """--write-baseline then --check is 0; a replayed trade makes it exit 2."""
    import csv as _csv_mod
    csv_path, json_path, _s = write_snapshot(tmp_path)
    monkeypatch.setattr(A, "CSV_PATH", csv_path)
    monkeypatch.setattr(A, "HUB_JSON", json_path)
    monkeypatch.setattr(A, "OUT_JSON", os.path.join(str(tmp_path), "s.json"))
    monkeypatch.setattr(A, "OUT_HTML", os.path.join(str(tmp_path), "a.html"))
    monkeypatch.setattr(A, "BASELINE", os.path.join(str(tmp_path), "b.json"))

    monkeypatch.setattr(sys, "argv", ["hub_pick_audit.py"])
    assert A.main() == 0
    assert os.path.exists(A.OUT_JSON) and os.path.exists(A.OUT_HTML)

    monkeypatch.setattr(sys, "argv", ["hub_pick_audit.py", "--write-baseline"])
    assert A.main() == 0
    monkeypatch.setattr(sys, "argv", ["hub_pick_audit.py", "--check"])
    assert A.main() == 0

    # replay every EQ-01 record: findings move, the canary must fire
    with open(csv_path, newline="") as fh:
        reader = _csv_mod.DictReader(fh)
        rows = list(reader)
        cols = reader.fieldnames
    rows += [dict(r, trade_id=r["trade_id"] + "-R")
             for r in rows if r["row_id"] == "EQ-01"]
    with open(csv_path, "w", newline="") as fh:
        w = _csv_mod.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    assert A.main() == 2


# --------------------------------------------------------------------------
# misc helpers the page depends on
# --------------------------------------------------------------------------
def test_f_rejects_nan_and_inf():
    assert A._f("1.5") == 1.5
    assert A._f(None) is None and A._f("x") is None
    assert A._f(float("nan")) is None and A._f(float("inf")) is None


def test_sweep_winner_flags_parameter_search_names():
    assert A.sweep_winner({"id": "S12", "name": "SMA mega sweep top5"}) == "sweep"
    assert A.sweep_winner({"id": "S13", "name": "best of grid"}) in ("grid", "best")
    assert A.sweep_winner({"id": "S14", "name": "credit appetite rotation"}) is None


def test_linkable_requires_existing_source_file():
    assert A.linkable("tools/hub_pick_audit.py") is True
    assert A.linkable("docs/strategy_hub/strategies.html") is False   # not code
    assert A.linkable("tools/definitely_not_here.py") is False
    assert A.linkable(None) is False and A.linkable("") is False


def test_signature_pins_the_finding_set_not_the_noise():
    summ = {"duplicate_trades": 4596, "rows_with_duplicates": 14,
            "price_unreconciled": 500, "rows_price_unverified": 9,
            "rows_no_code": 54, "rows_missing_source_doc": 127,
            "generated_at": "2026-12-05T00:40:38Z", "csv_sha256": "abc",
            "ladder": {"rows_status_conflict": 6, "rows_rung_drop": 5}}
    sig = A.signature(summ)
    assert set(sig) == {"duplicate_trades", "rows_with_duplicates",
                        "price_unreconciled", "rows_price_unverified",
                        "rows_no_code", "rows_missing_source_doc",
                        "rows_status_conflict", "rows_rung_drop"}
    assert sig["rows_status_conflict"] == 6
    # churn in the snapshot stamp must not change the signature
    assert A.signature(dict(summ, generated_at="2026-12-06T00:00:00Z")) == sig
