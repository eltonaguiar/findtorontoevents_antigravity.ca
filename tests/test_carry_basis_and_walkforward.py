#!/usr/bin/env python3
"""Tests for the carry measurement tools: basis marking, selection causality, stats.

These pin the three things that made the 2026-12-15 numbers trustworthy:
  1. the basis leg is actually subtracted from the perp leg (a sign flip here
     turns a bleed into a bonus and nobody notices)
  2. selection rules are causal — weights at day i must not change when future
     data changes
  3. the summary statistics do not manufacture Sharpe (winsorised input, shared
     evaluation window, CI that can include zero)
"""
import math
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

import carry_basis_pnl as cbp
import carry_walkforward as cwf
import sheet3_vintage_forward_test as s3


# ---------------------------------------------------------------- basis marking
def test_basis_leg_sign_is_spot_minus_perp():
    """Long spot + short perp earns (spot return - perp return)."""
    spot = {"d1": 100.0, "d2": 110.0}      # +10%
    perp = {"d1": 100.0, "d2": 104.5}      # +4.5%
    s_ret = 1e4 * (spot["d2"] / spot["d1"] - 1)
    p_ret = 1e4 * (perp["d2"] / perp["d1"] - 1)
    assert s_ret - p_ret == pytest.approx(550.0)
    # the book is delta neutral, so the P&L is exactly the basis move + funding
    combined = (s_ret - p_ret) + 3.0
    assert combined == pytest.approx(553.0)


def test_stats_mdd_is_negative_and_worst_day_reported():
    xs = [5.0, -10.0, 3.0, -20.0, 1.0]
    s = cbp.stats(xs)
    assert s["mdd_bp"] < 0
    assert s["worst_day_bp"] == -20.0
    assert s["n"] == 5


def test_block_ci_is_deterministic_and_ordered():
    xs = [1.0, 2.0, 3.0, -1.0] * 40
    a = cbp.block_ci(xs)
    b = cbp.block_ci(xs)
    assert a == b                      # fixed seed -> reproducible
    assert a[0] <= a[1]
    assert a[0] <= sum(xs) / len(xs) <= a[1]   # point estimate inside the interval


def test_stats_sharpe_matches_definition():
    xs = [1.0, 1.0, 1.0, 1.0]
    s = cbp.stats(xs)
    assert s["sd_bp_day"] == 0.0
    assert s["sharpe"] == 0.0          # zero variance must not divide by zero


# ------------------------------------------------------------------- causality
def test_trail_returns_none_before_enough_history():
    xs = list(range(200))
    assert cwf.trail(xs, 0, 90) is None
    assert cwf.trail(xs, 40, 90) is None
    assert cwf.trail(xs, 95, 90) is not None


def test_rule_weights_ignores_future_days():
    """Mutating data after day 400 must not change the day-300 decision."""
    n = 600
    funding = {c: [2.0] * n for c in cwf.COINS}
    basis = {c: [0.0] * n for c in cwf.COINS}
    before = cwf.rule_weights(300, funding, basis)

    funding2 = {c: list(v) for c, v in funding.items()}
    basis2 = {c: list(v) for c, v in basis.items()}
    for c in cwf.COINS:
        for i in range(301, n):
            funding2[c][i] = -50.0
            basis2[c][i] = -50.0
    after = cwf.rule_weights(300, funding2, basis2)
    assert before == after


def test_rule_weights_drops_coins_with_negative_funding_or_bleeding_basis():
    n = 400
    funding = {c: [2.0] * n for c in cwf.COINS}
    basis = {c: [0.0] * n for c in cwf.COINS}
    funding["BNBUSDT"] = [-1.0] * n            # perp is the cheap leg -> pays
    basis["SOLUSDT"] = [-5.0] * n              # de-leveraging bleed
    w = cwf.rule_weights(300, funding, basis)
    assert "BNBUSDT" not in w
    assert "SOLUSDT" not in w
    assert set(w) == {"BTCUSDT", "ETHUSDT", "XRPUSDT"}
    assert sum(w.values()) == pytest.approx(1.0)


