"""Contract tests for issue #2781: worldclass-intelligence must not go green on failed writes.

Before this fix, the eight compute steps in
`.github/workflows/worldclass-intelligence.yml` carried
`continue-on-error: true`, the `always()` "Enrichment summary" only counted
explicit `ENRICH_FAIL` markers from the optional steps, and the write helpers in
`scripts/worldclass/*` swallowed HTTP errors / `{"ok": false}` responses. Run
51778121137 (2026-12-25 11:30Z) logged `POST update_bundles: Error - Forbidden`
and still concluded success with `Enrichment: 8 ok, 0 failed`.

These tests pin the three halves of the fix:

1. the workflow's required steps have no `continue-on-error`, have an `id`, and
   are non-cancelled so the summary always sees their outcome;
2. the summary step reads each required step's `steps.<id>.outcome`, reports it,
   and exits non-zero when any of them is not `success` (even with no markers);
3. the write helpers raise when the API rejects a write.
"""
from __future__ import annotations

import importlib
import json
import os
import re
import subprocess
import sys
import types
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "worldclass-intelligence.yml"
SCRIPTS_DIR = REPO_ROOT / "scripts"

REQUIRED_STEPS = {
    "Initialize intelligence tables": "init_tables",
    "HMM Regime Detection + Hurst Exponent": "hmm_regime",
    "Macro Intelligence (VIX + Cross-Asset)": "macro_intelligence",
    "Meta-Labeling + Kelly Fractions + Alpha Decay": "meta_labeling",
    "WorldQuant 101 Alphas": "worldquant_alphas",
    "Compute Kelly fractions (server-side)": "kelly_fractions",
    "Compute Alpha Decay + Online Weights": "alpha_decay",
    "Signal Bundle Consolidation": "signal_bundles",
}

OPTIONAL_STEP = "Intelligence Dashboard Summary"
SUMMARY_STEP = "Enrichment summary"


def _job():
    doc = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    return doc["jobs"]["worldclass-intelligence"]


def _steps():
    return {s.get("name"): s for s in _job()["steps"]}


# --------------------------------------------------------------------------- #
# 1. workflow structure
# --------------------------------------------------------------------------- #


def test_required_steps_are_not_masked():
    steps = _steps()
    for name in REQUIRED_STEPS:
        assert name in steps, f"required step {name!r} disappeared"
        step = steps[name]
        assert "continue-on-error" not in step, (
            f"{name!r} is a required write step and must fail loud, not carry continue-on-error"
        )
        assert step.get("continue-on-error") is not True


def test_no_step_in_the_job_masks_its_failure():
    for step in _job()["steps"]:
        assert step.get("continue-on-error") is not True, (
            f"step {step.get('name')!r} still has continue-on-error: true"
        )


def test_required_steps_are_id_tagged_and_non_cancelling():
    steps = _steps()
    for name, step_id in REQUIRED_STEPS.items():
        step = steps[name]
        assert step.get("id") == step_id, f"{name!r} must have id: {step_id}"
        assert step.get("if") == "${{ !cancelled() }}", (
            f"{name!r} must run even after an earlier required step fails so the "
            "summary can report every outcome"
        )


def test_summary_reads_each_required_steps_outcome():
    summary = _steps()[SUMMARY_STEP]
    assert summary.get("if") == "always()", "the summary must run after a failed required step"
    env = summary.get("env") or {}
    by_outcome = {v: k for k, v in env.items()}
    for name, step_id in REQUIRED_STEPS.items():
        wanted = "${{ steps.%s.outcome }}" % step_id
        assert wanted in by_outcome, (
            f"summary does not read {wanted} for required step {name!r}"
        )
        assert by_outcome[wanted] == f"OUT_{step_id.upper()}"


def test_summary_fails_the_job_on_a_failed_required_step():
    run = _steps()[SUMMARY_STEP]["run"]
    assert "outcome != \"success\"" in run
    assert "sys.exit(1)" in run
    assert "::error title=worldclass required::" in run


def test_optional_dashboard_step_is_optional_and_labelled():
    dashboard = _steps()[OPTIONAL_STEP]
    assert "continue-on-error" not in dashboard
    assert "::warning" in dashboard["run"]
    assert "optional" in dashboard["run"].lower()
    # and it is NOT one of the required outcome inputs
    summary_env = _steps()[SUMMARY_STEP].get("env") or {}
    assert all("dashboard" not in v for v in summary_env.values())


def test_bundle_consolidation_passes_the_admin_key():
    step = _steps()["Signal Bundle Consolidation"]
    env = step.get("env") or {}
    assert env.get("SM_ADMIN_KEY") == "${{ secrets.LIVE_MONITOR_KEY }}", (
        "signal_bundles.py signs with scripts/config.ADMIN_KEY from SM_ADMIN_KEY; "
        "run 51778121137 posted with an empty key and got Forbidden"
    )


