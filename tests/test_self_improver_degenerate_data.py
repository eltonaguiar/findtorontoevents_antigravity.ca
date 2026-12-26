"""self_improver.retrain_model must not crash on a degenerate training set.

Run 51973250090 (2026-12-26 16:10Z, Claude Code Gainer ML Tracker) failed in
"Step 9: Fail on swallowed scanner/retrain failures" because retrain_model()
raised inside StandardScaler:

    Online data: 1 samples
    Combined data: 1 samples
    ...
    ValueError: Found array with 0 sample(s) (shape=(0, 20)) while a minimum of 1
                is required by StandardScaler.

With one combined sample the 80/20 split puts every row in the test half, so
X_train is empty. feature_matrix.csv is gitignored (absent on a fresh checkout)
and online_training_data.csv carried a single row, so this is the normal state
after a quiet week, not a rare edge. The fix keeps the current model files and
reports a skip instead of raising.
"""
import os
import sys

import pandas as pd
import pytest

pytest.importorskip("sklearn")

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)

from claude_gainer_ml import self_improver as si  # noqa: E402


@pytest.fixture()
def isolated_paths(tmp_path, monkeypatch):
    data = tmp_path / "data"
    models = tmp_path / "models"
    tracker = tmp_path / "tracker"
    for d in (data, models, tracker):
        d.mkdir()
    monkeypatch.setattr(si, "DATA_DIR", data)
    monkeypatch.setattr(si, "MODEL_DIR", models)
    monkeypatch.setattr(si, "TRACKER_DIR", tracker)
    monkeypatch.setattr(si, "FEATURE_CACHE", data / "feature_matrix.csv")
    monkeypatch.setattr(si, "ONLINE_DATA_FILE", data / "online_training_data.csv")
    monkeypatch.setattr(si, "PICK_HISTORY_FILE", tracker / "claude_pick_history.json")
    monkeypatch.setattr(si, "PERFORMANCE_FILE", tracker / "claude_performance.json")
    monkeypatch.setattr(si, "TRAINING_META", models / "training_meta.json")
    monkeypatch.setattr(si, "IMPROVEMENT_LOG", models / "improvement_log.json")
    return tmp_path


def _write_online(path, n, label=0):
    rows = [{c: float(i) for c in si.FEATURE_COLS} for i in range(n)]
    df = pd.DataFrame(rows)
    df["label"] = label
    df.to_csv(path, index=False)


def test_single_sample_skips_instead_of_crashing(isolated_paths):
    # feature_matrix.csv absent, exactly one online sample: split_idx == 0
    _write_online(si.ONLINE_DATA_FILE, 1)
    assert si.retrain_model() is True
    assert not (si.MODEL_DIR / "claude_rf.joblib").exists()


def test_single_class_skips_instead_of_crashing(isolated_paths):
    # enough rows to split, but only one class in the training half
    _write_online(si.ONLINE_DATA_FILE, 5, label=0)
    assert si.retrain_model() is True
    assert not (si.MODEL_DIR / "claude_rf.joblib").exists()
