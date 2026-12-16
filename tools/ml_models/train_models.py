#!/usr/bin/env python3
"""Train a small, documented subset of the enhanced_models suite.

Why this exists
---------------
``ml-forward-test.yml`` looks for trained models in
``ml_crypto_predictor/enhanced_models/models/*.joblib`` and refuses to run a
prediction cycle when fewer than 10 are present.  That directory has been
gitignored since the 2026-05-25 bloat fix (1,746 models / 3.6 GB), so on a
fresh GitHub runner MODEL_COUNT is always 0 and the workflow is a permanent
no-op (issue #2304).  ``enhanced-ml-crypto.yml`` and ``ml-monthly-retrain.yml``
retrain on the runner but never persist the models anywhere the next workflow
can see them.

This script trains a SMALL subset (default: 4 pairs x 2 timeframes x the 3
variants that build cleanly = 24 models) from keyless public klines, writes
them to the canonical models dir, and emits a manifest (seed, data window,
sha256 per file) so CI can upload them as an artifact / cache and
``ml-forward-test`` can restore them.

Usage
-----
    python tools/ml_models/train_models.py \
        --pairs BTCUSDT,ETHUSDT,SOLUSDT,XRPUSDT \
        --timeframes 1h,4h --bars 4000 --seed 42 \
        --out-dir ml_crypto_predictor/enhanced_models/models \
        --manifest-out ml_crypto_predictor/enhanced_models/models/model_manifest.json

The feature set is intentionally v1-only (``feature_engine.build_features``,
69 columns): that is exactly the frame ``live_picks_tracker.generate_predictions``
builds at prediction time, so a restored model predicts on the column layout it
was trained on.  (``train_full_suite`` adds v2/external/orderbook columns,
which are only available with network side services and are zero-filled at
serve time.)
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import sys
import time
import warnings
from pathlib import Path
from typing import Dict, List, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

try:
    from .manifest import (  # noqa: E402
        build_manifest,
        build_model_entry,
        data_window_from_frame,
        sha256_file,
        summarise,
        validate_manifest,
    )
except ImportError:  # direct script invocation (python tools/ml_models/train_models.py)
    from manifest import (  # noqa: E402
        build_manifest,
        build_model_entry,
        data_window_from_frame,
        sha256_file,
        summarise,
        validate_manifest,
    )

warnings.filterwarnings("ignore")

DEFAULT_PAIRS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT"]
DEFAULT_TIMEFRAMES = ["1h", "4h"]
DEFAULT_BARS = 4000
DEFAULT_SEED = 42
MIN_MODELS_FOR_FORWARD_TEST = 10


def _parse_csv(value: str) -> List[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


def _load_klines(pair: str, interval: str, bars: int, use_adapter: bool) -> "object":
    """Fetch OHLCV: keyless adapter (mirror rotation) first, trainer fetcher second."""
    from ml_crypto_predictor.enhanced_models.data_fetcher import fetch_klines
    from ml_crypto_predictor.enhanced_models.config import DATA_DIR

    cache_dir = DATA_DIR / "klines"
    if use_adapter:
        try:
            import keyless_crypto_bars as kcb
            cached = kcb.read_cache(cache_dir, pair, interval, bars)
            if cached is not None and len(cached) >= bars * 0.9:
                return cached
            df = kcb.fetch_klines_keyless(pair, interval, bars)
            if not df.empty:
                kcb.write_cache(df, cache_dir, pair, interval, bars)
                return df
        except Exception as exc:  # noqa: BLE001 - fall through to the trainer fetcher
            print(f"[train_models] keyless adapter failed for {pair} {interval}: {exc}")
    return fetch_klines(pair, interval, bars)


def _seed_trainer(seed: int):
    """Make the trainer deterministic for ``seed`` without editing it.

    * XGBoost / LightGBM: inject ``random_state`` into a per-process copy of
      MODEL_VARIANTS params (they carry no seed of their own).
    * RandomForest: ``_build_rf_model`` hard-codes random_state=42; wrap it so
      the seed is honoured (it passes **params directly, so the kwarg cannot
      be injected through MODEL_VARIANTS without a duplicate-kwarg TypeError).
    """
    from sklearn.ensemble import RandomForestClassifier
    from ml_crypto_predictor.enhanced_models import model_trainer

    seeded = copy.deepcopy(model_trainer.MODEL_VARIANTS)
    for name, cfg in seeded.items():
        params = cfg.get("params")
        if params is not None and cfg.get("type") in ("xgboost", "lightgbm"):
            params["random_state"] = seed
    model_trainer.MODEL_VARIANTS = seeded

    def _seeded_rf(params):
        return RandomForestClassifier(n_jobs=-1, random_state=seed, **params)

    model_trainer._build_rf_model = _seeded_rf


def _point_output_at(out_dir: Path):
    from ml_crypto_predictor.enhanced_models import model_trainer, meta_labeler

    out_dir.mkdir(parents=True, exist_ok=True)
    model_trainer.MODELS_DIR = out_dir
    meta_labeler.MODELS_DIR = out_dir


def _build_target_for(pair_df, tf_config):
    from ml_crypto_predictor.enhanced_models.config import TPSL_CONFIG
    from ml_crypto_predictor.enhanced_models.feature_engine import _atr, build_target

    tpsl = TPSL_CONFIG[tf_config["style"]]
    atr = _atr(pair_df["high"], pair_df["low"], pair_df["close"], 14)
    return build_target(
        pair_df["close"], tf_config["horizon"],
        tp_pct=tpsl["tp_atr_mult"] * 0.01,
        sl_pct=-tpsl["sl_atr_mult"] * 0.01,
        high=pair_df["high"], low=pair_df["low"],
        atr=atr,
        tp_atr_mult=tpsl["tp_atr_mult"],
        sl_atr_mult=tpsl["sl_atr_mult"],
    )


def train_subset(
    pairs: List[str],
    timeframes: List[str],
    bars: int,
    seed: int,
    out_dir: Path,
    manifest_out: Optional[Path] = None,
    use_adapter: bool = True,
) -> Dict:
    """Train the subset and return the manifest dict."""
    os.environ.setdefault("PYTHONHASHSEED", str(seed))
    import numpy as np
    import pandas as pd
    from ml_crypto_predictor.enhanced_models.config import TIMEFRAMES
    from ml_crypto_predictor.enhanced_models.data_fetcher import (
        fetch_fear_greed,
        fetch_funding_rates,
    )
    from ml_crypto_predictor.enhanced_models.feature_engine import build_features
    from ml_crypto_predictor.enhanced_models.model_trainer import (
        train_all_variants_for_pair,
    )

    np.random.seed(seed)
    _seed_trainer(seed)
    _point_output_at(out_dir)

    started = time.time()
    fear_greed = 50.0
    funding_rates: Dict[str, float] = {}
    try:
        fear_greed = fetch_fear_greed()
        funding_rates = fetch_funding_rates(pairs)
    except Exception as exc:  # noqa: BLE001 - context features fall back to neutral
        print(f"[train_models] context fetch failed ({exc}); using neutral values")

    entries: List[Dict] = []
    skipped: List[Dict] = []

    for tf_name in timeframes:
        if tf_name not in TIMEFRAMES:
            skipped.append({"pair": "*", "timeframe": tf_name, "reason": "unknown timeframe"})
            continue
        tf_config = TIMEFRAMES[tf_name]
        interval = tf_config["interval"]

        try:
            btc_df = _load_klines("BTCUSDT", interval, bars, use_adapter)
        except Exception as exc:  # noqa: BLE001
            print(f"[train_models] BTC data failed for {tf_name}: {exc}")
            btc_df = pd.DataFrame()
        if btc_df is None or btc_df.empty:
            skipped.append({"pair": "*", "timeframe": tf_name, "reason": "no BTC context data"})
            continue

        for pair in pairs:
            try:
                df = _load_klines(pair, interval, bars, use_adapter)
            except Exception as exc:  # noqa: BLE001
                skipped.append({"pair": pair, "timeframe": tf_name, "reason": f"fetch failed: {exc}"})
                continue
            if df is None or df.empty or len(df) < 300:
                skipped.append({"pair": pair, "timeframe": tf_name,
                                "reason": f"insufficient data ({0 if df is None else len(df)} rows)"})
                continue

            features = build_features(
                df, btc_df=btc_df,
                fear_greed=fear_greed,
                funding_rate=funding_rates.get(pair, 0.0),
            )
            target = _build_target_for(df, tf_config)
            window = data_window_from_frame(df)

            try:
                results = train_all_variants_for_pair(pair, tf_name, features, target)
            except Exception as exc:  # noqa: BLE001
                skipped.append({"pair": pair, "timeframe": tf_name,
                                "reason": f"train failed: {exc}"})
                continue
            if not results:
                skipped.append({"pair": pair, "timeframe": tf_name,
                                "reason": "no variants trained (insufficient samples?)"})
                continue

            for variant_name, (_model, result) in results.items():
                path = Path(result.model_path)
                if not path.exists():
                    skipped.append({"pair": pair, "timeframe": tf_name,
                                    "variant": variant_name,
                                    "reason": "model file missing after training"})
                    continue
                metrics = {
                    "roc_auc": getattr(result, "roc_auc", None),
                    "accuracy": getattr(result, "accuracy", None),
                    "train_samples": getattr(result, "train_samples", None),
                    "test_samples": getattr(result, "test_samples", None),
                }
                entries.append(build_model_entry(
                    file_name=path.name,
                    pair=pair,
                    timeframe=tf_name,
                    variant=variant_name,
                    seed=seed,
                    size_bytes=path.stat().st_size,
                    sha256=sha256_file(path),
                    metrics=metrics,
                    data_window=window,
                ))
                print(f"[train_models] {path.name} ({path.stat().st_size} bytes) "
                      f"AUC={metrics['roc_auc']}")

    manifest = build_manifest(
        entries=entries,
        skipped=skipped,
        seed=seed,
        trainer="ml_crypto_predictor.enhanced_models.model_trainer.train_all_variants_for_pair",
        provider="keyless: binance spot/futures mirrors + OKX (tools/ml_models/keyless_crypto_bars.py)"
        if use_adapter else "ml_crypto_predictor.enhanced_models.data_fetcher.fetch_klines",
        bars_requested=bars,
        cache_dir="ml_crypto_predictor/enhanced_models/data/klines",
        extra={
            "feature_set": "feature_engine.build_features (v1, 69 columns)",
            "elapsed_seconds": round(time.time() - started, 1),
            "python": sys.version.split()[0],
        },
    )

    if manifest_out is not None:
        manifest_out = Path(manifest_out)
        manifest_out.parent.mkdir(parents=True, exist_ok=True)
        manifest_out.write_text(json.dumps(manifest, indent=2, default=str), encoding="utf-8")

    return manifest


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pairs", default=",".join(DEFAULT_PAIRS),
                        help="comma-separated Binance-style symbols")
    parser.add_argument("--timeframes", default=",".join(DEFAULT_TIMEFRAMES))
    parser.add_argument("--bars", type=int, default=DEFAULT_BARS)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--out-dir", default="ml_crypto_predictor/enhanced_models/models")
    parser.add_argument("--manifest-out", default=None)
    parser.add_argument("--no-adapter", action="store_true",
                        help="use data_fetcher.fetch_klines directly instead of the keyless adapter")
    parser.add_argument("--min-models", type=int, default=MIN_MODELS_FOR_FORWARD_TEST,
                        help="exit 1 when fewer than this many models were produced")
    args = parser.parse_args(argv)

    out_dir = Path(args.out_dir)
    if not out_dir.is_absolute():
        out_dir = REPO_ROOT / out_dir
    manifest_out = Path(args.manifest_out) if args.manifest_out else out_dir / "model_manifest.json"
    if not manifest_out.is_absolute():
        manifest_out = REPO_ROOT / manifest_out

    manifest = train_subset(
        pairs=_parse_csv(args.pairs),
        timeframes=_parse_csv(args.timeframes),
        bars=args.bars,
        seed=args.seed,
        out_dir=out_dir,
        manifest_out=manifest_out,
        use_adapter=not args.no_adapter,
    )

    counts = summarise(manifest["models"], manifest.get("skipped", []))
    print("=" * 70)
    print(f"[train_models] trained {counts['models']} models "
          f"({counts['total_size_bytes'] / 1e6:.1f} MB) in {manifest['elapsed_seconds']}s")
    print(f"[train_models] pairs={counts['pairs']} timeframes={counts['timeframes']} "
          f"variants={counts['variants']} seed={args.seed}")
    if counts["skipped"]:
        print(f"[train_models] skipped: {counts['skipped']}")
    print(f"[train_models] manifest: {manifest_out}")

    problems = validate_manifest(manifest, out_dir)
    if problems:
        for p in problems:
            print(f"::error::manifest problem: {p}")
        return 2
    if counts["models"] < args.min_models:
        print(f"::error::trained only {counts['models']} models "
              f"(need >= {args.min_models} for ml-forward-test)")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
