"""Tests for alpha_engine.statistical_validator -- minimum signal check."""
from __future__ import annotations

import subprocess
import sys

import pytest


def _run_validator(min_signals: int, expect_pass: bool = True) -> subprocess.CompletedProcess:
    """Run the statistical_validator.py as a subprocess with the given min-signals."""
    cmd = [
        sys.executable,
        "alpha_engine/statistical_validator.py",
        "--input",
        "alpha_engine/data/closed_picks.json",
        "--min-signals",
        str(min_signals),
        "--report",
        "/dev/null",
        "--out",
        "/dev/null",
    ]
    return subprocess.run(cmd, capture_output=True, text=True)


@pytest.mark.parametrize(
    "min_signals,expect_pass,description",
    [
        # Current data has 1771 picks, so these should pass
        (100, True, "very low threshold well below available signals"),
        (500, True, "low threshold below available signals"),
        (1000, True, "default threshold (1000) below available 1771 signals"),
        # These should fail - threshold exceeds available signals
        (2000, False, "threshold exceeds available signals (2000 > 1771)"),
        (1772, False, "threshold just above available signals (1772 > 1771)"),
        (5000, False, "far exceeds available signals (5000 >> 1771)"),
    ],
)
def test_min_signals_threshold(min_signals: int, expect_pass: bool, description: str):
    """Test that the --min-signals check passes/fails as expected."""
    result = _run_validator(min_signals, expect_pass=expect_pass)
    if expect_pass:
        # Should exit 0 (success) when signal count >= threshold
        assert result.returncode == 0, (
            f"FAIL: {description}\n"
            f"  Expected exit code 0 (signal count >= threshold)\n"
            f"  Got exit code {result.returncode}\n"
            f"  stderr: {result.stderr}\n"
            f"  stdout (first 200 chars): {result.stdout[:200]}"
        )
    else:
        # Should exit 1 (error) when signal count < threshold
        assert result.returncode == 1, (
            f"FAIL: {description}\n"
            f"  Expected exit code 1 (signal count < threshold)\n"
            f"  Got exit code {result.returncode}\n"
            f"  stderr: {result.stderr}"
        )
        # Should output the "only X signals, need Y" message
        assert "only" in result.stderr and "signals" in result.stderr and "need" in result.stderr, (
            f"FAIL: {description}\n"
            f"  Expected stderr 'only X signals, need Y' but got: {result.stderr}"
        )


def test_min_signals_with_insufficient_data():
    """Test that the validator fails when signal count is below threshold."""
    # Use a temporary picks file with fewer signals
    import json
    import os

    original_picks_path = "alpha_engine/data/closed_picks.json"
    with open(original_picks_path, "r") as f:
        original_picks = json.load(f)

    try:
        # Write a reduced picks file with only 50 picks
        reduced_picks = original_picks[:50] if len(original_picks) >= 50 else original_picks
        with open(original_picks_path, "w") as f:
            json.dump(reduced_picks, f)

        result = _run_validator(100, expect_pass=False)
        assert result.returncode == 1, (
            f"Expected exit code 1 with reduced data, got {result.returncode}"
        )
        assert "only" in result.stderr and "signals" in result.stderr and "need" in result.stderr
    finally:
        # Restore original picks file
        with open(original_picks_path, "w") as f:
            json.dump(original_picks, f)
