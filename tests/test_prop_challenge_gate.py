"""Unit tests for alpha_engine.prop_challenge_gate.

Every threshold asserted here comes from the repo's prop-challenge sources:
docs/PROP_BET_CHALLENGE_PICKS_APRIL2026.md,
docs/HYROTRADER_CHALLENGE_STRATEGY.md,
tools/hyrotrader_merge_defaults.json and
reports/hyrotrader_prop_firm_audit_2026_05_12.md.
"""
from __future__ import annotations

import json

import pytest

from alpha_engine.prop_challenge_gate import (
    DEFAULT_CHALLENGE,
    GateResult,
    prop_challenge_gate,
)

# Canonical 5K two-step evaluation block (tools/hyrotrader_merge_defaults.json).
CHALLENGE_5K = {
    "active_mode": "evaluation_5k_two_step",
    "account_size_usdt": 5000,
    "phase1_profit_target_pct": 10,
    "phase1_profit_target_usdt": 500,
    "phase2_profit_target_pct": 5,
    "phase2_profit_target_usdt": 250,
    "max_daily_loss_pct": 5,
    "max_daily_loss_usdt": 250,
    "daily_soft_stop_pct": 2.5,
    "daily_soft_stop_usdt": 125,
    "max_overall_loss_pct": 10,
    "max_overall_loss_usdt": 500,
    "hyro_max_risk_per_trade_pct": 3,
    "hyro_max_risk_per_trade_usdt": 150,
    "recommended_conservative_risk_pct": 0.75,
    "recommended_conservative_risk_usdt": 37.5,
    "stop_loss_obligatory": True,
    "consistency_rule_pct_of_eval_profit": 40,
    "consistency_max_profit_day_phase1_usdt": 200,
    "consistency_max_profit_day_phase2_usdt": 100,
}

FLAT_ACCOUNT = {
    "equity_usdt": 5000,
    "day_start_equity_usdt": 5000,
    "high_water_equity_usdt": 5000,
    "today_realized_pnl_usdt": 0,
    "today_unrealized_pnl_usdt": 0,
}


def make_pick(**overrides):
    pick = {
        "id": "hyro-2026-12-09-btc",
        "symbol_hint": "BTCUSDT",
        "direction": "LONG",
        "entry_price": 100.0,
        "stop_loss": 98.0,
        "take_profit": 104.0,
        "potential_profit_at_tp": 75.0,
        "position_size_conservative": {"risk_amount_usdt": 37.5},
        "position_size_max": {"risk_amount_usdt": 150.0},
    }
    pick.update(overrides)
    return pick


def test_clean_pick_is_accepted():
    result = prop_challenge_gate([make_pick()], CHALLENGE_5K, FLAT_ACCOUNT)
    assert isinstance(result, GateResult)
    assert len(result.accepted) == 1
    assert result.accepted[0]["symbol_hint"] == "BTCUSDT"
    assert result.rejected == []
    assert result.summary() == {
        "accepted_count": 1,
        "rejected_count": 0,
        "breach_count": 0,
        "rejections_by_reason": {},
    }


def test_summary_is_json_serialisable():
    result = prop_challenge_gate([make_pick(stop_loss=None)], CHALLENGE_5K, FLAT_ACCOUNT)
    blob = json.dumps(result.summary())
    assert "missing_stop_loss" in blob
    json.dumps(result.rejected)


def test_missing_stop_loss_is_rejected():
    result = prop_challenge_gate([make_pick(stop_loss=None)], CHALLENGE_5K, FLAT_ACCOUNT)
    assert result.accepted == []
    assert result.rejected[0]["reason"] == "missing_stop_loss"
    assert result.summary()["rejections_by_reason"] == {"missing_stop_loss": 1}


def test_long_stop_above_entry_is_rejected():
    result = prop_challenge_gate(
        [make_pick(stop_loss=101.0)], CHALLENGE_5K, FLAT_ACCOUNT
    )
    assert result.rejected[0]["reason"] == "invalid_stop_loss"
    assert "long_stop_not_below_entry" in result.rejected[0]["detail"]


def test_short_stop_below_entry_is_rejected():
    pick = make_pick(direction="SHORT", stop_loss=99.0, take_profit=96.0)
    result = prop_challenge_gate([pick], CHALLENGE_5K, FLAT_ACCOUNT)
    assert result.rejected[0]["reason"] == "invalid_stop_loss"


