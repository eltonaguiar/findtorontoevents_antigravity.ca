"""Tests for tools/copy_trading_validation_gate.py.

Run: python3 -m pytest tests/test_copy_trading_validation_gate.py -q
"""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.copy_trading_validation_gate import (  # noqa: E402
    CLASS_TRIAL_ESTIMATES,
    build_series,
    format_board,
    format_table,
    load_records,
    main,
    max_drawdown,
    run_gate,
    run_gate_by_class,
    trade_return,
    bootstrap_ruin,
)


# ---------------------------------------------------------------------------
# Fixtures / helpers
# ---------------------------------------------------------------------------
def synthetic_series(n=300, mean=0.008, sd=0.02, start=datetime(2026, 1, 1, tzinfo=timezone.utc),
                     step_days=1.0, seed=0):
    rng = np.random.default_rng(seed)
    rets = rng.normal(mean, sd, n)
    return [(start + timedelta(days=step_days * i), float(r)) for i, r in enumerate(rets)]


DASHBOARD_RECORD = {
    "strategy": "vwap-reversion-scout",
    "side": "long",
    "entry": 93.5653,
    "exit": 84.571727,
    "fees": 12.0,
    "pnl": -973.208162,
    "ret_pct": -9.6121,
    "opened": "2026-11-18",
    "closed": "2026-11-20",
    "notional_usd": 10000.0,
    "asset_class": "EQUITY",
    "cost_model": "net: 6 bps/side on both legs of 10000 notional",
}

FORWARD_RECORD = {
    "asset_class": "CRYPTO",
    "closed_at": "2026-11-18T01:10:27+00:00",
    "entry_px": 72.62,
    "exit_px": 74.7986,
    "fees": 0.0,
    "funding": 0.0,
    "hypothesis_id": "H-119",
    "side": "LONG",
    "symbol": "SOLUSDT",
}

SHORT_RECORD = {
    "asset_class": "CRYPTO",
    "closed_at": "2026-12-01T00:00:00Z",
    "entry_px": 100.0,
    "exit_px": 90.0,
    "side": "short",
    "strategy": "short-test",
}


# ---------------------------------------------------------------------------
# trade_return
# ---------------------------------------------------------------------------
class TestTradeReturn:
    def test_explicit_net_ret_pct_wins(self):
        assert trade_return(DASHBOARD_RECORD) == pytest.approx(-0.096121)

    def test_price_and_side_long(self):
        assert trade_return(FORWARD_RECORD) == pytest.approx((74.7986 - 72.62) / 72.62)

    def test_price_and_side_short_is_sign_flipped(self):
        assert trade_return(SHORT_RECORD) == pytest.approx(0.10)

    def test_pnl_over_notional(self):
        rec = {"pnl": 50.0, "notional_usd": 1000.0}
        assert trade_return(rec) == pytest.approx(0.05)

    def test_cost_bps_applied_only_without_cost_model(self):
        bare = dict(SHORT_RECORD)
        costed = dict(SHORT_RECORD, cost_model="net")
        assert trade_return(bare, cost_bps=6) == pytest.approx(0.10 - 2 * 6 / 10000)
        assert trade_return(costed, cost_bps=6) == pytest.approx(0.10)

    def test_fees_subtracted(self):
        rec = {"entry_px": 100.0, "exit_px": 100.0, "fees": 10.0, "notional": 1000.0, "side": "long"}
        assert trade_return(rec) == pytest.approx(-0.01)

    def test_unknown_returns_none(self):
        assert trade_return({"side": "long"}) is None

    def test_zero_entry_is_none(self):
        assert trade_return({"entry_px": 0, "exit_px": 5, "side": "long"}) is None


