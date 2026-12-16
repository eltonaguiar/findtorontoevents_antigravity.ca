"""Regression tests for the ML feedback chain fixes (issue #2304).

Covers:
  * feedback_loop.clear_retrain_trigger() deletes a committed trigger even
    when the 7-day closed-pick count is below MIN_PICKS_FOR_EVALUATION (the
    case where reset_baseline() used to return early and leave the trigger
    on main).
  * The four workflows keep the invariants that make the chain non-dead:
    forward-test restores/saves the model cache and bootstraps a subset;
    feedback-retrain persists the model via cache/artifact instead of a
    gitignored `git add`; feedback-loop stages the trigger DELETION after
    dispatch; battleground-retrain listens for `repository_dispatch`.
All offline - no network, no subprocess.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from ml_battleground.shared import feedback_loop as fl  # noqa: E402

WF = REPO_ROOT / ".github" / "workflows"


def _load(name: str):
    return yaml.safe_load((WF / name).read_text(encoding="utf-8"))


def _steps(doc, job: str):
    return doc["jobs"][job]["steps"]


def _all_step_text(doc, job: str) -> str:
    """Concatenate every step's run body raw (yaml.safe_dump wraps long lines)."""
    parts = []
    for step in _steps(doc, job):
        parts.append(step.get("run") or "")
        with_ = step.get("with") or {}
        for k, v in with_.items():
            parts.append(f"{k}: {v}")
    return "\n".join(parts)


# ---------------------------------------------------------------- feedback_loop

def test_clear_retrain_trigger_deletes_and_reports_true(tmp_path, monkeypatch):
    trigger = tmp_path / "retrain_trigger.json"
    trigger.write_text('{"reason": "Circuit breaker: 9 consecutive losses"}', encoding="utf-8")
    monkeypatch.setattr(fl, "RETRAIN_TRIGGER_PATH", trigger)
    assert fl.clear_retrain_trigger() is True
    assert not trigger.exists()


def test_clear_retrain_trigger_noop_when_absent(tmp_path, monkeypatch):
    monkeypatch.setattr(fl, "RETRAIN_TRIGGER_PATH", tmp_path / "missing.json")
    assert fl.clear_retrain_trigger() is False


def test_reset_baseline_clears_trigger_even_with_few_picks(tmp_path, monkeypatch):
    """The 2026-12-14 defect: reset_baseline returned early (<15 picks) and
    left retrain_trigger.json on main, so the dispatch fired every 6h."""
    trigger = tmp_path / "retrain_trigger.json"
    trigger.write_text("{}", encoding="utf-8")
    baseline = tmp_path / "baseline_metrics.json"
    baseline.write_text('{"wr": 0.4}', encoding="utf-8")
    monkeypatch.setattr(fl, "RETRAIN_TRIGGER_PATH", trigger)
    monkeypatch.setattr(fl, "BASELINE_PATH", baseline)
    monkeypatch.setattr(fl, "_load_closed_picks", lambda days=7: [])

    fl.reset_baseline()

    assert not trigger.exists(), "trigger must be cleared even when baseline is not refreshed"
    assert baseline.read_text(encoding="utf-8") == '{"wr": 0.4}'  # untouched


def test_reset_baseline_refreshes_baseline_when_enough_picks(tmp_path, monkeypatch):
    trigger = tmp_path / "retrain_trigger.json"
    trigger.write_text("{}", encoding="utf-8")
    baseline = tmp_path / "baseline_metrics.json"
    baseline.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(fl, "RETRAIN_TRIGGER_PATH", trigger)
    monkeypatch.setattr(fl, "BASELINE_PATH", baseline)
    picks = [{"_profit": 1.0, "timestamp": f"2026-12-1{i}T00:00:00+00:00"}
             for i in range(fl.MIN_PICKS_FOR_EVALUATION)]
    monkeypatch.setattr(fl, "_load_closed_picks", lambda days=7: picks)

    fl.reset_baseline()

    assert not trigger.exists()
    import json
    data = json.loads(baseline.read_text(encoding="utf-8"))
    assert data["total"] == len(picks)
    assert data["wr"] == 1.0


# ---------------------------------------------------------------- forward-test

