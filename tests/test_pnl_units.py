"""Unit tests for the shared pnl_pct unit contract (alpha_engine/pnl_units.py).

Context: alpha_engine/data/closed_picks.json had mixed units (1259 percent rows
from rapid_fire/active_picks_sync/universal_price_enricher, 547 fraction rows
from the resolver). statistical_validator.py then divided every value by 100,
turning percent rows into 100x-too-small returns. These tests pin the shared
converter and the writer/reader boundaries that now agree on FRACTION.
"""
from __future__ import annotations

import json

import pytest

from alpha_engine.pnl_units import (
    FRACTION,
    PERCENT,
    implied_return,
    infer_unit,
    normalize_pick,
    normalize_picks,
    to_fraction,
    to_fraction_value,
    to_percent,
)


# ─────────────────────────────────────────────────────────── core conversion ─
def test_percent_row_with_prices_returns_fraction():
    pick = {"pnl_pct": 2.5, "entry_price": 100.0, "exit_price": 102.5, "direction": "LONG"}
    assert infer_unit(pick) == PERCENT
    assert to_fraction(pick) == pytest.approx(0.025)


def test_fraction_row_with_prices_stays_fraction():
    pick = {"pnl_pct": -0.025, "entry_price": 100.0, "exit_price": 97.5, "direction": "LONG"}
    assert infer_unit(pick) == FRACTION
    assert to_fraction(pick) == pytest.approx(-0.025)


def test_short_direction_uses_inverted_price_implied_sign():
    # SHORT 100 -> 97.5 is a +2.5% move; percent row 2.5 must convert to 0.025.
    pick = {"pnl_pct": 2.5, "entry_price": 100.0, "exit_price": 97.5, "direction": "SHORT"}
    assert to_fraction(pick) == pytest.approx(0.025)
    assert to_percent(pick) == pytest.approx(2.5)


def test_small_value_disambiguated_by_prices_not_by_abs_gt_1():
    # 0.5 stored with a +0.5% move is a PERCENT value (0.5% == 0.005).
    percent_small = {"pnl_pct": 0.5, "entry_price": 100.0, "exit_price": 100.5, "direction": "LONG"}
    assert infer_unit(percent_small) == PERCENT
    assert to_fraction(percent_small) == pytest.approx(0.005)

    # 0.005 stored with the same move is a FRACTION value (0.5%).
    fraction_small = {"pnl_pct": 0.005, "entry_price": 100.0, "exit_price": 100.5, "direction": "LONG"}
    assert infer_unit(fraction_small) == FRACTION
    assert to_fraction(fraction_small) == pytest.approx(0.005)


def test_sign_flipped_row_is_still_identified_as_fraction():
    # The 2026-12-25 CL=F row: SHORT, 80.93 -> 79.2717 implies +0.02049, but the
    # resolver stored -0.02049 because it ignored `direction`. Unit inference
    # compares magnitudes, so it stays a fraction and the stored sign is preserved.
    pick = {
        "symbol": "CL=F", "direction": "SHORT", "signal_type": None,
        "entry_price": 80.93, "exit_price": 79.2717443, "pnl_pct": -0.02049,
    }
    assert implied_return(pick) == pytest.approx(0.02049, abs=1e-4)
    assert infer_unit(pick) == FRACTION
    assert to_fraction(pick) == pytest.approx(-0.02049)


def test_no_price_evidence_falls_back_to_magnitude_then_default():
    assert infer_unit({"pnl_pct": 2.0}) == PERCENT
    assert to_fraction({"pnl_pct": 2.0}) == pytest.approx(0.02)
    assert infer_unit({"pnl_pct": 0.02}) == FRACTION
    assert to_fraction({"pnl_pct": 0.02}) == pytest.approx(0.02)
    # explicit default decides the ambiguous <=1 case
    assert to_fraction({"pnl_pct": 0.5}, default=PERCENT) == pytest.approx(0.005)
    assert to_fraction({"pnl_pct": 0.5}, default=FRACTION) == pytest.approx(0.5)


def test_non_numeric_and_bool_are_none():
    for bad in (None, "0.5", True, False, float("nan"), float("inf")):
        assert to_fraction({"pnl_pct": bad}) is None
        assert to_percent({"pnl_pct": bad}) is None
    assert to_fraction(None) is None