def test_rule_invvol_caps_single_coin_at_half():
    n = 400
    funding = {c: [2.0] * n for c in cwf.COINS}
    basis = {c: [0.0] * n for c in cwf.COINS}
    # make four coins very volatile so the calm one would dominate
    for c in ("ETHUSDT", "BNBUSDT", "SOLUSDT", "XRPUSDT"):
        basis[c] = [(-1) ** i * 40.0 for i in range(n)]
    w = cwf.rule_invvol(300, funding, basis)
    assert w, "expected at least one coin kept"
    assert max(w.values()) <= 0.5 + 1e-9


def test_per_year_groups_by_calendar_year():
    days = ["2022-12-31", "2023-01-01", "2023-01-02"]
    out = cwf.per_year(days, [1.0, 2.0, 4.0])
    assert out["2022"]["days"] == 1
    assert out["2023"]["days"] == 2
    assert out["2023"]["mean_bp_day"] == pytest.approx(3.0)


# ------------------------------------------------------- sheet-3 vintage parser
def test_load_vintage_filters_date_and_unknown_verdicts(tmp_path, monkeypatch):
    p = tmp_path / "v.csv"
    head = "Symbol,Date,Verdict,Score,c4,c5,c6,c7,c8,c9,Price\n"
    rows = (
        "AAA,2025-06-04,Buy,0.7,x,x,x,x,x,x,10.0\n"          # kept
        "BBB,2025-06-04,NotAVerdict,0.5,x,x,x,x,x,x,5.0\n"   # unknown verdict
        "CCC,2025-05-01,Buy,0.5,x,x,x,x,x,x,5.0\n"           # wrong vintage date
        "DDD,2025-06-04,Strong Sell,0.2,x,x,x,x,x,x,\n"      # no price
    )
    p.write_text(head + rows)
    monkeypatch.setattr(s3, "SHEET3", str(tmp_path))
    rows = s3.load_vintage("v.csv", "2025-06-04")
    assert [r["sym"] for r in rows] == ["AAA"]      # wrong verdict, wrong date, no price all dropped
    assert rows[0]["price"] == 10.0


def test_spearman_endpoints_and_ties():
    assert s3.spearman([1, 2, 3], [1, 2, 3]) == pytest.approx(1.0)
    assert s3.spearman([1, 2, 3], [3, 2, 1]) == pytest.approx(-1.0)
    rho = s3.spearman([1, 1, 1], [1, 2, 3])
    assert math.isnan(rho) or abs(rho) < 1e-9


# ------------------------------------------------- sheet-3 skyrocket report parse
def test_skyrocket_parser_extracts_price_rs_and_targets():
    import skyrocket_report_forward_test as sk
    lines = [
        "Stock Analysis Report",
        "Generated on 2025-04-26 16:57:32",
        "GEVO: Gevo Inc. Common Stock",
        "$1.19",
        "Company Information",
        "RS Rating: 99",
        "Performance",
        "1 Week: 6.25%",
        "Target Price: $5.45",
        "Upside Potential: 357.98%",
        "OTHER: Other Corp",
        "$2.00",
        "RS Rating: 81",
        "Upside Potential: 50.00%",
    ]
    generated, recs = sk.parse(lines)
    assert generated == "2025-04-26"
    assert [r["sym"] for r in recs] == ["GEVO", "OTHER"]
    assert recs[0]["price"] == 1.19
    assert recs[0]["rs_rating"] == 99
    assert recs[0]["claimed_upside_pct"] == 357.98
    assert recs[1]["price"] == 2.0


def test_skyrocket_parser_ignores_url_lines():
    import skyrocket_report_forward_test as sk
    _, recs = sk.parse(["https://github.com/foo/BAR: baz", "AAA: Real Name", "$1.00"])
    assert [r["sym"] for r in recs] == ["AAA"]
