"""Focused tests for alpha_engine/non_crypto_ab_tester.py (issue #2309).

Covers:
- first snapshot splits start_capital into shares at current prices
- later snapshots value carried shares, so NAV moves with prices
- a missing quote falls back to last known price instead of zeroing NAV
- run_ab_comparison persists positions and produces non-flat NAV in history
- off-hours run does not rewrite the report JSON
- fail-loud guard flags >5 tracked snapshots with identical NAV
- legacy flat snapshots (pre-tracking) are excluded from metrics/guard
"""
from __future__ import annotations

import json
import sys

import pytest

from alpha_engine import non_crypto_ab_tester as ab

PORTFOLIO = [{"symbol": "AAPL", "weight": 1.0}]


def _setup_paths(tmp_path, monkeypatch):
    monkeypatch.setattr(ab, "_DATA_DIR", tmp_path)
    monkeypatch.setattr(ab, "_HISTORY_FILE", tmp_path / "non_crypto_ab_history.json")
    monkeypatch.setattr(ab, "_REPORT_FILE", tmp_path / "non_crypto_ab_report.json")


def _all_symbols():
    return sorted({e["symbol"] for e in ab.PORTFOLIO_A + ab.PORTFOLIO_B})


def _positions_at(portfolio, price=100.0):
    return {e["symbol"]: 10_000.0 * e["weight"] / price for e in portfolio}


def test_initial_allocation_uses_full_capital():
    pv = ab.compute_portfolio_value(PORTFOLIO, {"AAPL": 100.0}, 10_000.0)
    assert pv["nav"] == 10_000.0
    assert pv["positions"]["AAPL"] == pytest.approx(100.0)
    assert pv["missing_symbols"] == []


def test_carried_positions_move_with_price():
    shares = ab.compute_portfolio_value(PORTFOLIO, {"AAPL": 100.0}, 10_000.0)["positions"]
    up = ab.compute_portfolio_value(PORTFOLIO, {"AAPL": 110.0}, 10_000.0, shares=shares)
    down = ab.compute_portfolio_value(PORTFOLIO, {"AAPL": 90.0}, 10_000.0, shares=shares)
    assert up["nav"] == 11_000.0
    assert down["nav"] == 9_000.0


def test_carried_positions_move_across_multiple_symbols():
    portfolio = [
        {"symbol": "AAPL", "weight": 0.5},
        {"symbol": "MSFT", "weight": 0.5},
    ]
    shares = ab.compute_portfolio_value(
        portfolio, {"AAPL": 100.0, "MSFT": 200.0}, 10_000.0
    )["positions"]
    assert shares["AAPL"] == pytest.approx(50.0)
    assert shares["MSFT"] == pytest.approx(25.0)
    pv = ab.compute_portfolio_value(
        portfolio, {"AAPL": 120.0, "MSFT": 160.0}, 10_000.0, shares=shares
    )
    # 50*120 + 25*160 = 6000 + 4000
    assert pv["nav"] == 10_000.0


def test_missing_quote_uses_last_known_price_and_keeps_position():
    shares = ab.compute_portfolio_value(PORTFOLIO, {"AAPL": 100.0}, 10_000.0)["positions"]
    pv = ab.compute_portfolio_value(
        PORTFOLIO, {}, 10_000.0, shares=shares, fallback_prices={"AAPL": 105.0}
    )
    assert pv["nav"] == 10_500.0
    assert pv["missing_symbols"] == ["AAPL"]
    assert pv["positions"]["AAPL"] == pytest.approx(100.0)


def test_run_ab_comparison_persists_positions_and_moves_nav(tmp_path, monkeypatch):
    _setup_paths(tmp_path, monkeypatch)
    symbols = _all_symbols()

    def priced(mult):
        return {sym: 100.0 * mult for sym in symbols}

    monkeypatch.setattr(ab, "fetch_prices", lambda syms: priced(1.0))
    res1 = ab.run_ab_comparison(force=True)
    assert res1["status"] == "ok"
    hist = json.loads((tmp_path / "non_crypto_ab_history.json").read_text())
    assert hist.get("tracking_started_at")
    assert hist["positions_a"] and hist["positions_b"]
    assert hist["portfolio_a"][-1]["nav"] == 10_000.0
    assert hist["portfolio_b"][-1]["nav"] == 10_000.0
    seeded_a = dict(hist["positions_a"])
    seeded_b = dict(hist["positions_b"])

    monkeypatch.setattr(ab, "fetch_prices", lambda syms: priced(1.1))
    res2 = ab.run_ab_comparison(force=True)
    assert res2["status"] == "ok"
    hist = json.loads((tmp_path / "non_crypto_ab_history.json").read_text())
    assert hist["portfolio_a"][-1]["nav"] == pytest.approx(11_000.0)
    assert hist["portfolio_b"][-1]["nav"] == pytest.approx(11_000.0)
    # share counts must be carried unchanged from the first snapshot
    assert hist["positions_a"] == pytest.approx(seeded_a)
    assert hist["positions_b"] == pytest.approx(seeded_b)
    assert res2["metrics_a"]["total_return_pct"] == 10.0
    assert res2["metrics_b"]["total_return_pct"] == 10.0
    assert ab.check_nav_variation(hist) is None


