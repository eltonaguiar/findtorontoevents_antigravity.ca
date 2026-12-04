"""Fleet-standard (notes/hourly-paper/<date>/) payload checks, offline."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

import hourly_lab_coms as coms  # noqa: E402

DATE = "2026-12-02"
CYCLE = "2026-12-02T1807Z"

PICKS = [
    {"pick_id": f"{CYCLE}-technical-AAPL", "cycle": CYCLE,
     "opened_at": "2026-12-02T18:07:01+00:00", "asset_class": "EQUITY",
     "family": "technical", "symbol": "AAPL", "side": "LONG", "entry": 350.0,
     "tp": 354.0, "sl": 342.0, "atr": 4.0, "score": 0.42, "cost_bp": 10.0,
     "max_hold_h": 30.0, "detail": {"trend": 1.0}},
    {"pick_id": f"{CYCLE}-pattern-DOGEUSDT", "cycle": CYCLE,
     "opened_at": "2026-12-02T18:07:01+00:00", "asset_class": "CRYPTO",
     "family": "pattern", "symbol": "DOGEUSDT", "side": "LONG", "entry": 0.0588,
     "tp": 0.0593, "sl": 0.0578, "atr": 0.0005, "score": 1.0, "cost_bp": 20.0,
     "max_hold_h": 30.0, "detail": {"patterns": ["shooting_star"]}},
]


def test_register_has_every_standard_field():
    reg = coms.standard_register(PICKS, [], "buffy", "host", "run", DATE)
    assert set(coms.STANDARD_FIELDS_REGISTER) <= set(reg)
    assert reg["rule_version"] == coms.RULE_VERSION
    assert reg["owner_seat"] == "buffy"


def test_register_does_not_invent_capital_or_leverage():
    reg = coms.standard_register(PICKS, [], "buffy", "host", "run", DATE)
    assert reg["declared_book_capital"] is None
    assert "does not size" in reg["declared_book_capital_note"]
    assert "no borrow" in reg["leverage_policy"]
    # the honest gap is declared rather than hidden
    assert "declared_book_capital" in reg["compliance"]["missing_fields"]


def test_register_derives_the_hold_deadline_from_the_ledger():
    reg = coms.standard_register(PICKS, [], "buffy", "host", "run", DATE)
    # 2026-12-02T18:07 + 30h hold = 2026-12-04T00:07
    assert reg["next_cycle_or_exit_at_utc"].startswith("2026-12-04T00:07:01")


def test_entries_have_every_pick_field_and_disclose_gaps():
    ent = coms.standard_entries(CYCLE, PICKS, "buffy", "run", 1, DATE)
    assert len(ent["picks"]) == 2
    for row in ent["picks"]:
        assert set(coms.STANDARD_FIELDS_PICK) <= set(row)
    missing = set(ent["compliance"]["missing_fields"])
    assert {"quote_at_utc", "quote_age_seconds", "entry_observed_at_utc"} <= missing


def test_entries_never_backfill_quote_provenance():
    ent = coms.standard_entries(CYCLE, PICKS, "buffy", "run", 1, DATE)
    for row in ent["picks"]:
        assert row["quote_at_utc"] is None
        assert row["quote_age_seconds"] is None
        assert row["entry_observed_at_utc"] is None
        assert row["feature_bar_end_utc"] is None


def test_entries_use_the_peer_class_vocabulary_with_our_label_beside_it():
    ent = coms.standard_entries(CYCLE, PICKS, "buffy", "run", 1, DATE)
    by_symbol = {r["symbol"]: r for r in ent["picks"]}
    assert by_symbol["AAPL"]["asset_class"] == "stocks"
    assert by_symbol["AAPL"]["source_asset_class"] == "EQUITY"
    assert by_symbol["DOGEUSDT"]["asset_class"] == "crypto"


def test_entries_declare_the_frozen_rule_version_and_engine_hash():
    ent = coms.standard_entries(CYCLE, PICKS, "buffy", "run", 1, DATE)
    assert ent["rule_version"] == coms.RULE_VERSION
    assert ent["source_commit_or_source_hash"].startswith("sha256:")
    assert all(r["rule_version_and_hash"].startswith(coms.RULE_VERSION)
               for r in ent["picks"])


def test_entries_exit_policy_states_30h_and_no_intrabar_checks():
    ent = coms.standard_entries(CYCLE, PICKS, "buffy", "run", 1, DATE)
    for row in ent["picks"]:
        assert "30h" in row["exit_policy"]
        assert "never intrabar" in row["exit_policy"]
        assert row["execution_type"] == "PAPER_REFERENCE_PRICE_TIME_STOP_RESEARCH"


def test_instructions_point_at_the_existing_standard_and_every_methodology():
    note = coms.instructions_markdown("buffy", "host", "wt", DATE, PICKS, [])
    assert "how-to-publish-v1" in note
    assert "do not start a new one" in note
    assert "methodology-v1" in note
    assert "peer-hourly-picks-protocol" in note
    assert "hourly-lab-protocol" in note
    assert "quotes at" not in note  # no invented freshness
    assert "money-ready" in note


def test_instructions_never_claim_independent_alpha_from_arms():
    note = coms.instructions_markdown("buffy", "host", "wt", DATE, PICKS, [])
    assert "duplicate exposure" in note
    assert "not replicated alpha" in note


def test_instructions_include_the_publish_and_readback_commands():
    note = coms.instructions_markdown("buffy", "host", "wt", DATE, PICKS, [])
    assert "mosquitto_pub -h 192.168.2.52" in note
    assert "mosquitto_sub -h 192.168.2.52" in note
    assert "--retained-only" in note


def test_standard_entries_for_one_cycle_exclude_other_cycles():
    other = dict(PICKS[0], pick_id="later", cycle="2026-12-02T1907Z")
    ent = coms.standard_entries(CYCLE, PICKS + [other], "buffy", "run", 1, DATE)
    assert {r["pick_id"] for r in ent["picks"]} == {p["pick_id"] for p in PICKS}
    assert ent["cycle_utc"] == CYCLE


def test_register_states_that_a_cycle_is_a_run_not_a_round():
    reg = coms.standard_register(PICKS, [], "buffy", "host", "run", DATE)
    assert "one run per hourly cycle" in reg["run_semantics"]
    assert "not rounds" in reg["run_semantics"]


@pytest.mark.parametrize("agent", ["buffy", "some-other-seat"])
def test_instructions_topics_are_agent_scoped(agent):
    note = coms.instructions_markdown(agent, "host", "wt", DATE, PICKS, [])
    assert f"{DATE}/{agent}" in note or f"{agent}-hourly-lab" in note
