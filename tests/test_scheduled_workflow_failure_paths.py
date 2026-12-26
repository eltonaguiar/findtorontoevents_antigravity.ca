"""Exercise failure paths without installing packages, scanning or syncing a DB."""
import ast
import contextlib
import copy
import io
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]


def _alpha_step(name):
    workflow = yaml.safe_load(
        (ROOT / ".github/workflows/alpha-engine-live.yml").read_text()
    )
    return next(
        s for job in workflow["jobs"].values() for s in job["steps"]
        if s.get("name") == name
    )


def _bash(script):
    return subprocess.run(
        ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", script],
        capture_output=True, text=True, timeout=30,
    )


@pytest.mark.parametrize("required_rc,optional_rc", [(17, 0), (0, 23), (0, 0)])
def test_required_install_failure_is_not_hidden_by_optional_catboost(required_rc, optional_rc):
    script = _alpha_step("Install dependencies")["run"]
    stub = (
        f'pip() {{ if [ "$2" = catboost ]; then return {optional_rc}; '
        f"else return {required_rc}; fi; }}\n"
    )
    result = _bash(stub + script)
    assert result.returncode == required_rc, result.stdout + result.stderr
    if required_rc:
        assert "catboost unavailable" not in result.stdout


@pytest.mark.parametrize("state,expected_rc", [("success", 0), ("transient", 1), ("auth", 1)])
def test_mysql_sync_retry_preserves_final_failure(tmp_path, state, expected_rc):
    script = _alpha_step("Full MySQL sync (all sources)")["run"]
    script = script.replace("/tmp/sync_", str(tmp_path / "sync_"))
    message = "(1045, synthetic rejection)" if state == "auth" else "synthetic result"
    status = 0 if state == "success" else 17
    stub = (
        f"python() {{ printf '%s\\n' '{message}'; return {status}; }}\n"
        "sleep() { :; }\ncurl() { printf '%s' fixture-runner; }\n"
        "AUDIT_DB_USER=fixture\n"
    )
    result = _bash(stub + script)
    assert result.returncode == expected_rc, result.stdout + result.stderr
    assert (tmp_path / "sync_2.log").exists() == (state == "transient")
    if state == "transient":
        assert "::error::Full MySQL sync failed twice" in result.stdout


def _bridge_output():
    source = ROOT / "tools/hyro_quan_bridge.py"
    module = ast.parse(source.read_text())
    main = next(n for n in module.body if isinstance(n, ast.FunctionDef) and n.name == "main")
    start = next(
        i for i, n in enumerate(main.body)
        if isinstance(n, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "payload" for t in n.targets)
    )
    wrapper = ast.parse("def emit(payload, args, errors):\n    pass\n")
    wrapper.body[0].body = copy.deepcopy(main.body[start + 1:])
    ast.fix_missing_locations(wrapper)
    namespace = {"json": json, "Path": Path, "sys": sys}
    exec(compile(wrapper, str(source), "exec"), namespace)
    return namespace["emit"]


@pytest.mark.parametrize("save", [False, True])
def test_bridge_verbose_serializes_numpy_with_and_without_save(tmp_path, save):
    np = pytest.importorskip("numpy")
    emit = _bridge_output()
    payload = {"symbols": {"BTCUSDT": {
        "approved": np.bool_(True), "votes": np.int64(3),
        "score": np.float32(0.5), "series": np.array([1, 2]),
    }}}
    output = tmp_path / "bridge.json"
    args = SimpleNamespace(
        save=save, verbose=True, output=str(output),
        symbols=["BTCUSDT"], allow_symbol_regression=False,
    )
    stdout = io.StringIO()
    with contextlib.redirect_stdout(stdout):
        assert emit(payload, args, {}) == 0
    printed = stdout.getvalue()
    rendered = json.loads(printed[printed.index("{"):])
    assert rendered["symbols"]["BTCUSDT"] == {
        "approved": True, "votes": 3, "score": 0.5, "series": [1, 2],
    }
    assert output.exists() == save
    if save:
        assert json.loads(output.read_text()) == rendered
        output.write_text(json.dumps({"symbols": {"BTCUSDT": {}, "ETHUSDT": {}}}))
        previous = output.read_bytes()
        assert emit(payload, args, {}) == 2
        assert output.read_bytes() == previous


@pytest.mark.parametrize("step", [
    "ML Strategy Reviver",
    "Merge ML Predictor picks",
    "Run Polymarket signals",
    "Run Kalshi signals",
    "Run PM Macro Overlay (Fed rate correlation)",
    "Capture PM odds history + lead/lag report",
    "Check top picks outcomes",
    "Track Smart Picks performance",
    "Pipeline Health Monitor",
])
def test_data_producing_masked_steps_fail_loud(step):
    """#2774: a failed data-producing step must fail the job, not echo and stay green."""
    script = _alpha_step(step)["run"]
    result = _bash("python() { return 1; }\n" + script)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "::error" in result.stdout, result.stdout


def test_pm_leadlag_strict_propagates_failure(monkeypatch):
    """#2789 rework: the analyzer's __main__ swallowed every exception (exit 0),
    so the step guard was unreachable; --strict must re-raise."""
    from prediction_market_agents import pm_lead_lag_analyzer as pm

    def boom():
        raise RuntimeError("synthetic pm lead/lag failure")

    monkeypatch.setattr(pm, "run", boom)
    assert pm.main([]) == 0
    with pytest.raises(RuntimeError):
        pm.main(["--strict"])


def test_health_monitor_step_asks_for_critical_failure():
    """#2789 rework: main() exits 1 only with --fail-on-critical (default 0)."""
    script = _alpha_step("Pipeline Health Monitor")["run"]
    stub = 'python() { case "$*" in *--fail-on-critical*) return 1 ;; esac; return 0; }\n'
    result = _bash(stub + script)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "::error" in result.stdout, result.stdout
