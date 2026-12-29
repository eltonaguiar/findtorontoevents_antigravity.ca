"""Guard for #2870: the closed-picks hot-file cap must not starve the
statistical-validation signal floor.

The statistical validator runs on alpha_engine/data/closed_picks.json and
exits non-zero when the file holds fewer than --min-signals rows. The
forward_validator save path trims that file to CLOSED_PICKS_RETENTION rows.
If the cap is smaller than the floor, the gate can never pass and old rows
are rotated out of the working ledger every cycle.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FORWARD_VALIDATOR = ROOT / "alpha_engine" / "forward_validator.py"
STAT_VALIDATOR = ROOT / "statistical_validator.py"
STAT_WORKFLOW = ROOT / ".github" / "workflows" / "statistical_validation.yml"


def _retention() -> int:
    text = FORWARD_VALIDATOR.read_text(encoding="utf-8")
    m = re.search(r"^CLOSED_PICKS_RETENTION\s*=\s*(\d+)", text, re.M)
    assert m, "CLOSED_PICKS_RETENTION not found in forward_validator.py"
    return int(m.group(1))


def _cli_floor() -> int:
    text = STAT_VALIDATOR.read_text(encoding="utf-8")
    m = re.search(r"--min-signals.*?default\s*=\s*(\d+)", text, re.S)
    assert m, "statistical_validator.py --min-signals default not found"
    return int(m.group(1))


def _workflow_floor() -> int:
    text = STAT_WORKFLOW.read_text(encoding="utf-8")
    m = re.search(r"inputs\.min_signals\s*\|\|\s*['\"](\d+)['\"]", text)
    assert m, "statistical_validation.yml min_signals default not found"
    return int(m.group(1))


def test_retention_covers_statistical_validation_floor():
    retention = _retention()
    floor = max(_cli_floor(), _workflow_floor())
    assert floor >= 1000, "signal floor was lowered unexpectedly"
    assert retention >= floor, (
        f"CLOSED_PICKS_RETENTION ({retention}) is below the validation "
        f"signal floor ({floor}); the closed-picks file can never hold enough rows"
    )


def test_retention_cap_rotates_not_drops():
    """Rows above the cap must go to the archive path, never nowhere."""
    text = FORWARD_VALIDATOR.read_text(encoding="utf-8")
    assert "CLOSED_PICKS_ARCHIVE_PATH" in text
    assert "deduped[-CLOSED_PICKS_RETENTION:]" in text
    assert "to_archive = deduped[:-CLOSED_PICKS_RETENTION]" in text