def test_kelly_and_alpha_decay_steps_do_not_treat_missing_secret_as_success():
    steps = _steps()
    for name in ("Compute Kelly fractions (server-side)", "Compute Alpha Decay + Online Weights"):
        run = steps[name]["run"]
        assert "exit 0" not in run.split("fi", 1)[0], f"{name!r} still exits 0 when the secret is missing"
        assert "exit 1" in run.split("fi", 1)[0]


# --------------------------------------------------------------------------- #
# 2. the summary script's actual behaviour
# --------------------------------------------------------------------------- #


def _summary_python() -> str:
    run = _steps()[SUMMARY_STEP]["run"]
    match = re.search(r"python3 - \"\$F\" <<'PY'\n(.*?)\n\s*PY\s*$", run, re.S | re.M)
    assert match, "could not find the embedded summary python block"
    lines = match.group(1).splitlines()
    # YAML block scalar strips the step's 8-space indent; the embedded heredoc has
    # the same code indented under the `python3 -` line.
    indents = [len(l) - len(l.lstrip(" ")) for l in lines if l.strip()]
    strip = min(indents)
    return "\n".join(l[strip:] if l.strip() else "" for l in lines)


def _run_summary(tmp_path, outcomes, enrich_lines):
    enrich = tmp_path / "enrich.txt"
    if enrich_lines is not None:
        enrich.write_text("\n".join(enrich_lines) + ("\n" if enrich_lines else ""), encoding="utf-8")
    env = dict(os.environ)
    for step_id in REQUIRED_STEPS.values():
        env[f"OUT_{step_id.upper()}"] = outcomes.get(step_id, "success")
    proc = subprocess.run(
        [sys.executable, "-", str(enrich)],
        input=_summary_python(),
        text=True,
        capture_output=True,
        env=env,
    )
    return proc.returncode, proc.stdout, proc.stderr


def test_summary_passes_when_all_required_steps_succeed(tmp_path):
    rc, out, err = _run_summary(
        tmp_path,
        {},
        [f"ENRICH_OK optional_{i}" for i in range(8)],
    )
    assert rc == 0, out + err
    assert "Required steps: 8/8 succeeded" in out
    assert "Optional enrichment: 8 ok, 0 failed (of 8 recorded)" in out
    assert "::error" not in out


def test_summary_fails_when_a_required_step_fails(tmp_path):
    rc, out, err = _run_summary(
        tmp_path,
        {"signal_bundles": "failure"},
        [f"ENRICH_OK optional_{i}" for i in range(8)],
    )
    assert rc == 1, "a failed required step must redden the job even when every optional marker is ok"
    assert "Required steps: 7/8 succeeded" in out
    assert "[FAIL] Signal Bundle Consolidation: failure" in out
    assert "::error title=worldclass required::" in out
    assert "Signal Bundle Consolidation (failure)" in out


def test_summary_fails_when_all_required_steps_fail(tmp_path):
    rc, out, err = _run_summary(
        tmp_path,
        {step_id: "failure" for step_id in REQUIRED_STEPS.values()},
        None,
    )
    assert rc == 1
    assert "Required steps: 0/8 succeeded" in out
    assert out.count("[FAIL]") == 8
    assert "::error title=worldclass required::8 required step(s)" in out


def test_summary_fails_on_a_skipped_required_step(tmp_path):
    rc, out, err = _run_summary(tmp_path, {"hmm_regime": "skipped"}, [])
    assert rc == 1
    assert "[FAIL] HMM Regime Detection + Hurst Exponent: skipped" in out


def test_summary_does_not_fail_on_optional_failures(tmp_path):
    rc, out, err = _run_summary(
        tmp_path,
        {},
        ["ENRICH_OK a", "ENRICH_OK b", "ENRICH_FAIL congress_tracker"],
    )
    assert rc == 0, "optional enrichment failures are warned, not fatal"
    assert "Optional enrichment: 2 ok, 1 failed (of 3 recorded)" in out
    assert "::warning title=worldclass enrichment::1 of 3 optional enrichment steps failed: congress_tracker" in out


# --------------------------------------------------------------------------- #
# 3. write helpers fail loud
# --------------------------------------------------------------------------- #


class _Resp:
    def __init__(self, status_code=200, payload=None, text=None):
        self.status_code = status_code
        self._payload = payload
        self.text = text if text is not None else json.dumps(payload or {})

    def json(self):
        if self._payload is None:
            raise ValueError("no json")
        return self._payload