def test_implied_return_requires_positive_prices():
    assert implied_return({"entry_price": 0, "exit_price": 101}) is None
    assert implied_return({"entry_price": 100}) is None
    assert implied_return({"entry_price": 100, "exit_price": 102, "direction": "LONG"}) == pytest.approx(0.02)


def test_normalize_pick_reports_change_and_is_idempotent():
    pick = {"pnl_pct": 2.5, "entry_price": 100.0, "exit_price": 102.5, "direction": "LONG"}
    assert normalize_pick(pick, target=FRACTION) is True
    assert pick["pnl_pct"] == pytest.approx(0.025)
    assert normalize_pick(pick, target=FRACTION) is False  # already normalized


def test_normalize_picks_counts_only_changed_rows():
    rows = [
        {"pnl_pct": 2.5, "entry_price": 100.0, "exit_price": 102.5, "direction": "LONG"},
        {"pnl_pct": 0.025, "entry_price": 100.0, "exit_price": 102.5, "direction": "LONG"},
        {"pnl_pct": None},
    ]
    assert normalize_picks(rows, target=FRACTION) == 1
    assert rows[0]["pnl_pct"] == pytest.approx(0.025)
    assert rows[1]["pnl_pct"] == pytest.approx(0.025)
    assert rows[2]["pnl_pct"] is None


def test_to_fraction_value_converts_explicit_percent():
    pick = {"entry_price": 100.0, "exit_price": 102.5, "direction": "LONG"}
    assert to_fraction_value(2.5, pick, default=PERCENT) == pytest.approx(0.025)
    assert to_fraction_value(None, pick) is None