# ---------------------------------------------------------------------------
# Loading / grouping
# ---------------------------------------------------------------------------
class TestLoading:
    def test_jsonl_roundtrip(self, tmp_path):
        p = tmp_path / "l.jsonl"
        p.write_text(
            "\n".join(json.dumps(r) for r in (DASHBOARD_RECORD, FORWARD_RECORD)) + "\n",
            encoding="utf-8",
        )
        assert len(load_records(p)) == 2

    def test_json_list(self, tmp_path):
        p = tmp_path / "l.json"
        p.write_text(json.dumps([DASHBOARD_RECORD, FORWARD_RECORD]), encoding="utf-8")
        assert len(load_records(p)) == 2

    def test_json_wrapper_key(self, tmp_path):
        p = tmp_path / "l.json"
        p.write_text(json.dumps({"trades": [DASHBOARD_RECORD]}), encoding="utf-8")
        assert len(load_records(p)) == 1

    def test_blank_lines_and_garbage_skipped(self, tmp_path):
        p = tmp_path / "l.jsonl"
        p.write_text(json.dumps(DASHBOARD_RECORD) + "\nnot json\n\n", encoding="utf-8")
        assert len(load_records(p)) == 1

    def test_asset_class_filter(self):
        series, stats = build_series([DASHBOARD_RECORD, FORWARD_RECORD], asset_class="CRYPTO")
        assert list(series) == ["H-119"]
        assert stats["dropped_asset_class"] == 1
        assert stats["used"] == 1

    def test_strategy_key_fallbacks(self):
        series, _ = build_series([DASHBOARD_RECORD])
        assert list(series) == ["vwap-reversion-scout"]

    def test_missing_time_dropped(self):
        rec = dict(SHORT_RECORD)
        rec.pop("closed_at")
        _, stats = build_series([rec])
        assert stats["dropped_no_time"] == 1

    def test_series_sorted_by_time(self):
        a = dict(SHORT_RECORD, closed_at="2026-12-02T00:00:00Z", strategy="s")
        b = dict(SHORT_RECORD, closed_at="2026-12-01T00:00:00Z", strategy="s")
        series, _ = build_series([a, b])
        times = [t for t, _ in series["s"]]
        assert times == sorted(times)


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------
class TestMetrics:
    def test_max_drawdown_monotonic_up_is_zero(self):
        assert max_drawdown(np.array([0.01] * 10)) == pytest.approx(0.0)

    def test_max_drawdown_known_value(self):
        # +1, -3, +0.5 -> peak 1, trough -2 -> dd 3
        assert max_drawdown(np.array([1.0, -3.0, 0.5])) == pytest.approx(3.0)

    def test_bootstrap_ruin_needs_sample(self):
        assert bootstrap_ruin(np.array([0.0] * 10)) is None

    def test_bootstrap_ruin_deterministic(self):
        rng = np.random.default_rng(1)
        rets = rng.normal(-0.01, 0.05, 200)
        assert bootstrap_ruin(rets) == bootstrap_ruin(rets)

    def test_losing_stream_has_high_ruin(self):
        rets = -np.abs(np.random.default_rng(2).normal(0.02, 0.01, 300))
        assert bootstrap_ruin(rets) == pytest.approx(1.0)