def test_forward_test_restores_and_saves_model_cache():
    doc = _load("ml-forward-test.yml")
    steps = _steps(doc, "forward-test")
    uses = [s.get("uses") for s in steps]
    assert "actions/cache/restore@v6" in uses
    assert "actions/cache/save@v6" in uses
    restore_paths = [s["with"]["path"] for s in steps
                     if s.get("uses") == "actions/cache/restore@v6"]
    assert "ml_crypto_predictor/enhanced_models/models" in restore_paths


def test_forward_test_bootstraps_subset_when_models_missing():
    doc = _load("ml-forward-test.yml")
    text = _all_step_text(doc, "forward-test")
    assert "tools/ml_models/train_models.py" in text
    assert "--seed 42" in text
    # still fails loudly when the bootstrap produced too few models
    assert "Too few models" in text
    assert "exit 1" in text


def test_forward_test_no_longer_commits_gitignored_live_picks():
    doc = _load("ml-forward-test.yml")
    text = _all_step_text(doc, "forward-test")
    assert "git add ml_crypto_predictor/enhanced_models/live_picks/" not in text
    assert "enhanced-live-picks-v1-" in text  # live-picks cache key
    assert "steps.check.outputs.model_count" in text


def test_forward_test_manifest_artifact_uploaded():
    doc = _load("ml-forward-test.yml")
    ups = [s for s in _steps(doc, "forward-test") if s.get("uses") == "actions/upload-artifact@v7"]
    paths = "\n".join(s["with"]["path"] for s in ups)
    assert "model_manifest.json" in paths
    assert "live_picks" in paths


# ------------------------------------------------------------- feedback-retrain

def test_feedback_retrain_persists_model_outside_git():
    doc = _load("ml-feedback-retrain.yml")
    steps = _steps(doc, "feedback-retrain")
    uses = [s.get("uses") for s in steps]
    assert "actions/cache/restore@v6" in uses
    assert "actions/cache/save@v6" in uses
    assert "actions/upload-artifact@v7" in uses
    text = _all_step_text(doc, "feedback-retrain")
    # restore path is the exact file existence check key
    assert "outcome_feedback_model.joblib" in text
    assert "ml-feedback-model-v1-" in text


def test_feedback_retrain_does_not_git_add_the_ignored_joblib():
    doc = _load("ml-feedback-retrain.yml")
    for step in _steps(doc, "feedback-retrain"):
        run = step.get("run") or ""
        for line in run.splitlines():
            if "git add" in line:
                assert "outcome_feedback_model.joblib" not in line, (
                    "the .joblib is gitignored (.gitignore:258); git add stages nothing"
                )
    # report/stats still committed
    text = _all_step_text(doc, "feedback-retrain")
    assert "feedback_data/" in text


def test_feedback_retrain_fails_loudly_if_model_not_written():
    doc = _load("ml-feedback-retrain.yml")
    text = _all_step_text(doc, "feedback-retrain")
    assert "missing or empty after feedback_trainer" in text


# ------------------------------------------------------------- feedback-loop

def test_feedback_loop_stages_trigger_deletion_not_add():
    doc = _load("ml-feedback-loop.yml")
    text = _all_step_text(doc, "feedback-check")
    assert "git rm -f --ignore-unmatch ml_battleground/retrain_trigger.json" in text
    assert "git add ml_battleground/drift_state/ ml_battleground/baseline_metrics.json" in text
    # the old line that re-added the trigger must be gone
    assert "git add ml_battleground/drift_state/ ml_battleground/retrain_trigger.json" not in text


def test_feedback_loop_dispatch_uses_pat_and_listener_exists():
    loop = _load("ml-feedback-loop.yml")
    text = _all_step_text(loop, "feedback-check")
    assert "event-type: ml-retrain-triggered" in text
    assert "secrets.GH_PAT" in text


def test_retrain_workflow_declares_repository_dispatch_listener():
    doc = _load("ml-battleground-retrain.yml")
    # PyYAML parses the bare `on:` key as boolean True
    on = doc.get("on", doc.get(True))
    assert isinstance(on, dict)
    dispatch = on.get("repository_dispatch")
    assert dispatch is not None
    assert "ml-retrain-triggered" in dispatch.get("types", [])


def test_retrain_workflow_clears_trigger_and_resets_baseline():
    doc = _load("ml-battleground-retrain.yml")
    text = _all_step_text(doc, "retrain")
    assert "clear_retrain_trigger" in text
    assert "reset_baseline" in text
    assert "git add -A ml_battleground/retrain_trigger.json" in text
