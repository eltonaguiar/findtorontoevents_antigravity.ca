"""The anti-overfit gate must be able to FAIL (2026-11-20).

A gate that runs but cannot fail is not enforcement. These tests pin both
directions: a steady audit returns 0, an audit that got worse than the previous
one returns non-zero, and the CLI exit codes are checked through the real entry
points. 2026-11-21: the failure condition moved from "any strategy below the
floor" to "worse than the previous audit" -- see
tests/test_anti_overfit_gate_regression.py for the policy's own tests.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


def _run(args, **kw):
    return subprocess.run([sys.executable, *args], capture_output=True, text=True,
                          cwd=str(REPO), timeout=180, **kw)


def _payload(rows):
    return {"strategies": rows}


def test_sidecar_gate_passes_on_a_steady_audit(tmp_path):
    pytest.importorskip("pymysql")
    f = tmp_path / "ok.json"
    f.write_text(json.dumps({
        "strategies": [{"strategy": "a", "n": 50, "dsr": 0.60},
                       {"strategy": "b", "n": 50, "dsr": 0.99}],
        "dsr_pass_count": 6, "dsr_scored_count": 80, "dsr_pass_rate": 0.075,
        "dsr_prev_audit": {"pass_count": 6, "scored_count": 80},
    }))
    r = _run(["tools/anti_overfit_audit_sidecar.py", "--check-only", "--gate", "--in", str(f)])
    assert r.returncode == 0, r.stderr
    assert "PASS" in r.stderr and "6/80" in r.stderr

def test_sidecar_gate_fails_on_regression(tmp_path):
    pytest.importorskip("pymysql")
    f = tmp_path / "worse.json"
    f.write_text(json.dumps({
        "strategies": [{"strategy": "noise", "n": 50, "dsr": 0.31}],
        "dsr_pass_count": 2, "dsr_scored_count": 80, "dsr_pass_rate": 0.025,
        "dsr_prev_audit": {"pass_count": 6, "scored_count": 80},
    }))
    r = _run(["tools/anti_overfit_audit_sidecar.py", "--check-only", "--gate", "--in", str(f)])
    assert r.returncode == 2, (r.returncode, r.stderr)
    assert "regression" in r.stderr and "2/80" in r.stderr

def test_sidecar_missing_payload_is_an_error_not_a_pass(tmp_path):
    pytest.importorskip("pymysql")
    r = _run(["tools/anti_overfit_audit_sidecar.py", "--check-only", "--gate",
              "--in", str(tmp_path / "nope.json")])
    assert r.returncode == 3, (r.returncode, r.stderr)


def test_sidecar_without_gate_is_advisory(tmp_path):
    pytest.importorskip("pymysql")
    f = tmp_path / "bad.json"
    f.write_text(json.dumps(_payload([{"strategy": "noise", "n": 50, "dsr": 0.1}])))
    r = _run(["tools/anti_overfit_audit_sidecar.py", "--check-only", "--in", str(f)])
    assert r.returncode == 0 and "advisory" in r.stderr


def test_payload_without_pass_counts_is_an_error_not_a_pass(tmp_path):
    pytest.importorskip("pymysql")
    f = tmp_path / "null.json"
    f.write_text(json.dumps(_payload([{"strategy": "x", "n": 50, "dsr": None}])))
    r = _run(["tools/anti_overfit_audit_sidecar.py", "--check-only", "--gate", "--in", str(f)])
    assert r.returncode == 2, (r.returncode, r.stderr)
    assert "no usable pass counts" in r.stderr

def test_system_gate_treats_skip_as_failure():
    sys.path.insert(0, str(REPO / "tools"))
    import run_anti_overfit_audit as rao
    assert rao._gate_failures([{"source_system": "s", "deflated_sharpe": 0.5}], 0.95)
    assert rao._gate_failures([{"source_system": "s", "skipped": "insufficient sample"}], 0.95)
    assert not rao._gate_failures([{"source_system": "s", "deflated_sharpe": 0.96}], 0.95)


def test_workflow_gate_step_is_blocking_and_after_deploy():
    yaml = pytest.importorskip("yaml")
    doc = yaml.safe_load((REPO / ".github/workflows/audit-dashboard.yml").read_text())
    steps = doc["jobs"]["generate-and-deploy"]["steps"]
    names = [s.get("name", "") for s in steps]
    gate = [s for s in steps if s.get("name", "").startswith("Anti-overfit GATE")]
    assert len(gate) == 1, names
    assert gate[0].get("continue-on-error") in (None, False)
    deploy_i = [i for i, n in enumerate(names) if n.startswith("Deploy to all 3 FTP")][0]
    assert names.index(gate[0]["name"]) > deploy_i


def _publication_steps():
    yaml = pytest.importorskip("yaml")
    doc = yaml.safe_load((REPO / ".github/workflows/audit-dashboard.yml").read_text())
    return doc["jobs"]["generate-and-deploy"]["steps"]


def test_ftp_requires_successful_final_content_checks_not_a_successful_push():
    steps = _publication_steps()
    deploy = next(s for s in steps if s.get("name", "").startswith("Deploy to all 3 FTP"))
    condition = deploy["if"]
    assert "always()" in condition
    for name in (
        "Enforce strict JSON on audit data sidecars",
        "Reject future recording-time (vintage/provenance) stamps",
        "Verify final sidecar publication labels",
    ):
        guard = next((s for s in steps if s.get("name") == name), None)
        assert guard is not None, f"Missing pre-deploy content check: {name}"
        assert guard.get("id"), f"FTP cannot require the outcome of an unnamed check: {name}"
        assert steps.index(guard) < steps.index(deploy)
        assert guard.get("if") == "always()"
        assert guard.get("continue-on-error") in (None, False)
        assert f"steps.{guard['id']}.outcome == 'success'" in condition


@pytest.mark.parametrize("case", ["valid_probation", "contradictory", "missing"])
def test_final_sidecar_check_uses_actual_bundle_without_rewriting_it(tmp_path, case):
    guard = next(
        (s for s in _publication_steps()
         if s.get("name") == "Verify final sidecar publication labels"),
        None,
    )
    assert guard is not None, "A rejected post-merge sidecar must be rechecked before FTP"
    (tmp_path / "tools").mkdir()
    shutil.copyfile(REPO / "tools/apply_dsr_probation_labels.py",
                    tmp_path / "tools/apply_dsr_probation_labels.py")
    payload = {
        "strategies": [{
            "strategy": "example",
            "n": 50,
            "dsr": 0.1,
            "publication_label": "PROBATION",
            "publication_dsr_threshold": 0.95,
        }],
        "n_strategies_audited": 1,
        "publication_label_counts": {"PROBATION": 1},
    }
    if case == "contradictory":
        payload["strategies"].append({**payload["strategies"][0], "n": 51})
        payload["n_strategies_audited"] = 2
        payload["publication_label_counts"]["PROBATION"] = 2
    path = tmp_path / "audit_dashboard/data/anti_overfit_audit.json"
    path.parent.mkdir(parents=True)
    if case != "missing":
        path.write_text(json.dumps(payload))
    before = path.read_bytes() if path.exists() else None
    result = subprocess.run(
        ["bash", "-e", "-c", guard["run"]],
        cwd=tmp_path, capture_output=True, text=True, timeout=30,
    )
    if case == "valid_probation":
        assert result.returncode == 0, result.stderr
    else:
        assert result.returncode != 0
        assert ("DIFFERING copies" if case == "contradictory" else "no payload") in result.stderr
    assert (path.read_bytes() if path.exists() else None) == before
