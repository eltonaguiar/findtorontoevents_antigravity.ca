"""Gate 7 contract tests: monkey_test_benchmark output <-> replay_harness reader.

Guards the regression where the generator emitted `null_p95` while the gate
read `p95_pf`, so the Monte-Carlo significance gate never actually fired
(missing/malformed artifacts degraded to a warning). Stdlib + pytest only;
no DB, no network (the cursor is faked).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "tools"))

from tools import monkey_test_benchmark as mt  # noqa: E402
from tools import replay_harness as rh  # noqa: E402

CANDIDATE = [0.02] * 30
UNIVERSE = [0.01, -0.01] * 200


# --------------------------------------------------------------------------- #
# Shape contract: generator output parses with the gate reader
# --------------------------------------------------------------------------- #
class TestShapeContract:
    @pytest.mark.parametrize("stat", ["tstat", "pf"])
    def test_generator_emits_p95_pf_and_keeps_null_p95(self, stat):
        res = mt.monkey_test(CANDIDATE, UNIVERSE, n_iter=200, stat=stat)
        assert res["p95_pf"] is not None  # the key the Gate 7 reader reads
        assert res["null_p95"] is not None  # kept for compatibility
        assert isinstance(res["p95_pf"], float)

    def test_p95_pf_equals_null_p95_on_pf_stat_path(self):
        res = mt.monkey_test(CANDIDATE, UNIVERSE, n_iter=200, stat="pf")
        assert res["p95_pf"] == res["null_p95"]

    def test_cli_artifact_parses_with_gate_reader(self, tmp_path):
        payload = {"by_asset_class": {"CRYPTO": mt.monkey_test(
            CANDIDATE, UNIVERSE, n_iter=200, stat="pf")}}
        path = tmp_path / "monkey_test_benchmark_CRYPTO.json"
        path.write_text(json.dumps(payload))
        p95, src = rh.latest_monkey_p95("CRYPTO", reports_dir=tmp_path)
        assert p95 == pytest.approx(payload["by_asset_class"]["CRYPTO"]["p95_pf"])
        assert src == str(path)

    def test_global_shape_still_accepted(self, tmp_path):
        (tmp_path / "monkey_test_benchmark_CRYPTO.json").write_text(
            json.dumps({"p95_pf": 1.42}))
        p95, _ = rh.latest_monkey_p95("CRYPTO", reports_dir=tmp_path)
        assert p95 == 1.42


# --------------------------------------------------------------------------- #
# Fail loud: missing file -> own-universe computed gate (never a warning);
# malformed artifact -> hard error
# --------------------------------------------------------------------------- #
class TestFailLoud:
    def test_no_artifact_returns_none_not_silence(self, tmp_path):
        assert rh.latest_monkey_p95("CRYPTO", reports_dir=tmp_path) == (None, None)

    def test_missing_file_computes_from_own_universe(self, tmp_path, monkeypatch):
        seen = {}

        def fake_build(cur, deduped, asset_class, horizon_bars):
            seen["costs"] = rh.DEFAULT_COSTS_BPS.get(asset_class.upper(), 8)
            # flipped pool in pct (as replay_set returns pnl_net in pct), net
            # of DEFAULT_COSTS_BPS — mostly losses, as a flipped winner is.
            return [-2.0, 1.0, -1.0, 0.5, -0.5, 1.5] * 10, len(deduped)

        monkeypatch.setattr(rh, "build_monkey_pool", fake_build)
        main_m = {"pf_net": 1.9}
        gate = rh.monkey_gate(None, [{}] * 30, "CRYPTO", 48, main_m,
                              candidate_returns=[0.02] * 30,
                              reports_dir=tmp_path)
        assert gate["source"] == "computed"
        assert gate["pool_n"] == 60
        assert gate["costs_bps_rt"] == seen["costs"] == rh.DEFAULT_COSTS_BPS["CRYPTO"]
        assert gate["p95_pf"] is not None
        assert gate["pass"] == (main_m["pf_net"] > gate["p95_pf"])

    @pytest.mark.parametrize("content", [
        "{not json",
        json.dumps({"null_p95": 1.7}),                       # old generator shape
        json.dumps({"by_asset_class": {"CRYPTO": {"null_p95": 1.7}}}),
        json.dumps({"by_asset_class": {"CRYPTO": {"p95_pf": "abc"}}}),
        json.dumps([1, 2, 3]),
    ])
    def test_malformed_artifact_raises(self, tmp_path, content):
        (tmp_path / "monkey_test_benchmark_CRYPTO.json").write_text(content)
        with pytest.raises(ValueError, match="Gate 7"):
            rh.latest_monkey_p95("CRYPTO", reports_dir=tmp_path)

    def test_malformed_artifact_raises_through_gate(self, tmp_path):
        (tmp_path / "monkey_test_benchmark_CRYPTO.json").write_text("{not json")
        with pytest.raises(ValueError, match="Gate 7"):
            rh.monkey_gate(None, [{}], "CRYPTO", 48, {"pf_net": 1.0},
                           candidate_returns=[0.01], reports_dir=tmp_path)

    def test_empty_own_universe_pool_raises(self, tmp_path, monkeypatch):
        monkeypatch.setattr(rh, "build_monkey_pool",
                            lambda *a, **k: ([], 0))
        with pytest.raises(ValueError, match="candidate-own-universe"):
            rh.monkey_gate(None, [], "CRYPTO", 48, {"pf_net": 1.0},
                           candidate_returns=[0.01], reports_dir=tmp_path)


# --------------------------------------------------------------------------- #
# End-to-end smoke with a tiny sample (fake cursor; no DB)
# --------------------------------------------------------------------------- #
class _FakeCursor:
    """Serves canned 1h bars: price drifts up 0.2%/bar after entry."""

    def __init__(self):
        self.calls = 0

    def execute(self, sql, params):
        self.params = params
        self.calls += 1

    def fetchall(self):
        # timestamp > entry: 60 rising bars (high>=close, low<=close spans)
        start = int(self.params[1])
        rows = []
        price = 100.0
        for i in range(1, 61):
            price *= 1.002
            rows.append((start + i * 3_600_000, price, price * 0.999, price * 1.001))
        return rows


class TestEndToEndSmoke:
    def test_flip_direction(self):
        assert rh._flip_direction("LONG") == "SHORT"
        assert rh._flip_direction("BUY") == "SHORT"
        assert rh._flip_direction("SHORT") == "LONG"
        assert rh._flip_direction(None) == "SHORT"

    def test_tiny_sample_gate_fires(self, tmp_path):
        # 30 LONG candidates over up-drifting bars (all TP_HIT winners);
        # flipped pool = same paths shorted -> losers. Gate must compute a
        # real p95_pf and pass the strong candidate (pf >> null p95).
        trades = [{
            "symbol": "BTC-USD", "direction": "LONG",
            "_entry_ms": 1_700_000_000_000 + i * 86_400_000,
            "entry": 100.0, "tp": 110.0, "sl": 95.0,
        } for i in range(30)]
        results = rh.replay_set(_FakeCursor(), trades, "CRYPTO", 48,
                                rh.DEFAULT_COSTS_BPS["CRYPTO"] / 10000.0)
        assert len(results) == 30
        main_m = rh.metrics_block(results)
        gate = rh.monkey_gate(_FakeCursor(), trades, "CRYPTO", 48, main_m,
                              candidate_returns=[r["pnl_net"] / 100.0 for r in results],
                              reports_dir=tmp_path)
        assert gate["source"] == "computed"
        assert gate["pool_n"] == 30
        assert gate["pass"] is True  # candidate PF beats the flipped null p95