def test_off_hours_run_does_not_rewrite_report_or_history(tmp_path, monkeypatch):
    _setup_paths(tmp_path, monkeypatch)
    history = {
        "start_capital": 10_000.0,
        "portfolio_a": [{"timestamp": "2026-01-01T15:00:00+00:00", "nav": 10_000.0}],
        "portfolio_b": [{"timestamp": "2026-01-01T15:00:00+00:00", "nav": 10_000.0}],
    }
    (tmp_path / "non_crypto_ab_history.json").write_text(json.dumps(history))
    sentinel = '{"generated_at": "old"}'
    (tmp_path / "non_crypto_ab_report.json").write_text(sentinel)
    monkeypatch.setattr(ab, "_is_market_hours", lambda now=None: False)
    monkeypatch.setattr(sys, "argv", ["prog", "--report"])
    ab.main()
    assert (tmp_path / "non_crypto_ab_report.json").read_text() == sentinel
    assert json.loads((tmp_path / "non_crypto_ab_history.json").read_text()) == history


def test_check_nav_variation_flags_flat_tracked_nav():
    history = {
        "tracking_started_at": "2026-01-01T00:00:00+00:00",
        "portfolio_a": [
            {"timestamp": f"2026-01-0{i}T15:00:00+00:00", "nav": 10_000.0}
            for i in range(1, 7)
        ],
        "portfolio_b": [
            {"timestamp": f"2026-01-0{i}T15:00:00+00:00", "nav": 10_000.0}
            for i in range(1, 7)
        ],
    }
    err = ab.check_nav_variation(history)
    assert err is not None and "portfolio_a" in err


def test_check_nav_variation_ignores_legacy_flat_snapshots():
    history = {
        "tracking_started_at": "2026-12-01T00:00:00+00:00",
        "portfolio_a": [
            {"timestamp": "2026-03-01T15:00:00+00:00", "nav": 10_000.0}
            for _ in range(6)
        ]
        + [{"timestamp": "2026-12-01T15:00:00+00:00", "nav": 10_100.0}],
        "portfolio_b": [
            {"timestamp": "2026-03-01T15:00:00+00:00", "nav": 10_000.0}
            for _ in range(6)
        ]
        + [{"timestamp": "2026-12-01T15:00:00+00:00", "nav": 10_100.0}],
    }
    assert ab.check_nav_variation(history) is None


def test_main_exits_nonzero_when_tracked_nav_never_moves(tmp_path, monkeypatch):
    _setup_paths(tmp_path, monkeypatch)
    # main() -> run_ab_comparison() returns EARLY, printing "Market closed ... Use --force",
    # when _is_market_hours() is False, so the flat-NAV guard is never reached. Without this
    # pin the test only passes during NYSE hours: it reds every ci-tests shard 2 run after
    # the close (observed on PR #2404, 2026-12-15T21:22Z, "DID NOT RAISE SystemExit").
    monkeypatch.setattr(ab, "_is_market_hours", lambda now=None: True)
    symbols = _all_symbols()
    old_snaps = [
        {"timestamp": f"2026-01-0{i}T15:00:00+00:00", "nav": 10_000.0}
        for i in range(1, 6)
    ]
    history = {
        "start_capital": 10_000.0,
        "tracking_started_at": "2026-01-01T00:00:00+00:00",
        "positions_a": _positions_at(ab.PORTFOLIO_A, 100.0),
        "positions_b": _positions_at(ab.PORTFOLIO_B, 100.0),
        "portfolio_a": list(old_snaps),
        "portfolio_b": list(old_snaps),
    }
    (tmp_path / "non_crypto_ab_history.json").write_text(json.dumps(history))
    monkeypatch.setattr(ab, "fetch_prices", lambda syms: {sym: 100.0 for sym in symbols})
    monkeypatch.setattr(sys, "argv", ["prog"])
    with pytest.raises(SystemExit) as cm:
        ab.main()
    assert cm.value.code == 1
