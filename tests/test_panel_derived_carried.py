"""panel_derived provenance must survive the second reclassify pass.

reclassify_from_trades runs twice. The first pass stamps prices from the panel and
records evidence.price_coverage.panel_derived; the second finds the fills already
priced, so the derivation returns None and the rebuilt coverage dict used to drop
the provenance entirely (measured 2026-12-09: CH-A2 published 1,602 fills whose
px_source names the panel, with no panel_derived key).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools import strategy_hub as sh

SRC = ("entry_px/exit_px derived from the row's SPY daily panel (open_to_close): its "
       "price move reproduces this fill's recorded gross return to <= 0.02 pp, and "
       "the ledger published no price column")


def _row(**px):
    t = {"symbol": "SPY", "side": "LONG", "entry_ts": "2016-01-04", "exit_ts": "2016-01-04",
         "gross_pct": 0.5, "net_pct": 0.42, "px_source": SRC}
    t.update(px)
    t2 = dict(t, entry_ts="2016-01-05", exit_ts="2016-01-05")
    return {"id": "T-PD", "asset_class": "ETF", "status": "CANDIDATE",
            "evidence": {"trades": [dict(t), t2]}}


def test_carried_block_from_fills():
    rows = [_row(entry_px=100.0, exit_px=100.5)]
    blk = sh._panel_derived_carried(rows[0]["evidence"]["trades"])
    assert blk and blk["n_derived"] == 2 and blk["convention"] == "open_to_close"
    assert blk["carried"] is True and blk["sample_symbols"] == ["SPY"]


def test_no_block_without_panel_source():
    rows = [_row(entry_px=100.0, exit_px=100.5)]
    for t in rows[0]["evidence"]["trades"]:
        t["px_source"] = "entry_px/exit_px renamed from entry_px/exit_px"
    assert sh._panel_derived_carried(rows[0]["evidence"]["trades"]) is None


def test_reclassify_keeps_provenance():
    rows = [_row(entry_px=100.0, exit_px=100.5)]
    # Two passes over the same rows: the second is the one that used to drop it.
    sh.reclassify_from_trades(rows)
    first = dict(rows[0]["evidence"]["price_coverage"])
    sh.reclassify_from_trades(rows)
    second = rows[0]["evidence"]["price_coverage"]
    assert "panel_derived" in second, second
    assert second["panel_derived"]["n_derived"] == 2
    assert second["n_priced"] == 2
    # The deriving pass's own block is preserved verbatim, not replaced by the
    # "carried" fallback, because its fill counts still agree.
    assert rows[0]["evidence"]["price_coverage"]["panel_derived"] == first["panel_derived"]
