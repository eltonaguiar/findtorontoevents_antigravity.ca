"""The scoreboard must refuse to call a Brier comparison a result on a handful of rows.

The ledger has 11 forecasts and 4 are resolvable today; without a gate it is far too easy to
publish "beats base rate" off four coin flips.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "tools" / "research"))

import score_forecasts as sf  # noqa: E402


def _summary(n: int, brier: float, base_brier: float) -> dict:
    return {"n": n, "brier": brier, "brier_base_rate": base_brier, "hit_rate": 0.5,
            "base_rate_up": 0.5, "mean_abs_confidence_error": 0.0}


def test_no_resolved_rows_is_no_data():
    assert sf._verdict({"n": 0}).startswith("NO_DATA")


@pytest.mark.parametrize("n", [1, 4, 11, 29])
def test_below_threshold_never_claims_a_result(n):
    better = sf._verdict(_summary(n, 0.10, 0.20))
    worse = sf._verdict(_summary(n, 0.30, 0.20))
    assert better.startswith("INSUFFICIENT") and "better" in better
    assert worse.startswith("INSUFFICIENT") and "WORSE" in worse


def test_at_threshold_a_verdict_is_allowed():
    assert sf._verdict(_summary(30, 0.10, 0.20)) == "MODEL_BEATS_BASE_RATE (n=30)"
    assert sf._verdict(_summary(30, 0.30, 0.20)) == "MODEL_WORSE_THAN_BASE_RATE (n=30)"


def test_publish_writes_scoreboard_and_appends_history(tmp_path, monkeypatch):
    board = tmp_path / "FORECAST_SCOREBOARD.md"
    history = tmp_path / "history.jsonl"
    monkeypatch.setattr(sf, "SCOREBOARD", board)
    monkeypatch.setattr(sf, "HISTORY", history)

    out = {"as_of_utc": "2026-11-30T22:30:00+00:00", "n_rows": 11, "n_resolved": 5,
           "n_pending": 6, "summary": _summary(5, 0.19, 0.18),
           "scored": [{"symbol": "SPY", "bar": "1d", "horizon_bars": 1,
                       "last_bar_utc": "2026-11-27 00:00:00+00:00", "direction": "UP",
                       "p_up_calibrated": 0.55, "realised_logret": 0.004, "hit": 1,
                       "brier": 0.2}],
           "pending": [{"symbol": "AVGO", "bar": "1d", "horizon_bars": 5,
                        "last_bar_utc": "2026-11-27 00:00:00+00:00",
                        "reason": "only 1/5 bars after entry"}]}

    sf.publish(out)
    text = board.read_text()
    assert "Brier (model)" in text and "0.1900" in text
    assert "INSUFFICIENT (n=5" in text
    assert "only 1/5 bars after entry" in text

    sf.publish(out)
    lines = [json.loads(line) for line in history.read_text().splitlines()]
    assert len(lines) == 2                       # one line per run, append-only
    assert lines[0]["n_resolved"] == 5