def test_degenerate_stop_is_rejected():
    result = prop_challenge_gate(
        [make_pick(stop_loss=100.0)], CHALLENGE_5K, FLAT_ACCOUNT
    )
    assert result.rejected[0]["reason"] == "invalid_stop_loss"


def test_max_risk_block_above_hyro_3pct_cap_is_rejected():
    pick = make_pick(position_size_max={"risk_amount_usdt": 200.0})
    result = prop_challenge_gate([pick], CHALLENGE_5K, FLAT_ACCOUNT)
    assert result.rejected[0]["reason"] == "risk_per_trade_exceeded"
    assert "cap $150.00" in result.rejected[0]["detail"]


def test_conservative_profile_rejects_risk_above_0_75pct():
    pick = make_pick(position_size_conservative={"risk_amount_usdt": 60.0})
    result = prop_challenge_gate(
        [pick], CHALLENGE_5K, FLAT_ACCOUNT, conservative=True
    )
    assert result.rejected[0]["reason"] == "risk_per_trade_exceeded"
    # The same 60 USDT risk is under the 150 USDT hard cap.
    result_hard = prop_challenge_gate(
        [pick], CHALLENGE_5K, FLAT_ACCOUNT, conservative=False
    )
    assert len(result_hard.accepted) == 1


def test_pick_without_sizing_blocks_passes_on_defaults():
    pick = make_pick()
    pick.pop("position_size_conservative")
    pick.pop("position_size_max")
    result = prop_challenge_gate([pick], CHALLENGE_5K, FLAT_ACCOUNT)
    assert len(result.accepted) == 1


def test_daily_soft_stop_halts_new_picks_without_breaching():
    account = dict(FLAT_ACCOUNT, today_realized_pnl_usdt=-130.0)
    result = prop_challenge_gate([make_pick()], CHALLENGE_5K, account)
    assert result.accepted == []
    assert result.rejected[0]["reason"] == "daily_soft_stop"
    assert result.summary()["breach_count"] == 0


def test_daily_hard_loss_is_a_breach():
    account = dict(FLAT_ACCOUNT, today_realized_pnl_usdt=-260.0)
    result = prop_challenge_gate([make_pick()], CHALLENGE_5K, account)
    assert result.rejected[0]["reason"] == "daily_loss_breached"
    assert result.breaches == ["daily_loss"]
    assert result.summary()["breach_count"] == 1


def test_unrealized_loss_counts_toward_daily_limit():
    account = dict(
        FLAT_ACCOUNT, today_realized_pnl_usdt=-200.0, today_unrealized_pnl_usdt=-60.0
    )
    result = prop_challenge_gate([make_pick()], CHALLENGE_5K, account)
    assert result.rejected[0]["reason"] == "daily_loss_breached"


def test_overall_trailing_drawdown_is_a_breach():
    account = dict(
        FLAT_ACCOUNT,
        equity_usdt=4450.0,
        high_water_equity_usdt=5000.0,
        day_start_equity_usdt=4450.0,
    )
    result = prop_challenge_gate([make_pick()], CHALLENGE_5K, account)
    assert result.breaches == ["overall_loss"]
    assert result.rejected[0]["reason"] == "overall_loss_breached"


def test_overall_drawdown_falls_back_to_cumulative_pnl():
    account = {
        "equity_usdt": 4480.0,
        "day_start_equity_usdt": 4480.0,
        "cumulative_pnl_usdt": -520.0,
        "today_realized_pnl_usdt": 0,
    }
    result = prop_challenge_gate([make_pick()], CHALLENGE_5K, account)
    assert result.breaches == ["overall_loss"]


def test_both_daily_and_overall_breaches_are_counted():
    account = dict(
        FLAT_ACCOUNT,
        equity_usdt=4400.0,
        high_water_equity_usdt=5000.0,
        day_start_equity_usdt=4700.0,
        today_realized_pnl_usdt=-300.0,
    )
    result = prop_challenge_gate([make_pick()], CHALLENGE_5K, account)
    assert set(result.breaches) == {"daily_loss", "overall_loss"}
    assert result.summary()["breach_count"] == 2


def test_consistency_cap_rejects_pick_that_would_exceed_40pct():
    account = dict(FLAT_ACCOUNT, today_realized_pnl_usdt=190.0)
    pick = make_pick(potential_profit_at_tp=20.0)  # 190 + 20 > 200
    result = prop_challenge_gate([pick], CHALLENGE_5K, account)
    assert result.rejected[0]["reason"] == "consistency_cap_reached"
    assert result.summary()["breach_count"] == 0


