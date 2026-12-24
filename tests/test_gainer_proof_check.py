"""Tests for tools/gainer_proof_check.py and its wiring into gainer-predictor.yml.

The defect these pin: the workflow's "Validate proof-protocol metadata" step
required five BACKTEST keys (pf, sharpe, n, wr, oos_pf) from a LIVE momentum
scorer that cannot emit them, so it warned on all 20 picks every hour (10
annotations per run, measured on run 51611911106) and could never pass.

The replacement asks the money-readiness question a live pick can answer: is it
sizeable (positive stop and target) and rankable (numeric confidence)?
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "gainer_proof_check.py"
WORKFLOW = ROOT / ".github" / "workflows" / "gainer-predictor.yml"

sys.path.insert(0, str(ROOT / "tools"))
import gainer_proof_check as gpc  # noqa: E402


# ---------------------------------------------------------------- fixtures


def _live_payload(n: int = 3) -> dict:
    """The real producer's shape, copied from a live payload's key set."""
    return {
        "generated_at": "2026-12-24T15:24:25.358919+00:00",
        "threshold": 0.55,
        "total_scanned": 50,
        "buy_signals": n,
        "top": [
            {
                "symbol": f"SYM{i}USDT",
                "price": 100.0 + i,
                "composite": 1.0,
                "confidence": 0.9 - i * 0.05,
                "sl": 95.0 + i,
                "tp": 115.0 + i,
                "rr_ratio": 3.0,
                "signals_fired": ["RSI14>50", "MACD+"],
                "signals_count": 2,
                "rsi14": 61.2,
                "atr": 1.7,
                "is_buy": True,
            }
            for i in range(n)
        ],
        "all_scores": [],
    }


# ------------------------------------------------------------ the tool itself


def test_real_shaped_payload_is_publishable_and_does_not_require_backtest_keys():
    """A live score with no pf/sharpe/n/wr/oos_pf must PASS, silently.

    This is the whole defect: the keys are unobtainable from this producer.
    """
    result = gpc.audit(_live_payload())
    assert result["errors"] == [], "a live score was failed for lacking backtest metrics"
    assert result["warnings"] == [], "a complete live pick produced a warning"
    assert result["publishable"] is True
    assert (result["checked"], result["buys"], result["actionable"]) == (3, 3, 3)
    assert result["with_backtest_metrics"] == 0
    lines = gpc.report(result)
    assert "3/3 buy pick(s) actionable" in " ".join(lines)
    assert "not a defect" in " ".join(lines)
    assert not any(line.startswith("::warning") for line in lines)


def test_backtest_metrics_are_reported_when_present_but_never_demanded():
    payload = _live_payload(1)
    payload["top"][0].update({"pf": 1.8, "sharpe": 1.2, "n": 90, "wr": 0.55, "oos_pf": 1.4})
    result = gpc.audit(payload)
    assert result["publishable"] is True
    assert result["with_backtest_metrics"] == 1
    assert "backtest metrics" in " ".join(gpc.report(result))


def test_unreadable_shape_is_an_error_not_a_silent_pass():
    result = gpc.audit({"generated_at": "2026-12-24", "total_scanned": 50})
    assert result["publishable"] is False
    assert len(result["errors"]) == 1
    assert "no candidate list" in result["errors"][0]
    # an empty list is a quiet run, not this
    quiet = gpc.audit({"top": []})
    assert quiet["publishable"] is True
    assert quiet["errors"] == []


def test_one_unsized_pick_warns_but_does_not_block_the_others():
    """A partial gap is annotated, not fatal - 2 good picks still publish."""
    payload = _live_payload(3)
    payload["top"][1]["tp"] = None
    payload["top"][2]["sl"] = 0
    result = gpc.audit(payload)
    assert result["publishable"] is True, "one unsized pick must not block the run"
    assert result["actionable"] == 1
    joined = " ".join(result["warnings"])
    assert "SYM1USDT" in joined and "not sizeable" in joined
    assert "SYM2USDT" in joined
    assert "SYM0USDT" not in joined


def test_nothing_actionable_is_an_error():
    payload = _live_payload(2)
    for pick in payload["top"]:
        pick["cl"] = pick.pop("sl")  # producer renamed the key
    result = gpc.audit(payload)
    assert result["publishable"] is False
    assert "0 of 2 buy pick(s) are actionable" in " ".join(result["errors"])


def test_missing_or_non_numeric_confidence_warns():
    payload = _live_payload(2)
    payload["top"][0]["confidence"] = None
    payload["top"][1]["confidence"] = "high"
    result = gpc.audit(payload)
    assert result["publishable"] is False  # neither is rankable
    text = " ".join(result["errors"] + result["warnings"])
    assert "SYM0USDT" in text and "confidence" in text
    assert "SYM1USDT" in text


def test_strings_bools_and_nan_are_not_numbers():
    payload = _live_payload(1)
    payload["top"][0].update({"sl": "95.0", "tp": True, "confidence": float("nan")})
    result = gpc.audit(payload)
    assert result["publishable"] is False
    assert result["actionable"] == 0


def test_non_buy_picks_are_not_audited_for_sizing():
    payload = _live_payload(1)
    payload["top"][0].update({"is_buy": False, "sl": None, "tp": None, "confidence": None})
    result = gpc.audit(payload)
    assert result["publishable"] is True
    assert (result["buys"], result["checked"]) == (0, 1)
    assert "none flagged is_buy" in " ".join(gpc.report(result))


def test_cli_exit_codes(tmp_path):
    good = tmp_path / "good.json"
    good.write_text(json.dumps(_live_payload()), encoding="utf-8")
    done = subprocess.run(
        [sys.executable, str(TOOL), str(good)], capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, done.stdout + done.stderr
    assert "3/3 buy pick(s) actionable" in done.stdout

    broken = tmp_path / "broken.json"
    broken.write_text(json.dumps({"total_scanned": 50}), encoding="utf-8")
    done = subprocess.run(
        [sys.executable, str(TOOL), str(broken)], capture_output=True, text=True, check=False
    )
    assert done.returncode == 1
    assert done.stdout.count("::error::") == 1

    done = subprocess.run(
        [sys.executable, str(TOOL), str(tmp_path / "absent.json")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 1
    assert "not found" in done.stdout

    done = subprocess.run([sys.executable, str(TOOL)], capture_output=True, text=True, check=False)
    assert done.returncode == 2


# ------------------------------------------------------- the workflow wiring


@pytest.fixture(scope="module")
def workflow() -> dict:
    assert WORKFLOW.is_file(), f"{WORKFLOW} is missing"
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def _steps(workflow: dict) -> list[dict]:
    return workflow["jobs"]["scan"]["steps"]


def test_workflow_calls_the_extracted_checker(workflow):
    validate = [s for s in _steps(workflow) if s.get("name") == "Validate proof-protocol metadata"]
    assert len(validate) == 1, "the validate step disappeared"
    run = "\n".join(validate[0].get("run", "").splitlines())
    assert "tools/gainer_proof_check.py" in run
    assert "gainer_scores_latest.json" in run


def test_workflow_no_longer_demands_backtest_keys(workflow):
    """The five backtest keys must not be a hard requirement anywhere."""
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "required_keys" not in text, "the required-keys list survived the rewrite"
    assert "missing proof-protocol keys" not in text, "the old annotation survives"


def test_failed_validation_blocks_the_commit(workflow):
    """An error must not be followed by a commit of the same dead payload."""
    steps = _steps(workflow)
    names = [s.get("name") for s in steps]
    assert names.index("Validate proof-protocol metadata") < names.index("Commit results")
    commit = steps[names.index("Commit results")]
    # The commit step must inherit the failure (no if: always()/success() override).
    assert "if" not in commit or commit["if"].strip() in ("success()", "${{ success() }}")


def test_validation_runs_even_when_the_pipeline_step_failed(workflow):
    """if: success() hid the audit when the pipeline broke; it must always run."""
    validate = [s for s in _steps(workflow) if s.get("name") == "Validate proof-protocol metadata"][0]
    condition = str(validate.get("if", ""))
    assert "always()" in condition or "!cancelled()" in condition, (
        "the audit is skipped when an earlier step fails, so a broken producer "
        "publishes nothing and reports nothing"
    )


def test_step_summary_is_written_for_the_reader(workflow):
    validate = [s for s in _steps(workflow) if s.get("name") == "Validate proof-protocol metadata"][0]
    run = validate.get("run", "")
    assert "GITHUB_STEP_SUMMARY" in run, "a red run must explain itself in the summary"
