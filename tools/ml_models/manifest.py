"""Manifest helpers for reproducible enhanced_models training runs.

Pure stdlib so the manifest schema and verification can be unit-tested
offline without pandas/sklearn/xgboost installed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional

MANIFEST_SCHEMA_VERSION = 1


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def data_window_from_frame(df) -> Dict:
    """Summarise a DataFrame indexed by UTC timestamp into a manifest window."""
    if df is None or len(df) == 0:
        return {"start": None, "end": None, "bars": 0}
    idx = df.index
    return {
        "start": idx[0].isoformat() if hasattr(idx[0], "isoformat") else str(idx[0]),
        "end": idx[-1].isoformat() if hasattr(idx[-1], "isoformat") else str(idx[-1]),
        "bars": int(len(df)),
    }


def model_identity(pair: str, timeframe: str, variant: str, seed: int) -> str:
    return f"{pair}|{timeframe}|{variant}|s{seed}"


def build_model_entry(
    file_name: str,
    pair: str,
    timeframe: str,
    variant: str,
    seed: int,
    size_bytes: int,
    sha256: str,
    metrics: Optional[Dict] = None,
    data_window: Optional[Dict] = None,
) -> Dict:
    """One model row in the manifest.  ``metrics`` is the trainer's
    TrainingResult-ish dict (roc_auc/accuracy/samples)."""
    metrics = metrics or {}
    return {
        "identity": model_identity(pair, timeframe, variant, seed),
        "file": file_name,
        "pair": pair,
        "timeframe": timeframe,
        "variant": variant,
        "seed": seed,
        "size_bytes": int(size_bytes),
        "sha256": sha256,
        "roc_auc": metrics.get("roc_auc"),
        "accuracy": metrics.get("accuracy"),
        "train_samples": metrics.get("train_samples"),
        "test_samples": metrics.get("test_samples"),
        "data_window": data_window or {"start": None, "end": None, "bars": 0},
    }


def summarise(entries: Iterable[Dict], skipped: Optional[List[Dict]] = None) -> Dict:
    entries = list(entries)
    return {
        "models": len(entries),
        "pairs": sorted({e["pair"] for e in entries}),
        "timeframes": sorted({e["timeframe"] for e in entries}),
        "variants": sorted({e["variant"] for e in entries}),
        "seeds": sorted({int(e["seed"]) for e in entries}),
        "total_size_bytes": sum(int(e.get("size_bytes", 0)) for e in entries),
        "skipped": list(skipped or []),
    }


def build_manifest(
    entries: List[Dict],
    skipped: List[Dict],
    seed: int,
    trainer: str,
    provider: str,
    bars_requested: int,
    cache_dir: str,
    extra: Optional[Dict] = None,
) -> Dict:
    """Assemble the top-level manifest document."""
    manifest = {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "generated_at": utc_now_iso(),
        "seed": int(seed),
        "trainer": trainer,
        "provider": provider,
        "bars_requested": int(bars_requested),
        "cache_dir": cache_dir,
        "counts": summarise(entries, skipped),
        "models": entries,
    }
    if extra:
        manifest.update(extra)
    return manifest


def validate_manifest(manifest: Dict, models_dir: Path) -> List[str]:
    """Return a list of problems; empty list means the manifest is consistent.

    Checks schema version, duplicate identities/files, existence on disk and
    sha256 match.  Does not require the models directory to contain ONLY the
    manifest's files (the production dir holds 1,746 models).
    """
    problems: List[str] = []
    if manifest.get("schema_version") != MANIFEST_SCHEMA_VERSION:
        problems.append(
            f"schema_version={manifest.get('schema_version')!r} != {MANIFEST_SCHEMA_VERSION}"
        )
    models = manifest.get("models")
    if not isinstance(models, list) or not models:
        problems.append("manifest has no models list")
        return problems

    models_dir = Path(models_dir)
    seen_ids = set()
    seen_files = set()
    for i, entry in enumerate(models):
        for key in ("file", "pair", "timeframe", "variant", "seed", "sha256"):
            if key not in entry:
                problems.append(f"model[{i}] missing key {key!r}")
        identity = entry.get("identity") or model_identity(
            entry.get("pair", ""), entry.get("timeframe", ""),
            entry.get("variant", ""), int(entry.get("seed", 0)),
        )
        if identity in seen_ids:
            problems.append(f"duplicate identity {identity}")
        seen_ids.add(identity)

        fname = entry.get("file", "")
        if fname in seen_files:
            problems.append(f"duplicate file {fname}")
        seen_files.add(fname)

        path = models_dir / fname
        if not path.exists():
            problems.append(f"missing model file {fname}")
            continue
        if entry.get("sha256"):
            actual = sha256_file(path)
            if actual != entry["sha256"]:
                problems.append(f"sha256 mismatch for {fname}")
        if entry.get("size_bytes") is not None and path.stat().st_size != int(entry["size_bytes"]):
            problems.append(f"size mismatch for {fname}")

    counts = manifest.get("counts") or {}
    if counts.get("models") != len(models):
        problems.append(
            f"counts.models={counts.get('models')!r} != len(models)={len(models)}"
        )
    return problems


def _cmd_verify(args) -> int:
    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    problems = validate_manifest(manifest, Path(args.models_dir))
    if problems:
        for p in problems:
            print(f"MANIFEST PROBLEM: {p}", file=sys.stderr)
        return 1
    print(f"OK: {len(manifest.get('models', []))} models verified against {args.models_dir}")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Verify an enhanced_models manifest")
    sub = parser.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("verify")
    v.add_argument("--manifest", required=True)
    v.add_argument("--models-dir", required=True)
    v.set_defaults(func=_cmd_verify)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
