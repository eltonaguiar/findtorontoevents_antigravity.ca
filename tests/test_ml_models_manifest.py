"""Offline tests for tools/ml_models/manifest.py (schema, hashing, verify CLI)."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from tools.ml_models import manifest as mf  # noqa: E402


def _write_model(path: Path, payload: bytes = b"model-bytes") -> str:
    path.write_bytes(payload)
    return hashlib.sha256(payload).hexdigest()


def _manifest_with_one_model(tmp_path: Path):
    model_file = tmp_path / "BTCUSDT_1h_C_random_forest.joblib"
    digest = _write_model(model_file)
    entry = mf.build_model_entry(
        file_name=model_file.name, pair="BTCUSDT", timeframe="1h",
        variant="C_random_forest", seed=42, size_bytes=model_file.stat().st_size,
        sha256=digest,
        metrics={"roc_auc": 0.55, "accuracy": 0.4, "train_samples": 100, "test_samples": 30},
        data_window={"start": "2026-01-01T00:00:00+00:00",
                     "end": "2026-02-01T00:00:00+00:00", "bars": 3000},
    )
    manifest = mf.build_manifest(
        entries=[entry], skipped=[], seed=42, trainer="t", provider="p",
        bars_requested=3000, cache_dir="ml_crypto_predictor/enhanced_models/data/klines",
    )
    return manifest, model_file


def test_identity_is_stable_and_seed_scoped():
    a = mf.model_identity("BTCUSDT", "1h", "C_random_forest", 42)
    b = mf.model_identity("BTCUSDT", "1h", "C_random_forest", 42)
    c = mf.model_identity("BTCUSDT", "1h", "C_random_forest", 43)
    assert a == b == "BTCUSDT|1h|C_random_forest|s42"
    assert a != c


def test_build_model_entry_carries_seed_window_and_metrics(tmp_path):
    model_file = tmp_path / "ETHUSDT_4h_A_xgboost.joblib"
    digest = _write_model(model_file, b"abc")
    entry = mf.build_model_entry(
        file_name=model_file.name, pair="ETHUSDT", timeframe="4h",
        variant="A_xgboost", seed=7, size_bytes=3, sha256=digest,
        metrics={"roc_auc": 0.61, "accuracy": 0.5, "train_samples": 80, "test_samples": 20},
        data_window={"start": "s", "end": "e", "bars": 500},
    )
    assert entry["seed"] == 7
    assert entry["roc_auc"] == 0.61
    assert entry["data_window"] == {"start": "s", "end": "e", "bars": 500}
    assert entry["sha256"] == digest
    assert entry["identity"] == "ETHUSDT|4h|A_xgboost|s7"


def test_summarise_collects_distinct_sets_and_total_size():
    entries = [
        {"pair": "BTCUSDT", "timeframe": "1h", "variant": "A", "seed": 42, "size_bytes": 10},
        {"pair": "BTCUSDT", "timeframe": "4h", "variant": "B", "seed": 42, "size_bytes": 5},
        {"pair": "ETHUSDT", "timeframe": "1h", "variant": "A", "seed": 42, "size_bytes": 7},
    ]
    s = mf.summarise(entries, skipped=[{"pair": "X", "reason": "no data"}])
    assert s["models"] == 3
    assert s["pairs"] == ["BTCUSDT", "ETHUSDT"]
    assert s["timeframes"] == ["1h", "4h"]
    assert s["variants"] == ["A", "B"]
    assert s["total_size_bytes"] == 22
    assert s["skipped"][0]["pair"] == "X"


def test_build_manifest_top_level_fields(tmp_path):
    manifest, _ = _manifest_with_one_model(tmp_path)
    assert manifest["schema_version"] == mf.MANIFEST_SCHEMA_VERSION
    assert manifest["seed"] == 42
    assert manifest["bars_requested"] == 3000
    assert manifest["counts"]["models"] == 1
    assert manifest["models"][0]["pair"] == "BTCUSDT"
    assert "generated_at" in manifest


def test_validate_manifest_accepts_consistent_manifest(tmp_path):
    manifest, _ = _manifest_with_one_model(tmp_path)
    assert mf.validate_manifest(manifest, tmp_path) == []


def test_validate_manifest_flags_missing_file(tmp_path):
    manifest, model_file = _manifest_with_one_model(tmp_path)
    model_file.unlink()
    problems = mf.validate_manifest(manifest, tmp_path)
    assert any("missing model file" in p for p in problems)


def test_validate_manifest_flags_sha_mismatch(tmp_path):
    manifest, model_file = _manifest_with_one_model(tmp_path)
    model_file.write_bytes(b"tampered")
    problems = mf.validate_manifest(manifest, tmp_path)
    assert any("sha256 mismatch" in p for p in problems)


def test_validate_manifest_flags_duplicate_identity(tmp_path):
    manifest, model_file = _manifest_with_one_model(tmp_path)
    manifest["models"].append(dict(manifest["models"][0]))
    manifest["counts"]["models"] = 2
    problems = mf.validate_manifest(manifest, tmp_path)
    assert any("duplicate identity" in p for p in problems)
    assert any("duplicate file" in p for p in problems)


def test_validate_manifest_flags_count_mismatch_and_bad_schema(tmp_path):
    manifest, _ = _manifest_with_one_model(tmp_path)
    manifest["counts"]["models"] = 99
    manifest["schema_version"] = 999
    problems = mf.validate_manifest(manifest, tmp_path)
    assert any("counts.models" in p for p in problems)
    assert any("schema_version" in p for p in problems)


def test_validate_manifest_rejects_empty_models(tmp_path):
    manifest, _ = _manifest_with_one_model(tmp_path)
    manifest["models"] = []
    problems = mf.validate_manifest(manifest, tmp_path)
    assert any("no models list" in p for p in problems)


def test_verify_cli_roundtrip(tmp_path, capsys):
    manifest, _ = _manifest_with_one_model(tmp_path)
    manifest_path = tmp_path / "model_manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    rc = mf.main(["verify", "--manifest", str(manifest_path), "--models-dir", str(tmp_path)])
    assert rc == 0
    assert "OK: 1 models verified" in capsys.readouterr().out

    (tmp_path / manifest["models"][0]["file"]).unlink()
    rc = mf.main(["verify", "--manifest", str(manifest_path), "--models-dir", str(tmp_path)])
    assert rc == 1
    assert "MANIFEST PROBLEM" in capsys.readouterr().err


def test_sha256_file_matches_hashlib(tmp_path):
    p = tmp_path / "blob.joblib"
    p.write_bytes(b"x" * 4096)
    assert mf.sha256_file(p) == hashlib.sha256(b"x" * 4096).hexdigest()
