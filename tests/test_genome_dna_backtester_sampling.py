"""Tests for the genome DNA backtester sampling-cap honesty fix (#2297).

The backtester used to print "Backtesting 300146 strategies" while evaluating
only `strategies_to_test[:50]` in file order. These tests pin the fix:
  * a cap stays (full 300k x symbols does not fit the job budget),
  * but the subset is a seeded uniform random sample across ALL candidates,
  * logs + backtest_results.json report evaluated vs total honestly,
  * quality_scores.json carries the same sampling basis label.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
GENOME_DIR = REPO_ROOT / "genome"
for _p in (str(REPO_ROOT), str(GENOME_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import dna_backtester as bt  # noqa: E402
from dna_backtester import (  # noqa: E402
    DEFAULT_MAX_STRATEGIES_PER_SYMBOL,
    sample_strategies,
)
from dna_engine import create_strategy_dna  # noqa: E402


def test_default_cap_is_explicit_and_bounded():
    assert 50 < DEFAULT_MAX_STRATEGIES_PER_SYMBOL <= 2000


def test_sample_is_deterministic_unbiased_across_full_set():
    candidates = [f"strategy_{i}" for i in range(1000)]
    selected, info = sample_strategies(candidates, max_per_symbol=50, seed=42)
    assert len(selected) == 50
    assert len(set(selected)) == 50
    assert info == {
        "total_available": 1000,
        "evaluated": 50,
        "max_per_symbol": 50,
        "seed": 42,
        "policy": "seeded_uniform_random_sample_across_all_candidates",
        "coverage_pct": 5.0,
    }
    # deterministic for the same seed
    again, _ = sample_strategies(candidates, max_per_symbol=50, seed=42)
    assert again == selected
    # a different seed gives a different sample
    other, _ = sample_strategies(candidates, max_per_symbol=50, seed=7)
    assert other != selected
    # NOT the deterministic prefix, and drawn from across the full range
    assert selected != candidates[:50]
    indices = [int(s.split("_")[1]) for s in selected]
    assert max(indices) >= 500


def test_no_sampling_when_candidates_fit_under_cap():
    candidates = ["a", "b", "c"]
    selected, info = sample_strategies(candidates, max_per_symbol=10, seed=42)
    assert selected == candidates
    assert info["policy"] == "full_candidate_set"
    assert info["evaluated"] == info["total_available"] == 3
    assert info["coverage_pct"] == 100.0


def _write_market(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    base = 1_700_000_000_000
    candles = []
    price = 100.0
    for i in range(120):
        close = price * (1 + ((i % 7) - 3) / 1000.0)
        candles.append([base + i * 3600_000, price, close * 1.001, close * 0.999, close, 1000.0])
        price = close
    (path / "BTC_USDT_1h.json").write_text(
        json.dumps({"symbol": "BTC/USDT", "timeframe": "1h", "candles": candles}),
        encoding="utf-8",
    )


def _write_permutations(results_dir: Path, n: int) -> None:
    results_dir.mkdir(parents=True, exist_ok=True)
    perms = [
        create_strategy_dna(f"S{i}", timeframe="1h", primary_indicator="EMA").to_dict()
        for i in range(n)
    ]
    (results_dir / "permutations.json").write_text(
        json.dumps({"permutations": perms}), encoding="utf-8"
    )


class _FakeResult:
    def __init__(self, strategy, symbol):
        self.strategy = strategy
        self.symbol = symbol

    def to_dict(self):
        return {
            "strategy_id": self.strategy.strategy_id,
            "symbol": self.symbol,
            "total_trades": 0,
            "win_rate": 0.0,
            "sharpe_ratio": 0.0,
        }


def test_cli_logs_evaluated_vs_total_and_records_basis(tmp_path, monkeypatch, capsys):
    data_dir = tmp_path / "market"
    results_dir = tmp_path / "results"
    _write_market(data_dir)
    _write_permutations(results_dir, 120)

    calls = []

    class FakeBacktester:
        def __init__(self, *a, **k):
            pass

        def run_backtest(self, strat, df, symbol):
            calls.append((strat.strategy_id, symbol))
            return _FakeResult(strat, symbol)

    monkeypatch.setattr(bt, "DNABacktester", FakeBacktester)

    rc = bt.main([
        "--symbols", "BTC",
        "--data-dir", str(data_dir),
        "--results-dir", str(results_dir),
        "--max-strategies-per-symbol", "10",
        "--sample-seed", "7",
    ])
    assert rc == 0
    out = capsys.readouterr().out
    assert len(calls) == 10
    assert "Sampling policy: seeded_uniform_random_sample_across_all_candidates" in out
    assert "10 of 120 candidate strategies" in out
    assert "Backtesting 10 of 120 strategies on BTCUSDT" in out
    assert "Completed 10 backtests (10/10 attempted, 0 failed)" in out
    assert "10 of 120 permutations per symbol" in out

    payload = json.loads((results_dir / "backtest_results.json").read_text(encoding="utf-8"))
    assert payload["total_permutations_available"] == 120
    assert payload["evaluated_per_symbol"] == 10
    assert payload["total_backtests"] == 10
    assert payload["failed_backtests"] == 0
    assert payload["sampling"]["policy"] == "seeded_uniform_random_sample_across_all_candidates"
    assert payload["sampling"]["seed"] == 7
    assert "10 of 120 permutations per symbol" in payload["sampling_basis"]
    assert len(payload["results"]) == 10


def test_cli_reports_full_set_when_under_cap(tmp_path, monkeypatch, capsys):
    data_dir = tmp_path / "market"
    results_dir = tmp_path / "results"
    _write_market(data_dir)
    _write_permutations(results_dir, 4)

    class FakeBacktester:
        def __init__(self, *a, **k):
            pass

        def run_backtest(self, strat, df, symbol):
            return _FakeResult(strat, symbol)

    monkeypatch.setattr(bt, "DNABacktester", FakeBacktester)
    rc = bt.main([
        "--symbols", "BTC",
        "--data-dir", str(data_dir),
        "--results-dir", str(results_dir),
        "--max-strategies-per-symbol", "10",
    ])
    assert rc == 0
    out = capsys.readouterr().out
    assert "Backtesting 4 of 4 strategies on BTCUSDT" in out
    payload = json.loads((results_dir / "backtest_results.json").read_text(encoding="utf-8"))
    assert payload["sampling"]["policy"] == "full_candidate_set"
    assert payload["total_permutations_available"] == 4
    assert payload["evaluated_per_symbol"] == 4


def test_quality_score_payload_carries_sampling_basis(tmp_path):
    results_dir = tmp_path / "results"
    results_dir.mkdir(parents=True)
    (results_dir / "backtest_results.json").write_text(json.dumps({
        "total_permutations_available": 300146,
        "evaluated_per_symbol": 500,
        "sampling": {
            "total_available": 300146,
            "evaluated": 500,
            "max_per_symbol": 500,
            "seed": 42,
            "policy": "seeded_uniform_random_sample_across_all_candidates",
            "coverage_pct": 0.1666,
        },
        "sampling_basis": "500 of 300146 permutations per symbol (policy=seeded_uniform_random_sample_across_all_candidates, seed=42, coverage=0.1666%)",
        "results": [{
            "strategy_id": "S1",
            "dna_hash": "abc",
            "symbol": "BTCUSDT",
            "total_trades": 5,
            "win_rate": 0.6,
            "profit_factor": 1.5,
            "sharpe_ratio": 1.2,
        }],
    }), encoding="utf-8")

    proc = subprocess.run(
        [sys.executable, "genome/quality_engine.py", "--score-all",
         "--results-dir", str(results_dir)],
        cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    assert "Backtest basis: 500 of 300146 permutations per symbol" in proc.stdout
    scored = json.loads((results_dir / "quality_scores.json").read_text(encoding="utf-8"))
    assert scored["total_permutations_available"] == 300146
    assert scored["evaluated_per_symbol"] == 500
    assert scored["sampling"]["seed"] == 42
    assert "500 of 300146 permutations per symbol" in scored["sampling_basis"]
