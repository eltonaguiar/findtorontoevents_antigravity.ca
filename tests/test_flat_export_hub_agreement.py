#!/usr/bin/env python3
"""The flat export must say exactly what the hub says, row by row.

The defect these pin: `docs/strategy_hub/trade_log.csv` and `all_trades.{json,csv}`
are built from each hub row's `evidence.trades[]`, but they had drifted from the
hub they are supposed to mirror:

  * 455 rows for BD-02/04/08/10, four rows the hub published as BLOCKED_ON_DATA
    with `evidence.n = 0` - so the flat log totalled 106,781 against a hub
    declaring 106,324, and one of the two artifacts was lying about four bond
    rules (3.6 % of nothing: the trades existed, the hub row had lost them);
  * `_trade_row()` read only `entry_ts / signal_ts / exit_ts`, so every
    `entry_date`-stamped ledger exported a blank `entry_utc` and
    `stamp_kind=unknown` - 4,897 trades across 30 rows that carried a date and
    published none.

Contract pinned here: `closed_trade_count` == rows in trade_log.csv == rows in
all_trades.csv == sum of `evidence.n`; every row id has the same count in the hub
and in the flat log; no trade with a date publishes an unknown stamp; the
re-attach tool finds nothing left to attach; and a row that publishes the
overlap-adjusted t is reconciled against the ledger's own non-overlapping
vintages, not filed as drift for using an estimator the shipped ledger supports.

Run:
  python3 -m pytest tests/test_flat_export_hub_agreement.py -q
"""
import csv
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (ROOT, os.path.join(ROOT, "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import remint_hub_ledger_evidence as RM  # noqa: E402

HUB_DIR = os.path.join(ROOT, "docs", "strategy_hub")
HUB_JSON = os.path.join(HUB_DIR, "strategies_hub.json")

#: Rows whose ledger was cleared by the broken unblock_rules fallback
#: (2026-12-08T01:23 cycle) and re-attached from the submission of record.
REATTACHED = ("BD-02", "BD-04", "BD-08", "BD-10", "CR-08")


@pytest.fixture(scope="module")
def hub():
    with open(HUB_JSON, encoding="utf-8") as fh:
        return json.load(fh)


@pytest.fixture(scope="module")
def rows(hub):
    return hub.get("strategies") or []


@pytest.fixture(scope="module")
def ledger():
    """row_id -> list of trade_log.csv rows."""
    out = {}
    with open(os.path.join(HUB_DIR, "trade_log.csv"), newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            out.setdefault(r["row_id"], []).append(r)
    return out


def test_totals_agree_across_hub_trade_log_and_all_trades(hub, rows, ledger):
    declared = sum(len((r.get("evidence") or {}).get("trades") or []) for r in rows)
    in_log = sum(len(v) for v in ledger.values())
    with open(os.path.join(HUB_DIR, "all_trades.csv"), newline="", encoding="utf-8") as fh:
        in_all = sum(1 for _ in csv.DictReader(fh))
    assert hub["closed_trade_count"] == declared == in_log == in_all


def test_every_row_id_has_the_same_count_in_hub_and_flat_log(rows, ledger):
    # A row with no trades has no flat-export row at all, so the comparison is
    # over the ids that publish a ledger - a 0-vs-absent entry is not a gap.
    declared = {r["id"]: len((r.get("evidence") or {}).get("trades") or []) for r in rows
                if (r.get("evidence") or {}).get("trades")}
    got = {sid: len(v) for sid, v in ledger.items()}
    if got != declared:
        diffs = sorted(sid for sid in set(got) | set(declared)
                       if got.get(sid, 0) != declared.get(sid, 0))
        pytest.fail("row id(s) disagree between hub and trade_log.csv: %s" % diffs)


def test_no_trade_with_a_date_publishes_an_unknown_stamp(ledger):
    bad = [(sid, r["trade_id"]) for sid, v in ledger.items() for r in v
           if not (r.get("entry_utc") or "").strip()
           or (r.get("stamp_kind") or "").strip() not in ("date_only", "intraday")]
    assert bad == [], "%d trade(s) carry a date but no stamp: %s" % (len(bad), bad[:5])


def test_entry_date_stamped_ledgers_export_their_dates(rows, ledger):
    """Every trade whose evidence carries an entry_date must export that date."""
    checked = 0
    for row in rows:
        trades = (row.get("evidence") or {}).get("trades") or []
        dates = [str(t.get("entry_date"))[:10] for t in trades if t.get("entry_date")]
        if not dates:
            continue
        exported = sorted(r["entry_utc"] for r in ledger.get(row["id"], []))
        assert exported == sorted(dates), (
            "row %s: %d entry_date stamps in the ledger, %d dates exported"
            % (row["id"], len(dates), len(exported)))
        checked += 1
    assert checked > 0, "no entry_date-stamped ledger found - the witness is blind"


def test_reattached_rows_publish_a_ledger_again(rows):
    by_id = {r["id"]: r for r in rows}
    for sid in REATTACHED:
        row = by_id[sid]
        ev = row.get("evidence") or {}
        assert (ev.get("n") or 0) > 0, "%s still publishes n=%s" % (sid, ev.get("n"))
        assert ev.get("n") == len(ev.get("trades") or [])
        assert row.get("status") != "BLOCKED_ON_DATA", "%s is blocked with %s trades" % (
            sid, ev.get("n"))
        assert (ev.get("attached_from") or ev.get("source_file") or "").endswith(
            "buffy_unblocked.json")


def test_the_five_reattached_rows_carry_455_plus_130_trades(rows):
    by_id = {r["id"]: r for r in rows}
    bond = {sid: len((by_id[sid].get("evidence") or {}).get("trades") or [])
            for sid in ("BD-02", "BD-04", "BD-08", "BD-10")}
    assert bond == {"BD-02": 105, "BD-04": 85, "BD-08": 143, "BD-10": 122}
    assert len((by_id["CR-08"].get("evidence") or {}).get("trades") or []) == 130


def test_no_hub_row_is_left_with_n_zero_while_its_submission_has_trades(hub):
    report, _attached = RM.attach(hub, RM.submission_ledgers(), verbose=False)
    assert report == [], "row(s) still publish n=0 with a measured ledger: %s" % [
        r["id"] for r in report]


def test_agreement_gate_passes_on_the_published_artifacts():
    assert RM.check(HUB_JSON, HUB_DIR) == 0


#: The rows still described as DRIFT after the overlap-adjusted basis was taught
#: to the reconciler: three publish a submitted win rate over their ledger's own,
#: and one publishes t=0.0 for a one-trade sample that has no t at all. Named
#: here so a NEW kind of drift cannot hide behind them - the set may shrink as
#: those rows are fixed, never grow silently.
KNOWN_DRIFT = ("HERMES-N01", "HERMES-N04", "HERMES-N07", "TLT_OVERSOLD_BOUNCE")


@pytest.fixture(scope="module")
def reconcile_result():
    import hub_ledger_export as X
    return X.reconcile()


def _overlap_rows(rows):
    return [r for r in rows
            if "overlap" in str((r.get("evidence") or {}).get("t_source") or "").lower()]


def test_every_overlap_claiming_row_publishes_the_number_its_ledger_mints(rows, ledger):
    """published t == evidence.t_overlap == round(overlap_stats(ledger).t, 2)."""
    import hub_ledger_export as X
    checked = 0
    for row in _overlap_rows(rows):
        ev = row["evidence"]
        assert ev.get("t_overlap") is not None, (
            "%s claims the overlap basis but publishes no t_overlap" % row["id"])
        assert X.agrees(ev.get("t"), ev.get("t_overlap")), (
            "%s publishes t=%s but claims t_overlap=%s"
            % (row["id"], ev.get("t"), ev.get("t_overlap")))
        recs = [{"net_pct": float(t["net_pct"]),
                 "entry_utc": str(t.get("entry_utc") or ""),
                 "exit_utc": str(t.get("exit_utc") or "")}
                for t in ledger[row["id"]] if t.get("net_pct") not in (None, "")]
        ov, reason = X.overlap_block(recs)
        assert ov is not None, "%s: %s" % (row["id"], reason)
        assert round(ov["t"], 2) == pytest.approx(ev["t_overlap"], abs=0.01), (
            "%s: ledger overlap t %.4f vs published %s"
            % (row["id"], ov["t"], ev["t_overlap"]))
        assert ov["n"] == ev["n_overlap"], (
            "%s: ledger n_overlap %d vs published %s"
            % (row["id"], ov["n"], ev["n_overlap"]))
        checked += 1
    assert checked >= 25, ("only %d overlap-claiming rows found - the witness is "
                           "blind or the population changed shape" % checked)


def test_no_row_drifts_merely_for_publishing_the_overlap_t(reconcile_result):
    bad = [(r["row_id"], [g for g in r["gaps"] if g["stat"] == "t"])
           for r in reconcile_result["rows"]
           if r["verdict"] == "DRIFT" and r.get("t_claimed_basis") == "overlap"
           and any(g["stat"] == "t" for g in r["gaps"])]
    assert bad == [], "row(s) still file a claimed overlap t as drift: %s" % bad
    # and the basis is on the record for every one of them
    assert all("overlap" in (r["t_candidates"] or {})
               for r in reconcile_result["rows"]
               if r.get("t_claimed_basis") == "overlap")


def test_the_reconcilers_remaining_red_is_the_named_rows(reconcile_result):
    drift = {r["row_id"] for r in reconcile_result["rows"]
             if r["verdict"] == "DRIFT"}
    unexpected = drift - set(KNOWN_DRIFT)
    assert unexpected == set(), (
        "unexpected DRIFT row(s): %s - name them (and their gap) before adding "
        "to KNOWN_DRIFT" % sorted(unexpected))
    assert reconcile_result["census"]["NO_LEDGER"] == 0
    assert reconcile_result["census"]["SUBSET"] == 0


def test_submission_ledgers_prefers_the_newest_publication(tmp_path):
    for name, gen, n in (("old.json", "2026-12-07T00:00:00+00:00", 3),
                         ("new.json", "2026-12-08T00:00:00+00:00", 7)):
        with open(tmp_path / name, "w", encoding="utf-8") as fh:
            json.dump({"generated_at": gen, "strategies": [
                {"id": "X-1", "evidence": {"n": n, "trades": [{"entry_date": "2024-01-02",
                                                               "net_pct": 1.0}] * n}}]}, fh)
    subs = RM.submission_ledgers(str(tmp_path))
    key, fn, sub = subs["X-1"]
    assert fn == "new.json"
    assert len(sub["evidence"]["trades"]) == 7
