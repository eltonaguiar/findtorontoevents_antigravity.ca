"""The hub must show registry entries that carry no board row.

Before this panel, tools/strategy_hub.py never read reports/hypothesis_registry.json
at all: 227 registered hypotheses existed in the append-only record and none of them
appeared on docs/strategy_hub/strategies.html unless an agent also submitted a row,
so a reader could not tell "nobody has tried this" from "tried and never filed".
"""
import importlib.util
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SPEC = importlib.util.spec_from_file_location(
    "strategy_hub", os.path.join(ROOT, "tools", "strategy_hub.py"))
hub = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(hub)


def _registry(tmp_path, entries):
    p = tmp_path / "registry.json"
    p.write_text(json.dumps({"hypotheses": entries}), encoding="utf-8")
    return str(p)


def test_off_board_registry_entries_are_named(tmp_path):
    reg = _registry(tmp_path, [
        {"id": "H-306", "asset_class": "EQUITY", "name": "settled_elimination",
         "status": "REJECTED", "pre_reg_date": "2026-12-04"},
        {"id": "CR-12", "asset_class": "CRYPTO", "name": "momentum_topn"},
    ])
    rows = [{"id": "CR-12", "name": "momentum_topn"}]
    html = hub.registry_coverage_panel(rows, registry_path=reg)
    assert "H-306" in html, html
    assert "settled_elimination" in html
    # A registered rule that DOES have a row is counted, not listed as missing.
    assert "2 registered rule(s), 1 with no row" in html, html


def test_rows_matching_no_registry_entry_are_flagged_as_post_hoc(tmp_path):
    reg = _registry(tmp_path, [{"id": "H-1", "name": "known"}])
    rows = [{"id": "H-1", "name": "known"}, {"id": "X-9", "name": "backtested_first"}]
    html = hub.registry_coverage_panel(rows, registry_path=reg)
    assert "1 board row(s) match no registry entry" in html, html
    assert "post-hoc" in html


def test_post_hoc_registration_is_labelled(tmp_path):
    reg = _registry(tmp_path, [{"id": "H-310", "name": "ten_eliminations",
                                "m107_status": "POST_HOC_SURVEILLANCE"}])
    html = hub.registry_coverage_panel([], registry_path=reg)
    assert "post-hoc" in html, html


def test_missing_registry_renders_nothing(tmp_path):
    assert hub.registry_coverage_panel([], registry_path=str(tmp_path / "nope.json")) == ""


def test_panel_only_lists_registry_ids_it_can_match(tmp_path):
    """Matching is by declared id/name only - inferring a link from a similar name
    would attach one rule's record to another, the same error hypothesis_links.json
    exists to prevent."""
    reg = _registry(tmp_path, [{"id": "H-254", "name": "funding_rate_arb"}])
    rows = [{"id": "FUNDING-1", "name": "funding_rate_arb_v2"}]
    html = hub.registry_coverage_panel(rows, registry_path=reg)
    assert "1 with no row" in html, html