# ---------------------------------------------------------------------------
# Gate verdicts
# ---------------------------------------------------------------------------
class TestGate:
    def test_single_strategy_still_gets_annual_sharpe(self):
        report = run_gate({"solo": synthetic_series(n=300, mean=0.02, sd=0.01, seed=21)}, n_trials=1)
        solo = report["strategies"][0]
        assert report["pbo"] is None
        assert solo["annual_sharpe"] is not None
        assert solo["annual_sharpe"] > 0
        assert "daily buckets" in solo["annual_sharpe_source"]

    def test_flat_days_are_counted_not_dropped(self):
        # Same 60 trades, one per 2 days vs one per day: the sparse trader trades
        # half as often, so its annualized Sharpe must not be higher.
        dense = synthetic_series(n=120, mean=0.01, sd=0.02, step_days=1, seed=22)
        sparse = synthetic_series(n=120, mean=0.01, sd=0.02, step_days=2, seed=22)
        a = run_gate({"d": dense}, n_trials=1)["strategies"][0]["annual_sharpe"]
        b = run_gate({"s": sparse}, n_trials=1)["strategies"][0]["annual_sharpe"]
        assert a is not None and b is not None
        assert b < a

    def test_single_strategy_cannot_produce_pbo(self):
        report = run_gate({"only": synthetic_series(n=200)})
        assert report["pbo"] is None
        assert "PBO" in (report["pbo_reason"] or "") or "strategy" in (report["pbo_reason"] or "")

    def test_insufficient_sample_is_not_a_pass(self):
        report = run_gate({"tiny": synthetic_series(n=10)})
        assert report["overall_verdict"] == "insufficient_data"
        assert report["strategies"][0]["verdict"] == "insufficient_data"

    def test_strong_edge_passes(self):
        series = {
            "edge-a": synthetic_series(n=300, mean=0.02, sd=0.01, seed=3),
            "edge-b": synthetic_series(n=300, mean=0.015, sd=0.01, seed=4),
        }
        report = run_gate(series, n_trials=1)
        a = next(r for r in report["strategies"] if r["strategy"] == "edge-a")
        assert a["verdict"] == "pass", a["reasons"]
        assert a["dsr"] > 0.95

    def test_noise_is_rejected_by_dsr(self):
        series = {
            "noise-a": synthetic_series(n=300, mean=0.0, sd=0.02, seed=5),
            "noise-b": synthetic_series(n=300, mean=0.0, sd=0.02, seed=6),
        }
        report = run_gate(series, n_trials=500)
        assert report["overall_verdict"] == "reject"
        for r in report["strategies"]:
            assert r["verdict"] == "reject"
            assert any("dsr" in reason for reason in r["reasons"])

    def test_pbo_computed_with_two_variants(self):
        series = {
            "v1": synthetic_series(n=200, seed=7),
            "v2": synthetic_series(n=200, seed=8),
        }
        report = run_gate(series)
        assert report["pbo"] is not None
        assert 0.0 <= report["pbo"] <= 1.0
        assert report["pbo_matrix"]["rows"] >= 2

    def test_threshold_override_changes_verdict(self):
        series = {"edge": synthetic_series(n=150, mean=0.02, sd=0.01, seed=9)}
        strict = run_gate(series, n_trials=1, thresholds={"min_trades": 1000})
        loose = run_gate(series, n_trials=1, thresholds={"min_trades": 10})
        assert strict["strategies"][0]["verdict"] == "insufficient_data"
        assert loose["strategies"][0]["verdict"] == "pass"

    def test_report_is_json_serialisable(self):
        report = run_gate({"a": synthetic_series(n=120), "b": synthetic_series(n=120, seed=2)})
        json.dumps(report)

    def test_table_renders(self):
        report = run_gate({"a": synthetic_series(n=120)})
        text = format_table(report)
        assert "VERDICT" in text and "a" in text


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
class TestCLI:
    def _ledger(self, tmp_path, n=300, mean=0.02, sd=0.01):
        rows = []
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        rng = np.random.default_rng(11)
        for i in range(n):
            entry = 100.0
            exit_px = entry * (1 + float(rng.normal(mean, sd)))
            rows.append({
                "strategy": "cli-strat",
                "side": "long",
                "entry_px": entry,
                "exit_px": exit_px,
                "closed_at": (start + timedelta(days=i)).isoformat(),
                "asset_class": "CRYPTO",
            })
        p = tmp_path / "ledger.jsonl"
        p.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
        return p

    def test_exit_0_on_pass(self, tmp_path):
        p = self._ledger(tmp_path)
        assert main(["--ledger", str(p), "--min-trades", "200"]) == 0

    def test_exit_1_on_reject(self, tmp_path):
        p = self._ledger(tmp_path, mean=-0.02)
        assert main(["--ledger", str(p), "--min-trades", "200"]) == 1

    def test_exit_2_on_insufficient(self, tmp_path):
        p = self._ledger(tmp_path, n=20)
        assert main(["--ledger", str(p)]) == 2

    def test_exit_3_on_missing_file(self, tmp_path):
        assert main(["--ledger", str(tmp_path / "nope.jsonl")]) == 3

    def test_writes_report(self, tmp_path):
        p = self._ledger(tmp_path)
        out = tmp_path / "out" / "report.json"
        main(["--ledger", str(p), "--out", str(out)])
        data = json.loads(out.read_text(encoding="utf-8"))
        assert data["overall_verdict"] in ("pass", "reject")
        assert data["ledger"]["load"]["used"] == 300


# ---------------------------------------------------------------------------
# Per-asset-class board
# ---------------------------------------------------------------------------
def _mixed_records(n_crypto=300, n_equity=5, mean=0.008, seed=3):
    rows = []
    rng = np.random.default_rng(seed)
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    for i in range(n_crypto):
        rows.append({
            "hypothesis_id": "H-CRYPTO",
            "asset_class": "CRYPTO",
            "side": "long",
            "entry_px": 100.0,
            "exit_px": 100.0 * (1 + float(rng.normal(mean, 0.02))),
            "closed_at": (start + timedelta(days=i)).isoformat(),
        })
    for i in range(n_equity):
        rows.append({
            "hypothesis_id": "H-EQUITY",
            "asset_class": "EQUITY",
            "side": "long",
            "entry_px": 50.0,
            "exit_px": 50.0 * (1 + float(rng.normal(mean, 0.02))),
            "closed_at": (start + timedelta(days=i)).isoformat(),
        })
    return rows


