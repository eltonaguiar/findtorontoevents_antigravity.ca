"""Contract tests for the incubator promotion gates.

Regression cover for the 2026-12-11 PoC: the drawdown cap was dead code in
promote_to_paper.py (MAX_DRAWDOWN = -0.20 compared against positive metadata)
and the pipeline gate was bypassed by a negative-signed drawdown.

Paper only: no capital, no trade recommendations.
"""
import pytest

from incubator.shared_infra import fingerprinter as fingerprinter_mod
from incubator.shared_infra import sandbox as sandbox_mod
from incubator.shared_infra.fingerprinter import StrategyFingerprinter
from incubator.validation import pipeline as pipeline_mod
from incubator.validation import promote_to_paper

STRATEGY_CODE = '''
import numpy as np
def signals(df):
    rsi = df["close"].rolling(14).mean()
    return (df["close"] > rsi).astype(int)
'''


def _meta(max_drawdown, sharpe=1.4, win_rate=0.55):
    return {
        "status": "backtest_passed",
        "backtest_metrics": {
            "sharpe": sharpe,
            "win_rate": win_rate,
            "max_drawdown": max_drawdown,
        },
    }


@pytest.mark.parametrize("dd", [0.35, -0.35, 0.668, 0.21])
def test_promotion_rejects_drawdown_over_cap(dd):
    ok, reason = promote_to_paper.should_promote(_meta(dd))
    assert not ok, f"DD {dd} should be rejected"
    assert "Max DD" in reason


@pytest.mark.parametrize("dd", [0.10, -0.10, 0.0, 0.20])
def test_promotion_accepts_drawdown_at_or_under_cap(dd):
    ok, reason = promote_to_paper.should_promote(_meta(dd))
    assert ok, f"DD {dd} should qualify, got: {reason}"


def test_promotion_still_enforces_sharpe_and_win_rate():
    assert not promote_to_paper.should_promote(_meta(0.05, sharpe=0.7))[0]
    assert not promote_to_paper.should_promote(_meta(0.05, win_rate=0.40))[0]


def test_signal_pattern_accepts_dicts_and_bare_numbers():
    fp = StrategyFingerprinter()
    dicts = [{"direction": 1}, {"direction": -1}, {"direction": 0}]
    numbers = [1, -1, 0]
    assert fp._compute_signal_pattern(dicts) == fp._compute_signal_pattern(numbers)


def _pipeline_in_tmp(tmp_path, monkeypatch):
    monkeypatch.setattr(sandbox_mod, "SANDBOX_ROOT", tmp_path / "agents")
    monkeypatch.setattr(fingerprinter_mod, "REGISTRY_FILE", tmp_path / "registry.json")
    monkeypatch.setattr(pipeline_mod, "PROMOTION_TARGET", tmp_path / "promotion")
    return pipeline_mod.ValidationPipeline()


@pytest.mark.parametrize("dd", [0.35, -0.35])
def test_pipeline_rejects_drawdown_over_cap(tmp_path, monkeypatch, dd):
    pipeline = _pipeline_in_tmp(tmp_path, monkeypatch)
    report = pipeline.validate_backtest(
        "test_agent",
        "dd_case",
        {"metrics": {"sharpe": 1.4, "win_rate": 0.55, "max_drawdown": dd, "dsr_probability": 0.85},
         "trades": [{"direction": 1}] * 30},
        STRATEGY_CODE,
    )
    assert report.result.value == "fail"
    assert "Drawdown" in report.reason


def test_pipeline_accepts_clean_strategy(tmp_path, monkeypatch):
    pipeline = _pipeline_in_tmp(tmp_path, monkeypatch)
    report = pipeline.validate_backtest(
        "test_agent",
        "clean_case",
        {"metrics": {"sharpe": 1.4, "win_rate": 0.55, "max_drawdown": 0.10, "dsr_probability": 0.85},
         "trades": [{"direction": 1}] * 30},
        STRATEGY_CODE,
    )
    assert report.result.value == "pass", report.reason