def _load_worldclass(monkeypatch, stem):
    """Import scripts/worldclass/<stem>.py with the heavy optional deps stubbed."""
    for name in ("yfinance", "hmmlearn", "hmmlearn.hmm"):
        if name not in sys.modules:
            mod = types.ModuleType(name)
            if name == "yfinance":
                mod.download = lambda *a, **k: None
            if name == "hmmlearn.hmm":
                mod.GaussianHMM = object
            monkeypatch.setitem(sys.modules, name, mod)
    saved_path = list(sys.path)
    saved = {n: sys.modules.pop(n, None) for n in ("config", "utils")}
    monkeypatch.syspath_prepend(str(SCRIPTS_DIR / "worldclass"))
    try:
        return importlib.import_module(stem)
    finally:
        sys.path[:] = saved_path
        for n in ("config", "utils"):
            sys.modules.pop(n, None)
            if saved[n] is not None:
                sys.modules[n] = saved[n]


@pytest.mark.parametrize("stem,call", [
    ("hmm_regime", lambda m: m.store_metric("hmm_regime", "STOCK", 0.5, "sideways")),
    ("macro_intelligence", lambda m: m.store_metric("macro_regime", "ALL", 50, "neutral")),
    ("worldquant_alphas", lambda m: m.store_metric("wq_alpha_composite", "STOCK", "SPY", 0.1, "neutral")),
])
@pytest.mark.parametrize("resp", [
    _Resp(200, {"ok": False, "error": "Invalid key"}),
    _Resp(403, None, "Forbidden"),
])
def test_store_metric_raises_on_rejected_write(monkeypatch, stem, call, resp):
    mod = _load_worldclass(monkeypatch, stem)
    monkeypatch.setattr(mod.requests, "post", lambda *a, **k: resp)
    with pytest.raises(RuntimeError):
        call(mod)


def test_macro_intelligence_store_batch_raises_on_rejected_write(monkeypatch):
    mod = _load_worldclass(monkeypatch, "macro_intelligence")
    monkeypatch.setattr(mod.requests, "post", lambda *a, **k: _Resp(200, {"ok": False, "error": "Invalid key"}))
    with pytest.raises(RuntimeError):
        mod.store_batch([{"metric_name": "macro_x", "asset_class": "ALL", "metric_value": 1, "metric_label": "1"}])


def test_signal_bundles_raises_when_update_bundles_is_rejected(monkeypatch):
    saved = {n: sys.modules.pop(n, None) for n in ("config", "utils")}
    monkeypatch.syspath_prepend(str(SCRIPTS_DIR))
    try:
        mod = importlib.import_module("signal_bundles")
    finally:
        sys.path[:] = [p for p in sys.path if p != str(SCRIPTS_DIR)]
        for n in ("config", "utils"):
            sys.modules.pop(n, None)
            if saved[n] is not None:
                sys.modules[n] = saved[n]
    monkeypatch.setattr(mod, "call_api", lambda *a, **k: {"ok": True, "signals": []})
    monkeypatch.setattr(mod, "post_to_api", lambda *a, **k: {"ok": False, "error": "Forbidden"})
    with pytest.raises(SystemExit) as exc:
        mod.run_bundle_analysis()
    assert "Forbidden" in str(exc.value)


def test_meta_labeling_post_intel_raises_on_rejected_write(monkeypatch):
    for name in ("sklearn", "sklearn.model_selection", "sklearn.metrics", "xgboost", "joblib"):
        monkeypatch.setitem(sys.modules, name, types.ModuleType(name))
    monkeypatch.setattr(sys.modules["sklearn.model_selection"], "TimeSeriesSplit", object, raising=False)
    for fn in ("precision_score", "recall_score", "f1_score", "accuracy_score"):
        monkeypatch.setattr(sys.modules["sklearn.metrics"], fn, lambda *a, **k: 0, raising=False)
    monkeypatch.setattr(sys.modules["xgboost"], "XGBClassifier", object, raising=False)
    mod = _load_worldclass(monkeypatch, "meta_labeling")
    monkeypatch.setattr(mod.requests, "post", lambda *a, **k: _Resp(200, {"ok": False, "error": "Invalid key"}))
    with pytest.raises(mod.StoreError):
        mod._post_intel({"action": "store_kelly"}, "store_kelly")
    monkeypatch.setattr(mod.requests, "get", lambda *a, **k: _Resp(200, {"ok": False, "error": "Invalid key"}))
    with pytest.raises(mod.StoreError):
        mod._get_intel({"action": "compute_kelly"}, "compute_kelly")


def test_worldclass_config_prefers_sm_admin_key_env(monkeypatch):
    monkeypatch.setenv("SM_ADMIN_KEY", "rotated-key")
    mod = _load_worldclass(monkeypatch, "config")
    assert mod.ADMIN_KEY == "rotated-key"

    monkeypatch.delenv("SM_ADMIN_KEY", raising=False)
    mod = _load_worldclass(monkeypatch, "config")
    assert mod.ADMIN_KEY == "livetrader2026"