class TestGateByClass:
    def test_splits_the_ledger_by_asset_class(self):
        board = run_gate_by_class(_mixed_records())
        classes = {c["asset_class"]: c for c in board["classes"]}
        assert set(classes) == {"CRYPTO", "EQUITY"}
        assert classes["CRYPTO"]["ledger_rows"] == 300
        assert classes["EQUITY"]["ledger_rows"] == 5
        assert board["n_classes"] == 2

    def test_board_verdict_is_the_worst_class(self):
        # CRYPTO passes its own gates, EQUITY is far below min_trades: the board
        # must not let the well-sampled class carry the thin one.
        board = run_gate_by_class(_mixed_records())
        classes = {c["asset_class"]: c for c in board["classes"]}
        assert classes["CRYPTO"]["overall_verdict"] == "pass"
        assert classes["EQUITY"]["overall_verdict"] == "insufficient_data"
        assert board["overall_verdict"] == "insufficient_data"

    def test_reject_dominates_the_board(self):
        rows = _mixed_records(mean=-0.02)
        board = run_gate_by_class(rows)
        assert board["overall_verdict"] == "reject"

    def test_flagged_strategies_name_the_failures(self):
        board = run_gate_by_class(_mixed_records(mean=-0.02))
        flagged = {(f["asset_class"], f["strategy"]) for f in board["flagged_strategies"]}
        assert ("CRYPTO", "H-CRYPTO") in flagged
        for f in board["flagged_strategies"]:
            assert f["verdict"] in ("reject", "insufficient_data")
        # A failing class always carries at least one written reason.
        assert all(f["reasons"] for f in board["flagged_strategies"]
                   if f["verdict"] == "reject")

    def test_estimate_policy_raises_trials_above_observed(self):
        # One hypothesis key understates the search; the class estimate is the
        # conservative multiple-testing count and must win.
        rows = [r for r in _mixed_records() if r["asset_class"] == "CRYPTO"]
        board = run_gate_by_class(rows, trials_policy="estimate")
        cls = board["classes"][0]
        assert cls["n_trials"] == CLASS_TRIAL_ESTIMATES["CRYPTO"]
        assert "estimate" in cls["n_trials_source"]

    def test_observed_policy_uses_the_ledger_key_count(self):
        rows = [r for r in _mixed_records() if r["asset_class"] == "CRYPTO"]
        board = run_gate_by_class(rows, trials_policy="observed")
        assert board["classes"][0]["n_trials"] == 1

    def test_explicit_n_trials_overrides_both_policies(self):
        rows = [r for r in _mixed_records() if r["asset_class"] == "CRYPTO"]
        for policy in ("estimate", "observed"):
            board = run_gate_by_class(rows, n_trials=7, trials_policy=policy)
            assert board["classes"][0]["n_trials"] == 7
            assert board["classes"][0]["n_trials_source"] == "explicit"

    def test_unknown_asset_class_is_kept_not_dropped(self):
        rows = [{
            "hypothesis_id": "H-X", "side": "long", "entry_px": 10.0,
            "exit_px": 11.0, "closed_at": "2026-01-01T00:00:00+00:00",
        }]
        board = run_gate_by_class(rows)
        assert board["classes"][0]["asset_class"] == "UNKNOWN"

    def test_empty_ledger_is_insufficient_not_pass(self):
        board = run_gate_by_class([])
        assert board["overall_verdict"] == "insufficient_data"
        assert board["n_classes"] == 0
        assert board["classes"] == []

    def test_format_board_renders_verdicts(self):
        text = format_board(run_gate_by_class(_mixed_records(mean=-0.02)))
        assert "BOARD VERDICT: REJECT" in text
        assert "CRYPTO" in text
        assert "FLAGGED STRATEGIES" in text


class TestBoardCli:
    def _ledger(self, tmp_path):
        p = tmp_path / "mixed.jsonl"
        p.write_text("\n".join(json.dumps(r) for r in _mixed_records()) + "\n",
                     encoding="utf-8")
        return p

    def test_out_board_implies_by_class_and_writes_board(self, tmp_path):
        p = self._ledger(tmp_path)
        out = tmp_path / "data" / "board.json"
        code = main(["--ledger", str(p), "--out-board", str(out)])
        board = json.loads(out.read_text(encoding="utf-8"))
        assert board["n_classes"] == 2
        assert code == 2          # EQUITY is under-sampled
        assert board["ledger"]["rows"] == 305

    def test_by_class_and_asset_class_are_exclusive(self, tmp_path):
        p = self._ledger(tmp_path)
        assert main(["--ledger", str(p), "--by-asset-class", "--asset-class", "CRYPTO"]) == 3

    def test_exit_0_when_every_class_passes(self, tmp_path):
        rows = [r for r in _mixed_records() if r["asset_class"] == "CRYPTO"]
        p = tmp_path / "crypto.jsonl"
        p.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
        assert main(["--ledger", str(p), "--by-asset-class", "--min-trades", "200"]) == 0


def test_non_finite_dsr_and_pbo_become_null_and_strict_json_safe(monkeypatch):
    import tools.copy_trading_validation_gate as gate

    monkeypatch.setattr(gate, "deflated_sharpe", lambda *a, **kw: float("nan"))
    monkeypatch.setattr(gate, "cpcv_pbo", lambda *a, **kw: float("nan"))
    series = {
        "s1": synthetic_series(n=30, seed=1),
        "s2": synthetic_series(n=30, seed=2),
    }
    rep = gate.run_gate(series, n_trials=4)
    assert rep["pbo"] is None
    assert "non-finite" in (rep["pbo_reason"] or "")
    assert all(r["dsr"] is None for r in rep["strategies"])
    json.dumps(rep, allow_nan=False)