def test_consistency_cap_allows_pick_within_remaining_budget():
    account = dict(FLAT_ACCOUNT, today_realized_pnl_usdt=150.0)
    pick = make_pick(potential_profit_at_tp=40.0)  # 150 + 40 <= 200
    result = prop_challenge_gate([pick], CHALLENGE_5K, account)
    assert len(result.accepted) == 1


def test_consistency_cap_already_hit_is_a_breach():
    account = dict(FLAT_ACCOUNT, today_realized_pnl_usdt=200.0)
    result = prop_challenge_gate([make_pick()], CHALLENGE_5K, account)
    assert "consistency_max_day_profit" in result.breaches
    assert result.rejected[0]["reason"] == "consistency_cap_reached"


def test_phase2_uses_100_usdt_consistency_cap():
    cfg = dict(CHALLENGE_5K, phase=2)
    account = dict(FLAT_ACCOUNT, today_realized_pnl_usdt=95.0)
    pick = make_pick(potential_profit_at_tp=10.0)  # 105 > 100
    result = prop_challenge_gate([pick], cfg, account)
    assert result.rejected[0]["reason"] == "consistency_cap_reached"
    assert "phase 2" in result.rejected[0]["detail"]


def test_empty_challenge_cfg_uses_documented_5k_defaults():
    result = prop_challenge_gate([make_pick()], {}, FLAT_ACCOUNT)
    assert len(result.accepted) == 1
    # 3% hard cap on 5K = 150 USDT; 0.75% = 37.5; daily = 250; overall = 500.
    assert DEFAULT_CHALLENGE["hyro_max_risk_per_trade_usdt"] == 150
    assert DEFAULT_CHALLENGE["recommended_conservative_risk_usdt"] == 37.5
    assert DEFAULT_CHALLENGE["max_daily_loss_usdt"] == 250
    assert DEFAULT_CHALLENGE["max_overall_loss_usdt"] == 500
    assert DEFAULT_CHALLENGE["consistency_max_profit_day_phase1_usdt"] == 200


def test_10k_account_scales_percentage_limits():
    cfg = {
        "account_size_usdt": 10000,
        "max_daily_loss_pct": 5,
        "max_overall_loss_pct": 10,
        "hyro_max_risk_per_trade_pct": 3,
        "recommended_conservative_risk_pct": 0.75,
        "phase1_profit_target_pct": 10,
        "consistency_rule_pct_of_eval_profit": 40,
    }
    account = {
        "equity_usdt": 10000,
        "day_start_equity_usdt": 10000,
        "high_water_equity_usdt": 10000,
        "today_realized_pnl_usdt": -510.0,  # 5.1% -> daily breach
    }
    result = prop_challenge_gate([make_pick()], cfg, account)
    assert result.rejected[0]["reason"] == "daily_loss_breached"

    account_ok = dict(account, today_realized_pnl_usdt=-240.0)  # 2.4% < 2.5%
    result_ok = prop_challenge_gate([make_pick()], cfg, account_ok)
    assert len(result_ok.accepted) == 1


def test_empty_and_non_mapping_picks_are_handled():
    assert prop_challenge_gate([], CHALLENGE_5K, FLAT_ACCOUNT).summary() == {
        "accepted_count": 0,
        "rejected_count": 0,
        "breach_count": 0,
        "rejections_by_reason": {},
    }
    result = prop_challenge_gate([None], CHALLENGE_5K, FLAT_ACCOUNT)
    assert result.rejected[0]["reason"] == "invalid_pick"


def test_inputs_are_not_mutated():
    pick = make_pick()
    snapshot = dict(pick)
    account = dict(FLAT_ACCOUNT)
    cfg = dict(CHALLENGE_5K)
    prop_challenge_gate([pick], cfg, account)
    assert pick == snapshot
    assert account == FLAT_ACCOUNT
    assert cfg == CHALLENGE_5K


def test_stop_loss_check_can_be_disabled_by_config():
    cfg = dict(CHALLENGE_5K, stop_loss_obligatory=False)
    result = prop_challenge_gate([make_pick(stop_loss=None)], cfg, FLAT_ACCOUNT)
    assert len(result.accepted) == 1
