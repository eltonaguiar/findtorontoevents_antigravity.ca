#!/usr/bin/env python3
"""Tests for the price-identity quarantine that travels with the hub artifacts.

The defect this closes: the review site's ledger of record carries four rows as
QUARANTINED (R13_meme_rev, FU-04, HERMES-CRYPTO-VOLTREND20, ET-05) because their
stated returns are not derivable from their own quoted entry/exit prices, while
the upstream generator published the same four as OBSERVE / ACCUMULATING /
ELIMINATED with none of the quarantine fields. A mirror of the upstream export
therefore re-unmasked them. The fix is a checked-in registry applied by the
generator as the LAST status writer, and copied into the strategies.json export.

Run:
  python3 -m pytest tests/test_price_identity_quarantine.py -q
"""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (ROOT, os.path.join(ROOT, "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import strategy_hub as H  # noqa: E402


REVIEW_IDS = ["ET-05", "FU-04", "HERMES-CRYPTO-VOLTREND20", "R13_meme_rev"]


def _registry(tmp_path, rows=None, schema="price-identity-quarantine/1"):
    doc = {"schema": schema,
           "policy": "QUARANTINED rows fail price identity and are retained for audit only.",
           "rows": rows if rows is not None else [
               {"id": "A", "status_before_quarantine": "OBSERVE",
                "quarantine_reason": "exit_px copied from entry - price identity fails",
                "quarantined_at": "2026-12-07T21:03:18Z"}]}
    p = tmp_path / "q.json"
    p.write_text(json.dumps(doc), encoding="utf-8")
    return str(p)


# --------------------------------------------------------------------------
# the shipped registry
# --------------------------------------------------------------------------
def test_shipped_registry_names_the_four_review_rows():
    doc, entries = H.load_price_identity_quarantine()
    assert doc["schema"] == "price-identity-quarantine/1"
    assert sorted(entries) == REVIEW_IDS
    for rid in REVIEW_IDS:
        assert entries[rid]["quarantine_reason"]
        assert entries[rid]["status_before_quarantine"]
        assert entries[rid]["quarantined_at"] == "2026-12-07T21:03:18Z"


def test_shipped_registry_reasons_match_the_review_ledger():
    """The reasons are the review hub's exact strings, not a paraphrase: a
    mirror's reconcile --check compares the two artifacts field by field."""
    _, entries = H.load_price_identity_quarantine()
    assert entries["ET-05"]["quarantine_reason"] == (
        "damped SPY return ratio 0.77, undeclared - price identity fails")
    assert entries["FU-04"]["quarantine_reason"] == (
        "price column is the NQ leg while gross is spread P&L - price identity fails")
    assert entries["HERMES-CRYPTO-VOLTREND20"]["quarantine_reason"] == (
        "gross not derivable from BTC prices (r=0.19; implied 86-day window vs "
        "a 21-day hold) - price identity fails")
    assert entries["R13_meme_rev"]["quarantine_reason"] == (
        "exit_px copied from entry on 45% of trades - price identity fails")
    assert {rid: entries[rid]["status_before_quarantine"] for rid in REVIEW_IDS} == {
        "ET-05": "OBSERVE", "FU-04": "ACCUMULATING",
        "HERMES-CRYPTO-VOLTREND20": "ELIMINATED", "R13_meme_rev": "ELIMINATED"}


# --------------------------------------------------------------------------
# applying it
# --------------------------------------------------------------------------
def test_apply_stamps_status_and_all_five_fields(tmp_path):
    rows = [{"id": "A", "status": "OBSERVE"},
            {"id": "B", "status": "ACCUMULATING"}]
    applied, missing = H.apply_price_identity_quarantine(rows, _registry(tmp_path))
    assert applied == ["A"] and missing == []
    a, b = rows
    assert a["status"] == "QUARANTINED"
    assert a["quarantined"] is True
    assert a["counts_as_evidence"] is False
    assert a["status_before_quarantine"] == "OBSERVE"
    assert a["quarantine_reason"].endswith("price identity fails")
    assert a["quarantined_at"] == "2026-12-07T21:03:18Z"
    # Every unlisted row is untouched, including no stray quarantine keys.
    assert b == {"id": "B", "status": "ACCUMULATING"}


def test_registry_pins_the_pre_quarantine_status_not_the_current_one(tmp_path):
    """The review ledger records what each row was when the quarantine was
    decided. A ladder that now says something else must not rewrite that."""
    path = _registry(tmp_path, [{"id": "A", "status_before_quarantine": "ELIMINATED",
                                 "quarantine_reason": "price identity fails",
                                 "quarantined_at": "2026-12-07T21:03:18Z"}])
    rows = [{"id": "A", "status": "CANDIDATE"}]
    H.apply_price_identity_quarantine(rows, path)
    assert rows[0]["status_before_quarantine"] == "ELIMINATED"


def test_apply_is_idempotent(tmp_path):
    path = _registry(tmp_path)
    rows = [{"id": "A", "status": "OBSERVE"}]
    H.apply_price_identity_quarantine(rows, path)
    first = dict(rows[0])
    H.apply_price_identity_quarantine(rows, path)
    assert rows[0] == first


def test_missing_registry_row_is_reported_not_silently_ignored(tmp_path):
    path = _registry(tmp_path, [
        {"id": "GONE", "status_before_quarantine": "OBSERVE",
         "quarantine_reason": "price identity fails",
         "quarantined_at": "2026-12-07T21:03:18Z"}])
    rows = [{"id": "A", "status": "OBSERVE"}]
    applied, missing = H.apply_price_identity_quarantine(rows, path)
    assert applied == [] and missing == ["GONE"]


# --------------------------------------------------------------------------
# fail-closed registry parsing
# --------------------------------------------------------------------------
@pytest.mark.parametrize("entry", [
    {"id": "A", "status_before_quarantine": "OBSERVE", "quarantined_at": "X"},   # no reason
    {"id": "A", "quarantine_reason": "r", "quarantined_at": "X"},                # no status
    {"id": "A", "status_before_quarantine": "OBSERVE", "quarantine_reason": "r"},  # no date
])
def test_entry_missing_a_required_field_raises(tmp_path, entry):
    with pytest.raises(ValueError):
        H.apply_price_identity_quarantine([{"id": "A", "status": "OBSERVE"}],
                                          _registry(tmp_path, [entry]))


def test_wrong_schema_raises(tmp_path):
    with pytest.raises(ValueError):
        H.load_price_identity_quarantine(_registry(tmp_path, schema="v0"))


def test_duplicate_entry_raises(tmp_path):
    dup = {"id": "A", "status_before_quarantine": "OBSERVE",
           "quarantine_reason": "r", "quarantined_at": "X"}
    with pytest.raises(ValueError):
        H.load_price_identity_quarantine(_registry(tmp_path, [dup, dict(dup)]))


def test_missing_registry_file_raises(tmp_path):
    with pytest.raises(OSError):
        H.load_price_identity_quarantine(str(tmp_path / "absent.json"))


# --------------------------------------------------------------------------
# the export row builder
# --------------------------------------------------------------------------
def _payload(rows):
    return {"strategies": rows, "generated_at": "2026-12-07T00:00:00Z",
            "disclaimer": "PAPER ONLY", "status_counts": {},
            "class_performance": {}}


def test_export_copies_the_quarantine_fields_only_on_quarantined_rows(tmp_path, monkeypatch):
    monkeypatch.setattr(H, "HUB", str(tmp_path))
    q = {"id": "R13_meme_rev", "status": "QUARANTINED", "quarantined": True,
         "counts_as_evidence": False, "status_before_quarantine": "ELIMINATED",
         "quarantine_reason": "exit_px copied from entry on 45% of trades - price identity fails",
         "quarantined_at": "2026-12-07T21:03:18Z", "evidence": {}, "benchmark": {}}
    normal = {"id": "ET-01", "status": "ACCUMULATING", "evidence": {}, "benchmark": {}}
    H.write_units_summary(_payload([q, normal]))
    out = json.load(open(os.path.join(str(tmp_path), "strategies.json"), encoding="utf-8"))
    by_id = {r["id"]: r for r in out["rows"]}
    assert by_id["R13_meme_rev"]["status"] == "QUARANTINED"
    assert by_id["R13_meme_rev"]["quarantined"] is True
    assert by_id["R13_meme_rev"]["counts_as_evidence"] is False
    assert by_id["R13_meme_rev"]["status_before_quarantine"] == "ELIMINATED"
    assert by_id["R13_meme_rev"]["quarantine_reason"].endswith("price identity fails")
    assert by_id["R13_meme_rev"]["quarantined_at"] == "2026-12-07T21:03:18Z"
    for key in ("quarantined", "counts_as_evidence", "status_before_quarantine",
                "quarantine_reason", "quarantined_at"):
        assert key not in by_id["ET-01"]
    # The unit sheet documents every new field.
    for key in ("quarantined", "counts_as_evidence", "status_before_quarantine",
                "quarantine_reason", "quarantined_at"):
        assert key in out["units"]


# --------------------------------------------------------------------------
# the hub-level record and the render ordering
# --------------------------------------------------------------------------
def test_quarantine_block_lists_the_rows_and_policy(tmp_path):
    path = _registry(tmp_path)
    rows = [{"id": "A", "status": "OBSERVE"}]
    H.apply_price_identity_quarantine(rows, path)
    block = H.price_identity_quarantine_block(rows, doc=json.load(open(path, encoding="utf-8")))
    assert block["rows"] == ["A"] and block["count"] == 1
    assert block["at"] == "2026-12-07T21:03:18Z"
    assert block["policy"].startswith("QUARANTINED rows fail price identity")
    assert H.price_identity_quarantine_block([{"id": "B", "status": "OBSERVE"}]) is None


def test_render_applies_the_quarantine_after_the_falsifier_pass():
    """Ordering is the guarantee: a triggered falsifier must not be able to
    rewrite a QUARANTINED label back to ELIMINATED, so the quarantine call is
    the last thing that touches status in render()."""
    src = open(os.path.join(ROOT, "tools", "strategy_hub.py"), encoding="utf-8").read()
    render_body = src.split("def render(rows, errors, agents):", 1)[1]
    render_body = render_body.split("\ndef _write_drilldown_v4", 1)[0]
    assert "apply_falsifiers(rows)" in render_body
    assert render_body.index("apply_price_identity_quarantine(rows)") > \
        render_body.index("apply_falsifiers(rows)")
    assert '"quarantine": price_identity_quarantine_block(rows)' in render_body


# --------------------------------------------------------------------------
# the status order the page sorts by
# --------------------------------------------------------------------------
def test_status_order_includes_quarantined_last():
    """render() sorts rows, pills and alias fallbacks by STATUSES.index(status).
    An unknown status raises mid-render: the first cut of this fix crashed the
    regen here, after every unit test of apply/export passed."""
    assert "QUARANTINED" in H.STATUSES
    assert H.STATUSES[-1] == "QUARANTINED"
    assert H.STATUSES.index("QUARANTINED") > H.STATUSES.index("RETIRED")


def test_pill_sort_accepts_a_quarantined_bucket():
    counts = {"QUARANTINED": 4, "OBSERVE": 70, "ELIMINATED": 98}
    order = sorted(counts.items(), key=lambda kv: H.STATUSES.index(kv[0]))
    assert [k for k, _ in order] == ["OBSERVE", "ELIMINATED", "QUARANTINED"]


def test_money_readiness_never_crowns_a_quarantined_row():
    """A quarantined row can have the best n/t/mean in its class; it must not be
    shown as the class's closest row to the gate."""
    trade = [{"entry_ts": "2026-01-02", "net_pct": 1.0}]
    rows = [
        {"id": "Q", "name": "bad prices", "asset_class": "CRYPTO", "agent": "a",
         "status": "QUARANTINED", "tier": "BACKTEST",
         "evidence": {"n": 500, "t": 5.0, "mean_net_pct": 9.0, "trades": trade}},
        {"id": "A", "name": "honest", "asset_class": "CRYPTO", "agent": "a",
         "status": "OBSERVE", "tier": "BACKTEST",
         "evidence": {"n": 100, "t": 2.0, "mean_net_pct": 0.5, "trades": trade}},
    ]
    out = H.money_readiness(rows)
    picked = [x for x in out if x.get("class") == "CRYPTO"]
    assert picked and picked[0].get("id") == "A"
