import ast
import subprocess
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[1]


def test_timed_phase_reports_success_and_failure(capsys):
    from alpha_engine.phase_timing import timed_phase

    with timed_phase("success"):
        pass
    with pytest.raises(ValueError):
        with timed_phase("failure"):
            raise ValueError("boom")
    output = capsys.readouterr().out
    assert "[PHASE TIMING] success: " in output
    assert "status=ok" in output
    assert "[PHASE TIMING] failure: " in output
    assert "status=failed" in output


def test_timing_output_failure_does_not_change_scan_behavior(monkeypatch):
    import builtins
    from alpha_engine.phase_timing import PhaseTimer, timed_phase

    def broken_print(*args, **kwargs):
        raise OSError("closed output")

    monkeypatch.setattr(builtins, "print", broken_print)
    with timed_phase("success"):
        pass
    with pytest.raises(ValueError, match="original"):
        with timed_phase("failure"):
            raise ValueError("original")
    PhaseTimer().mark("checkpoint")


@pytest.mark.parametrize(
    "filename, calls",
    [
        ("production_scanner.py", {"fetch_market_context", "run_generation", "run_validation", "run_tweaker", "apply_quality_gates"}),
        ("forward_validator.py", {"fetch_market_data", "fetch_context_data", "run_strategies", "rank_and_filter_signals"}),
    ],
)
def test_expensive_calls_have_phase_timers(filename, calls):
    tree = ast.parse((ROOT / "alpha_engine" / filename).read_text(encoding="utf-8"))
    timed_calls = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.With) and any(
            isinstance(item.context_expr, ast.Call)
            and isinstance(item.context_expr.func, ast.Name)
            and item.context_expr.func.id == "timed_phase"
            for item in node.items
        ):
            timed_calls.update(
                child.func.id
                for child in ast.walk(node)
                if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
            )
    assert calls <= timed_calls


def test_full_cycle_steps_preserve_order_and_failure_policy(tmp_path):
    workflow = yaml.safe_load((ROOT / ".github/workflows/alpha-engine-live.yml").read_text())
    steps = workflow["jobs"]["alpha-engine"]["steps"]
    cache = next(i for i, step in enumerate(steps) if step.get("name") == "Warm CoinGecko ADV cache")
    scan = next(i for i, step in enumerate(steps) if step.get("name") == "Full cycle (validate + generate + tweak)")
    assert scan == cache + 1
    assert "python tools/coingecko_adv_fetcher.py --top 500" in steps[cache]["run"]
    assert "python alpha_engine/production_scanner.py" in steps[scan]["run"]
    assert "if" not in steps[cache] and "if" not in steps[scan]
    assert steps[cache]["env"]["PYTHONPATH"] == steps[scan]["env"]["PYTHONPATH"]
    assert steps[scan]["env"]["ALPHA_CONFLUENCE"] == "1"

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    python = fake_bin / "python"
    python.write_text("#!/bin/sh\nexit 7\n")
    python.chmod(0o755)
    env = {"PATH": f"{fake_bin}:/usr/bin:/bin"}
    cache_run = subprocess.run(["bash", "-eo", "pipefail", "-c", steps[cache]["run"]], env=env, capture_output=True, text=True)
    scan_run = subprocess.run(["bash", "-eo", "pipefail", "-c", steps[scan]["run"]], env=env, capture_output=True, text=True)
    assert cache_run.returncode == 0
    assert "::warning" in cache_run.stdout
    assert scan_run.returncode == 7
    assert "::error" in scan_run.stdout
