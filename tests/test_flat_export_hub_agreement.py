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
and in the flat log; no trade with a date publishes an unknown stamp; and the
re-attach tool finds nothing left to attach.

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