# ──────────────────────────────────────────────────────────── writer/reader ─
def _load_root_statistical_validator():
    """Import the REPO-ROOT statistical_validator.py by path.

    ``alpha_engine/statistical_validator.py`` has the same module name and the
    alpha_engine directory is on sys.path once forward_validator is imported,
    so a plain ``import statistical_validator`` can resolve to the wrong file.
    """
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "statistical_validator.py"
    spec = importlib.util.spec_from_file_location("_root_statistical_validator", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_statistical_validator_load_returns_handles_mixed_units(tmp_path):
    load_returns = _load_root_statistical_validator().load_returns

    rows = [
        {"pnl_pct": 2.5, "entry_price": 100.0, "exit_price": 102.5, "direction": "LONG"},
        {"pnl_pct": -0.025, "entry_price": 100.0, "exit_price": 97.5, "direction": "LONG"},
        {"pnl_pct": 0.5, "entry_price": 100.0, "exit_price": 100.5, "direction": "LONG"},
        {"pnl_pct": 0.005, "entry_price": 100.0, "exit_price": 100.5, "direction": "LONG"},
        {"pnl_pct": 0.03, "entry_price": 9.46, "exit_price": 9.1762, "direction": "SHORT"},
        {"pnl_pct": None},
    ]
    p = tmp_path / "closed.json"
    p.write_text(json.dumps(rows), encoding="utf-8")
    rets = load_returns(p)
    assert rets.tolist() == pytest.approx([0.025, -0.025, 0.005, 0.005, 0.03])


def test_statistical_validator_cli_reports_normalized_returns(tmp_path):
    mod = _load_root_statistical_validator()
    StatisticalValidator, load_returns = mod.StatisticalValidator, mod.load_returns

    rows = []
    for _ in range(20):
        rows.append({"pnl_pct": 2.0, "entry_price": 100.0,
                     "exit_price": 102.0, "direction": "LONG"})
        rows.append({"pnl_pct": -0.01, "entry_price": 100.0,
                     "exit_price": 99.0, "direction": "LONG"})
    p = tmp_path / "closed.json"
    p.write_text(json.dumps(rows), encoding="utf-8")
    rets = load_returns(p)
    res = StatisticalValidator(n_bootstrap=100, n_monte_carlo=100).comprehensive_validation(rets)
    assert res["sample_size"] == 40
    # 20 x +2.0% and 20 x -1.0% -> mean +0.5% as a fraction
    assert res["mean_return"] == pytest.approx(0.005)


def test_forward_validator_load_closed_picks_preserves_large_fraction(tmp_path, monkeypatch):
    from alpha_engine import forward_validator as fv

    path = tmp_path / "closed_picks.json"
    # +115% is a legitimate fraction (>1) with matching prices; it must not be /100.
    rows = [
        {"symbol": "BTCUSDT", "direction": "LONG", "entry_price": 100.0,
         "exit_price": 215.0, "pnl_pct": 1.15, "status": "WON"},
        {"symbol": "ETHUSDT", "direction": "LONG", "entry_price": 100.0,
         "exit_price": 102.5, "pnl_pct": 2.5, "status": "WON"},
    ]
    path.write_text(json.dumps(rows), encoding="utf-8")
    monkeypatch.setattr(fv, "CLOSED_PICKS_PATH", path)
    monkeypatch.setattr(fv, "DATA_DIR", tmp_path)
    loaded = fv.load_closed_picks()
    assert loaded[0]["pnl_pct"] == pytest.approx(1.15)
    assert loaded[1]["pnl_pct"] == pytest.approx(0.025)
    # the normalized value must be written back to disk
    on_disk = json.loads(path.read_text(encoding="utf-8"))
    assert on_disk[1]["pnl_pct"] == pytest.approx(0.025)


def test_forward_validator_save_closed_picks_normalizes_before_write(tmp_path, monkeypatch):
    from alpha_engine import forward_validator as fv

    path = tmp_path / "closed_picks.json"
    monkeypatch.setattr(fv, "CLOSED_PICKS_PATH", path)
    monkeypatch.setattr(fv, "CLOSED_PICKS_ARCHIVE_PATH", tmp_path / "closed_picks.archive.jsonl")
    monkeypatch.setattr(fv, "DATA_DIR", tmp_path)
    monkeypatch.setattr(fv, "CLOSED_PICKS_RETENTION", 10)
    picks = [
        {"id": "pct-row", "symbol": "BTCUSDT", "direction": "LONG",
         "entry_price": 100.0, "exit_price": 102.5, "pnl_pct": 2.5},
        {"id": "frac-row", "symbol": "ETHUSDT", "direction": "LONG",
         "entry_price": 100.0, "exit_price": 97.5, "pnl_pct": -0.025},
    ]
    fv.save_closed_picks(picks)
    on_disk = json.loads(path.read_text(encoding="utf-8"))
    by_id = {p["id"]: p for p in on_disk}
    assert by_id["pct-row"]["pnl_pct"] == pytest.approx(0.025)
    assert by_id["frac-row"]["pnl_pct"] == pytest.approx(-0.025)


def test_validate_picks_honours_direction_when_signal_type_missing(tmp_path, monkeypatch):
    import sys
    from datetime import datetime, timezone
    from pathlib import Path
    from alpha_engine import forward_validator as fv

    # Keep the validator's side-effect state files out of the real data dir.
    # forward_validator imports these modules from alpha_engine/ via its own
    # sys.path entry, so patch the top-level module objects it actually uses.
    ae_dir = str(Path(fv.__file__).resolve().parent)
    if ae_dir not in sys.path:
        sys.path.insert(0, ae_dir)
    import online_learner, bandit_tp_sl, thompson_sampler  # noqa: E402
    monkeypatch.setattr(online_learner, "STATE_FILE", tmp_path / "online_learner_state.json")
    monkeypatch.setattr(bandit_tp_sl, "STATE_FILE", tmp_path / "bandit_tp_sl_state.json")
    monkeypatch.setattr(thompson_sampler, "STATE_FILE", tmp_path / "thompson_state.json")
    if getattr(fv, "_conformal_sizer", None) is not None:
        monkeypatch.setattr(fv._conformal_sizer, "_state_file", tmp_path / "conformal_state.json")

    now = datetime.now(timezone.utc)
    # SHORT pick that only carries `direction` (the feature_commodity_mom shape)
    pick = {
        "id": "short-no-signal-type",
        "symbol": "CL=F",
        "direction": "SHORT",
        "entry_price": 100.0,
        "take_profit": 90.0,
        "stop_loss": 105.0,
        "entry_date": now.strftime("%Y-%m-%d"),
        "category": "commodity",
        "strategy": "unit_test",
    }
    prices = {"CL=F": {"price": 88.0, "high": 89.0, "low": 87.0}}
    still, closed, _ = fv.validate_picks([dict(pick)], prices)
    assert not still
    assert len(closed) == 1
    closed_pick = closed[0]
    # SHORT favourable move: TP hit and POSITIVE fraction PnL
    assert closed_pick["exit_reason"] == "TP_HIT"
    assert closed_pick["pnl_pct"] > 0
    assert closed_pick["pnl_pct"] == pytest.approx((100.0 - closed_pick["exit_price"]) / 100.0, abs=1e-6)


def test_rapid_fire_merge_and_update_convert_units(tmp_path, monkeypatch):
    from alpha_engine import outcome_resolver as orr

    rf_path = tmp_path / "rapid_fire_closed.json"
    rf_rows = [
        {"symbol": "LINKUSDT", "direction": "SHORT", "strategy": "macd_crossover",
         "entry_price": 9.46, "exit_price": 9.1762, "pnl_pct": 3.0,
         "opened_at": "2026-03-16 02:20:16", "status": "WON"},
    ]
    rf_path.write_text(json.dumps(rf_rows), encoding="utf-8")
    monkeypatch.setattr(orr, "RAPID_FIRE_CLOSED_FILE", rf_path)
    monkeypatch.setattr(orr, "CLOSED_PICKS_FILE", tmp_path / "closed_picks.json")
    monkeypatch.setattr(orr, "RESOLVER_LOG_FILE", tmp_path / "resolver_log.json")
    monkeypatch.setattr(orr, "DASHBOARD_PAYLOAD_FILE", tmp_path / "missing.json")
    monkeypatch.setattr(orr, "QUAN_ENGINE_SIGNALS_PATH", tmp_path / "missing_signals.json")
    # An unresolved row makes run_outcome_resolver enter the resolve/save
    # branch (unresolved_before > 0).
    (tmp_path / "closed_picks.json").write_text(json.dumps([
        {"symbol": "PENDINGUSDT", "entry_price": 100.0, "exit_price": None,
         "pnl_pct": 0, "status": "CLOSED"},
    ]), encoding="utf-8")
    monkeypatch.setattr(orr, "resolve_outcomes", lambda picks, fetch_prices=True, dry_run=False: [])
    monkeypatch.setattr(orr, "_should_persist", lambda resolved, terminal_skipped, dry_run: True)
    monkeypatch.setattr(orr, "_load_quan_engine_closed_signals", lambda: [])
    monkeypatch.setattr(orr, "_load_rapid_fire_closed_picks", lambda: [])
    monkeypatch.setattr(orr, "_load_rapid_fire_now_picks", lambda: [])
    monkeypatch.setattr(orr, "_load_claude_gainer_ml_active_picks", lambda: [])
    monkeypatch.setattr(orr, "emit_alerts_from_resolver", lambda report: None, raising=False)

    report = orr.run_outcome_resolver(dry_run=False, mysql=False)
    assert report["rapid_fire_merged"] == 1
    saved = json.loads((tmp_path / "closed_picks.json").read_text(encoding="utf-8"))
    rf_saved = [r for r in saved if r.get("symbol") == "LINKUSDT"]
    assert len(rf_saved) == 1
    assert rf_saved[0]["pnl_pct"] == pytest.approx(0.03)
    # the rapid_fire source file itself stays in percent convention
    rf_disk = json.loads(rf_path.read_text(encoding="utf-8"))
    assert rf_disk[0]["pnl_pct"] == pytest.approx(3.0)

    # Reverse direction: resolver fraction -> rapid_fire percent
    updated = orr._update_rapid_fire_closed_picks(
        [{"symbol": "LINKUSDT", "opened_at": "2026-03-16 02:20:16",
          "entry_price": 9.46, "exit_price": 9.1762, "direction": "SHORT",
          "pnl_pct": 0.03, "status": "WON", "exit_reason": "TP_HIT"}],
        dry_run=False,
    )
    assert updated == 1
    rf_after = json.loads(rf_path.read_text(encoding="utf-8"))
    assert rf_after[0]["pnl_pct"] == pytest.approx(3.0)


def test_rapid_fire_now_pick_writes_fraction(tmp_path, monkeypatch):
    from alpha_engine import outcome_resolver as orr

    now_path = tmp_path / "now_picks.json"
    now_path.write_text(json.dumps([
        {"symbol": "ETHUSDT", "scan_time": "t1", "entry_price": 100.0, "direction": "LONG"},
    ]), encoding="utf-8")
    monkeypatch.setattr(orr, "RAPID_FIRE_NOW_FILE", now_path)
    picks = orr._load_rapid_fire_now_picks()
    # _load_rapid_fire_now_picks reads RAPID_FIRE_NOW_FILE; force a resolution result
    res = [{"symbol": "ETHUSDT", "scan_time": "t1", "entry_price": 100.0,
            "current_price": 102.0, "pnl_pct": 0.02, "outcome_1_5": "WON",
            "outcome_2_0": "WON", "exit_reason": "TP_1_5_HIT"}]
    assert orr._update_rapid_fire_now_picks(res, dry_run=False) == 1
    after = json.loads(now_path.read_text(encoding="utf-8"))
    # now_picks._resolved_pnl_pct is read as a fraction by dashboard_generator
    assert after[0]["_resolved_pnl_pct"] == pytest.approx(0.02)


def test_active_picks_sync_writes_fraction(tmp_path, monkeypatch):
    from alpha_engine import active_picks_sync as aps

    monkeypatch.setattr(aps, "ROOT", tmp_path)
    (tmp_path / "alpha_engine" / "data").mkdir(parents=True, exist_ok=True)
    pick = {
        "id": "sync-1", "source_system": "multi_asset_cot", "symbol": "AAPL",
        "asset_class": "EQUITY", "direction": "LONG", "entry_price": 100.0,
        "take_profit": 110.0, "stop_loss": 90.0, "strategy": "probe", "status": "OPEN",
    }
    verdict = aps.compute_verdict(pick, 111.0, max_hold_hours=168, win_threshold=0.0005)
    assert verdict is not None
    assert verdict["pnl_pct"] == pytest.approx(11.0)  # compute_verdict API stays percent
    aps.append_to_closed_picks_json([verdict])
    ledger = tmp_path / "alpha_engine" / "data" / "closed_picks.json"
    rows = json.loads(ledger.read_text(encoding="utf-8"))
    assert rows[0]["pnl_pct"] == pytest.approx(0.11)


def test_mysql_pick_to_row_converts_fraction_ledger_to_percent():
    from alpha_engine import mysql_trading_sync as m

    # fraction ledger row with matching prices -> DB percent
    row = m.pick_to_row({
        "id": "p1", "symbol": "BTCUSDT", "direction": "LONG", "category": "crypto",
        "entry_price": 100.0, "exit_price": 102.5, "pnl_pct": 0.025,
        "status": "WON", "exit_reason": "TP_HIT",
    })
    assert row["pnl_pct"] == pytest.approx(2.5)

    # percent-fed ledger row without exit_price keeps legacy behavior
    row2 = m.pick_to_row({
        "id": "p2", "symbol": "EURUSD", "direction": "LONG", "category": "forex",
        "entry_price": 1.08, "pnl_pct": -0.5, "status": "WON", "exit_reason": "TP_HIT",
    })
    assert row2["pnl_pct"] == pytest.approx(-0.5)


def test_benchmark_closed_ledger_accepts_fraction_and_percent_rows():
    from alpha_engine.benchmark_closed_ledger import benchmark_ledger

    rows = [
        {"symbol": "A", "strategy": "t", "asset_class": "EQUITY",
         "pnl_pct": 0.025, "entry_price": 100.0, "exit_price": 102.5,
         "direction": "LONG"},
        {"symbol": "B", "strategy": "t", "asset_class": "EQUITY",
         "pnl_pct": -2.5, "entry_price": 100.0, "exit_price": 97.5,
         "direction": "LONG"},
        {"symbol": "C", "strategy": "t", "asset_class": "EQUITY",
         "pnl_pct": 2.0},  # no prices: legacy percent default
    ]
    out = benchmark_ledger(rows, {}, "SPY")
    assert out["n"] == 3
    assert out["wins"] == 2
    # compound of +2.5%, -2.5%, +2.0% = 0.025*... (positive)
    assert out["cum_return"] == pytest.approx((1.025 * 0.975 * 1.02) - 1.0, abs=1e-9)


def test_engine_writer_force_close_all_fraction(tmp_path, monkeypatch):
    from alpha_engine import force_close_breached as fcb

    active_path = tmp_path / "active_picks.json"
    closed_path = tmp_path / "closed_picks.json"
    active = [{
        "id": "fc-1", "symbol": "BTCUSDT", "direction": "LONG", "category": "crypto",
        "entry_price": 100.0, "take_profit": 102.0, "stop_loss": 95.0,
        "created_at": "2026-12-20T00:00:00+00:00", "strategy": "t",
    }]
    active_path.write_text(json.dumps(active), encoding="utf-8")
    closed_path.write_text("[]", encoding="utf-8")
    monkeypatch.setattr(fcb, "ACTIVE_PICKS_FILE", active_path)
    monkeypatch.setattr(fcb, "CLOSED_PICKS_FILE", closed_path)
    monkeypatch.setattr(fcb, "fetch_prices_with_failover", lambda syms: {"BTCUSDT": 103.0})
    monkeypatch.setattr(fcb, "_fetch_yfinance_prices", lambda syms: {})
    monkeypatch.setattr(fcb, "_fetch_binance_24h_tickers", lambda: {})
    summary = fcb.force_close_all(dry_run=False)
    assert summary["tp_closed"] == 1
    closed = json.loads(closed_path.read_text(encoding="utf-8"))
    assert closed[0]["exit_reason"] == "TP_HIT"
    assert closed[0]["pnl_pct"] == pytest.approx(0.02)  # (102-100)/100 fraction


def test_engine_writer_universal_price_enricher_fraction(tmp_path, monkeypatch):
    from alpha_engine import universal_price_enricher as upe

    active = [{
        "id": "upe-1", "symbol": "BTCUSDT", "direction": "LONG", "category": "crypto",
        "entry_price": 100.0, "take_profit": 102.0, "stop_loss": 95.0,
        "created_at": "2026-12-20T00:00:00+00:00", "strategy": "t",
    }]
    # Existing closed ledger already in fraction
    closed_rows = [{
        "symbol": "ETHUSDT", "direction": "LONG", "entry_price": 100.0,
        "exit_price": 101.0, "pnl_pct": 0.01,
    }]
    closed_path = tmp_path / "closed_picks.json"
    closed_path.write_text(json.dumps(closed_rows), encoding="utf-8")
    monkeypatch.setattr(upe, "CLOSED_PICKS_FILE", closed_path)
    monkeypatch.setattr(upe, "ACTIVE_PICKS_FILE", tmp_path / "active_picks.json")
    monkeypatch.setattr(upe, "_fetch_all_binance_prices", lambda: {"BTCUSDT": 103.0})
    monkeypatch.setattr(upe, "_fetch_yfinance_prices", lambda syms: {})
    picks, summary = upe.enrich_all_picks(picks=active, save=False)
    assert summary["tp_hit"] == 1
    out = json.loads(closed_path.read_text(encoding="utf-8"))
    new_row = [r for r in out if r.get("id") == "upe-1"]
    assert len(new_row) == 1
    # Enricher closes at the live price (103): +3% stored as fraction 0.03
    assert new_row[0]["pnl_pct"] == pytest.approx(0.03)


def test_backfill_local_sources_records_outcomes_in_percent(tmp_path, monkeypatch):
    from audit_trail import backfill_local_sources as bls

    monkeypatch.setattr(bls, "REPO", tmp_path)
    monkeypatch.setattr(bls, "is_emission_allowed", lambda strategy, source: (True, ""))
    ledger = [
        {"symbol": "BTCUSDT", "direction": "LONG", "entry_price": 100.0,
         "exit_price": 102.5, "pnl_pct": 0.025, "status": "WON", "exit_reason": "TP_HIT",
         "strategy": "unit_test", "closed_at": "2026-12-01T00:00:00Z"},
        {"symbol": "ETHUSDT", "direction": "LONG", "entry_price": 100.0,
         "exit_price": 97.5, "pnl_pct": -2.5, "status": "LOST", "exit_reason": "SL_HIT",
         "strategy": "unit_test", "closed_at": "2026-12-01T01:00:00Z"},
    ]
    d = tmp_path / "alpha_engine" / "data"
    d.mkdir(parents=True)
    (d / "closed_picks.json").write_text(json.dumps(ledger), encoding="utf-8")

    executed = []

    class _Cur:
        rowcount = 1

        def execute(self, sql, params=None):
            executed.append((sql, params))

    picks_cnt, outcomes_cnt = bls.load_json_picks(
        _Cur(), "alpha_engine/data/closed_picks.json", "alpha_engine", is_closed=True,
    )
    assert picks_cnt == 2 and outcomes_cnt == 2
    outcome_rows = [p for sql, p in executed if "at_signal_outcomes" in sql]
    assert len(outcome_rows) == 2
    # pnl_pct is index 7 in the at_signal_outcomes tuple; both rows are percent
    assert [r[7] for r in outcome_rows] == pytest.approx([2.5, -2.5])
