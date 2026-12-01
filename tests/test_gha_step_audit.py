"""Tests for tools/gha_step_audit.py.

The interesting cases are the two false-positive traps this tool exists to avoid:

  * a mode-dispatch workflow that skips its unused branches on purpose
    (`alpha-engine-live` on cron), and
  * a workflow that takes a designed no-work path
    (`ml-model-autotraining` with `needs_training=false`).

Both look like "green but nothing ran" and neither is a bug.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from gha_step_audit import classify_green, is_substantive  # noqa: E402


def st(name, conclusion):
    return {"job": "j", "name": name, "conclusion": conclusion}


def test_substantive_detects_real_work():
    assert is_substantive("Deploy to 50webs")
    assert is_substantive("Run forward-test prediction cycle")
    assert is_substantive("Generate new picks")
    assert is_substantive("Commit results")


def test_substantive_ignores_plumbing():
    assert not is_substantive("Checkout repository")
    assert not is_substantive("Setup Python")
    assert not is_substantive("Post Checkout")


def test_mode_dispatch_is_not_a_defect():
    """alpha-engine-live on cron: mode=full-cycle, so generate-only skips.

    17 other substantive steps ran, so the workflow did real work.
    """
    steps = [st(f"Deploy pipeline stage {i}", "success") for i in range(17)]
    steps.append(st("Generate new picks", "skipped"))
    cls, detail = classify_green(steps, age_days=0.1, stale_days=14)
    assert cls == "GREEN_PARTIAL"
    assert detail["substantive_ran"] == 17
    assert detail["skipped_substantive"] == ["Generate new picks"]


def test_silent_no_op_is_a_defect():
    """Every substantive step skipped, and nothing in the run says why."""
    steps = [
        st("Checkout repository", "success"),
        st("Setup Python", "success"),
        st("Generate ML Performance Report", "skipped"),
        st("Commit trained models", "skipped"),
    ]
    cls, detail = classify_green(steps, age_days=0.1, stale_days=14)
    assert cls == "GREEN_BUT_SKIPPED"
    assert detail["substantive_ran"] == 0
    assert detail["explicit_no_work_step"] == []


def test_designed_no_work_path_is_not_a_defect():
    """ml-model-autotraining: needs_training=false -> 'Skip notification'."""
    steps = [
        st("Check training conditions", "success"),
        st("Train ML Consensus Model", "skipped"),
        st("Generate ML Performance Report", "skipped"),
        st("Commit trained models", "skipped"),
        st("Skip notification", "success"),
    ]
    cls, detail = classify_green(steps, age_days=0.1, stale_days=14)
    assert cls == "GREEN_NO_WORK_OK"
    assert detail["explicit_no_work_step"] == ["Skip notification"]


def test_tolerated_failure_is_flagged():
    """continue-on-error: the step failed but the job passed."""
    steps = [st("Deploy", "success"), st("Warn on MySQL sync failure", "failure")]
    cls, detail = classify_green(steps, age_days=0.1, stale_days=14)
    assert cls == "GREEN_BUT_TOLERATED"
    assert detail["failed_but_tolerated"] == ["Warn on MySQL sync failure"]


def test_clean_run():
    steps = [st("Checkout repository", "success"), st("Deploy to GitHub Pages", "success")]
    cls, detail = classify_green(steps, age_days=0.1, stale_days=14)
    assert cls == "GREEN_CLEAN"
    assert detail["substantive_ran"] == 1


def test_stale_green_run_is_dead():
    steps = [st("Deploy", "success")]
    cls, _ = classify_green(steps, age_days=187.4, stale_days=14)
    assert cls == "DEAD"


def test_empty_steps_does_not_crash():
    cls, detail = classify_green([], age_days=0.0, stale_days=14)
    assert cls == "GREEN_CLEAN"
    assert detail["n_steps"] == 0
