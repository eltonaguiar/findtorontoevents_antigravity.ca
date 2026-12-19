"""_load_real_n_trials must count registry rows, not top-level dict values.

Regression (2026-12-19): both copies did
``len([h for h in registry.values() if isinstance(h, dict)])`` on
reports/hypothesis_registry.json, whose hypotheses are a *list* under the
"hypotheses" key. The count was therefore always 0 (and crashed outright
for a top-level list), so both harnesses silently used a made-up N=500
for DSR. The fix counts rows in every real shape (list-of-dicts,
{"hypotheses": [...]}, dict-keyed) and warns loudly (stderr, naming the
path and reason) whenever it falls back to 500.
"""
import importlib.util
import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]

# >100 rows so the conservative floor (max(count, 100)) cannot mask the count.
ROWS_150 = [{"id": f"H-{i:03d}", "asset_class": "CRYPTO"} for i in range(1, 151)]


def _load_module(name, relpath):
    spec = importlib.util.spec_from_file_location(name, REPO / relpath)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def rigorous():
    return _load_module("rigorous_backtest_harness_under_test",
                        "alpha_engine/rigorous_backtest_harness.py")


@pytest.fixture(scope="module")
def strategy():
    return _load_module("strategy_verification_engine_under_test",
                        "alpha_engine/strategy_verification_engine.py")


@pytest.fixture(params=["rigorous", "strategy"])
def harness(request, rigorous, strategy):
    return rigorous if request.param == "rigorous" else strategy


def _point_at(monkeypatch, harness, path):
    monkeypatch.setattr(harness, "REPO", str(Path(path).parent.parent)
                        if Path(path).name == "hypothesis_registry.json"
                        and Path(path).parent.name == "reports"
                        else str(Path(path)))


def _write_registry(tmp_path, payload):
    reports = tmp_path / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    path = reports / "hypothesis_registry.json"
    if isinstance(payload, str):
        path.write_text(payload)
    else:
        path.write_text(json.dumps(payload))
    return path


# --- 1. list-of-dicts file (top-level list) --------------------------------

def test_list_of_dicts_file_counts_rows(harness, tmp_path, monkeypatch, capsys):
    path = _write_registry(tmp_path, ROWS_150)
    _point_at(monkeypatch, harness, path)
    assert harness._load_real_n_trials() == 150
    assert capsys.readouterr().err == ""


# --- 2. live registry shape: {"hypotheses": [ ...dict rows... ]} ----------

def test_hypotheses_list_file_counts_rows(harness, tmp_path, monkeypatch, capsys):
    path = _write_registry(tmp_path, {"schema_version": "1.0", "hypotheses": ROWS_150})
    _point_at(monkeypatch, harness, path)
    assert harness._load_real_n_trials() == 150
    assert capsys.readouterr().err == ""


def test_hypotheses_list_plus_sibling_buckets_dedupes_ids(harness, tmp_path, monkeypatch):
    # ROWS_150 ids H-001..H-150; sibling bucket repeats H-001/H-002 and adds
    # two new ids plus one id-less row -> 150 + 3 = 153.
    payload = {
        "hypotheses": ROWS_150,
        "fork2_new_signals": [
            {"id": "H-001"}, {"id": "H-002"},
            {"id": "H-901"}, {"id": "H-902"}, {"note": "no id"},
            "a plain string note",
        ],
    }
    path = _write_registry(tmp_path, payload)
    _point_at(monkeypatch, harness, path)
    assert harness._load_real_n_trials() == 153


# --- 3. dict-keyed file ----------------------------------------------------

def test_dict_keyed_file_counts_dict_values(harness, tmp_path, monkeypatch, capsys):
    payload = {f"H-{i:03d}": {"asset_class": "ETF"} for i in range(1, 121)}
    payload["schema_version"] = "1.0"  # non-dict value must not be counted
    path = _write_registry(tmp_path, payload)
    _point_at(monkeypatch, harness, path)
    assert harness._load_real_n_trials() == 120
    assert capsys.readouterr().err == ""


# --- 4. missing file: loud fallback ----------------------------------------

def test_missing_file_warns_and_returns_500(harness, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(harness, "REPO", str(tmp_path))  # no reports/ under tmp
    assert harness._load_real_n_trials() == 500
    err = capsys.readouterr().err
    assert "WARNING" in err
    assert "hypothesis_registry.json" in err
    assert "not found" in err
    assert "500" in err


# --- 5. malformed file: loud fallback --------------------------------------

def test_malformed_file_warns_and_returns_500(harness, tmp_path, monkeypatch, capsys):
    path = _write_registry(tmp_path, "{not valid json")
    _point_at(monkeypatch, harness, path)
    assert harness._load_real_n_trials() == 500
    err = capsys.readouterr().err
    assert "WARNING" in err
    assert "hypothesis_registry.json" in err
    assert "JSONDecodeError" in err
    assert "500" in err


# --- 6. empty/unrecognisable shape: loud fallback (no silent 0-count) ------

def test_empty_registry_warns_and_returns_500(harness, tmp_path, monkeypatch, capsys):
    path = _write_registry(tmp_path, {"schema_version": "1.0", "hypotheses": []})
    _point_at(monkeypatch, harness, path)
    assert harness._load_real_n_trials() == 500
    err = capsys.readouterr().err
    assert "WARNING" in err
    assert "no hypothesis rows counted" in err


# --- 7. live file: real count, no fallback warning -------------------------

def test_live_registry_returns_real_count_without_warning(harness, capsys):
    n = harness._load_real_n_trials()
    assert n != 500, "live registry must not silently fall back to 500"
    assert n >= 100
    assert capsys.readouterr().err == ""
