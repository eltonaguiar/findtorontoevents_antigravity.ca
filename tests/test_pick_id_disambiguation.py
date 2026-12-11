"""Duplicate pick ids made the audit UI analyse the wrong row (issue #1896).

Live payload 2026-12-10: 4,434 distinct ids across 4,897 active_raw rows, i.e. 446 duplicated
ids holding 463 extra rows. The template resolves "Analyze" with
``_renderedPicks.find(p => p.id === pickId)``, which returns the first match, so a duplicated
id silently pointed at a different pick.
"""
from __future__ import annotations

from audit_trail.dashboard_generator import _disambiguate_pick_ids


def _row(pid, system, symbol="BTCUSDT"):
    return {"id": pid, "source_system": system, "symbol": symbol}


def test_unique_ids_are_left_untouched():
    rows = [_row("a", "sys1"), _row("b", "sys2")]
    assert _disambiguate_pick_ids(rows) == rows
    assert all("id_original" not in r for r in rows)


def test_colliding_ids_from_different_systems_become_unique():
    rows = [_row("copy_pm_x::ETHUSDT::2026-12-10_0428", "copy_trader_polymarket"),
            _row("copy_pm_x::ETHUSDT::2026-12-10_0428", "polymarket_whale_tracker")]
    _disambiguate_pick_ids(rows)
    assert len({r["id"] for r in rows}) == 2
    assert rows[0]["id"].endswith("::copy_trader_polymarket")
    assert rows[1]["id"].endswith("::polymarket_whale_tracker")
    assert rows[0]["id_original"] == "copy_pm_x::ETHUSDT::2026-12-10_0428"


def test_same_system_collision_gets_an_ordinal():
    rows = [_row("dup", "sys"), _row("dup", "sys"), _row("dup", "sys")]
    _disambiguate_pick_ids(rows)
    ids = [r["id"] for r in rows]
    assert len(set(ids)) == 3, ids
    assert ids[0] == "dup::sys"
    assert ids[1] == "dup::sys#2"


def test_no_row_is_dropped_and_no_content_changes_except_id():
    rows = [_row("x", "a", "AAA"), _row("x", "b", "BBB"), _row("y", "c", "CCC")]
    before = [(r["symbol"], r["source_system"]) for r in rows]
    out = _disambiguate_pick_ids(rows)
    assert len(out) == 3
    assert [(r["symbol"], r["source_system"]) for r in out] == before


def test_missing_id_and_non_dict_rows_are_tolerated():
    rows = [{"symbol": "A"}, "junk", _row("dup", "s"), _row("dup", "t")]
    out = _disambiguate_pick_ids(rows)
    assert len(out) == 4
    assert out[1] == "junk"
    assert "id" not in out[0]


def test_empty_input_is_returned_unchanged():
    assert _disambiguate_pick_ids([]) == []
    assert _disambiguate_pick_ids(None) is None


def test_rerunning_is_harmless_for_already_disambiguated_rows():
    rows = [_row("dup", "a"), _row("dup", "b")]
    _disambiguate_pick_ids(rows)
    once = [r["id"] for r in rows]
    _disambiguate_pick_ids(rows)
    assert [r["id"] for r in rows] == once
