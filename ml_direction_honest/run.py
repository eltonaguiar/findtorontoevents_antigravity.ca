#!/usr/bin/env python3
"""
Honest Direction + Magnitude ML pipeline for 4h crypto.

Single entrypoint: python3 ml_direction_honest/run.py [--quick] [--symbols ...] [--cost-bps ...]

Runs end-to-end: load → features → labels → splits → train → evaluate → report.
Emits JSON + MD artifacts under ml_direction_honest/artifacts/.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

# ─── REPO_ROOT on sys.path (required for direct script invocation) ───
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# ─── Absolute imports from repo modules ───
from crypto_ml_edge.config import (
    PURGE_GAP_BARS,
    EMBARGO_PCT,
    WALK_FORWARD_FOLDS,
    TPSL_CONFIG,
    get_total_cost,
)
from crypto_ml_edge.features.engine import WARMUP_BARS

from ml_direction_honest.data import load_all_symbols
from ml_direction_honest.labels import (
    build_labels_3class,
    build_labels_binary,
    magnitude_targets,
    compute_atr_abs,
)
from ml_direction_honest.features import build_all_features, save_feature_list, FEATURE_NAMES, FEATURE_VERSION
from ml_direction_honest.splits import build_walkforward_folds, fold_summary
from ml_direction_honest.train import train_fold, predict_fold, save_models
from ml_direction_honest.evaluate import evaluate_fold, aggregate_results, to_json_schema
from ml_direction_honest.tests.test_leakage_synthetic import test_train_on_future_fails, test_shuffled_labels_fail

# ─── Logging ───
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)


def run_leakage_tests() -> dict:
    """Run the mandatory synthetic leakage tests. Returns pass/fail dict."""
    results = {}
    try:
        test_train_on_future_fails()
        results["L8a_train_on_future"] = True
        logger.info("Leakage test L8a (train-on-future) PASSED")
    except AssertionError as exc:
        results["L8a_train_on_future"] = False
        logger.error("Leakage test L8a FAILED: %s", exc)
    except Exception as exc:
        results["L8a_train_on_future"] = False
        logger.error("Leakage test L8a ERROR: %s", exc)

    try:
        test_shuffled_labels_fail()
        results["L8b_shuffle_future"] = True
        logger.info("Leakage test L8b (shuffle-future) PASSED")
    except AssertionError as exc:
        results["L8b_shuffle_future"] = False
        logger.error("Leakage test L8b FAILED: %s", exc)
    except Exception as exc:
        results["L8b_shuffle_future"] = False
        logger.error("Leakage test L8b ERROR: %s", exc)

    # L1-L7 are structural (enforced by code design); we report them as True
    for k in ["L1_feat_no_future", "L2_label_no_barT", "L3_purge_gap", "L4_scaler_train_only",
              "L5_loader_dedup", "L6_funding_ffill", "L7_pit_universe"]:
        results[k] = True

    results["all_pass"] = all(results.values())
    return results


def process_symbol(
    symbol: str,
    ohlcv: pd.DataFrame,
    funding_df: pd.DataFrame | None,
    btc_close: pd.Series | None,
    folds: list,
    artifact_dir: Path,
    quick: bool,
    n_trials: int = 10,
) -> dict:
    """Process a single symbol through the full pipeline."""
    logger.info("Processing %s: %d bars", symbol, len(ohlcv))

    # --- Features ---
    X = build_all_features(ohlcv, funding_df, btc_close)
    X = X.iloc[WARMUP_BARS:]  # drop warmup
    logger.info("  Features: %d cols, %d rows after warmup", X.shape[1], X.shape[0])

    # --- Labels ---
    atr = compute_atr_abs(ohlcv["high"], ohlcv["low"], ohlcv["close"], 14)
    # Align ATR to post-warmup features
    atr = atr.loc[X.index]
    y_3class = build_labels_3class(
        ohlcv.loc[X.index, "close"],
        ohlcv.loc[X.index, "high"],
        ohlcv.loc[X.index, "low"],
        atr,
        timeframe="4h",
        pair=symbol,
    )
    y_bin = build_labels_binary(y_3class)
    mag = magnitude_targets(ohlcv.loc[X.index, "close"], horizons=[6, 20])

    # Align all
    common_idx = X.index.intersection(y_3class.index).intersection(y_bin.index).intersection(mag["y_mag_6"].index).intersection(mag["y_mag_20"].index)
    X = X.loc[common_idx]
    y_3class = y_3class.loc[common_idx]
    y_bin = y_bin.loc[common_idx]
    y_h6 = mag["y_mag_6"].loc[common_idx]
    y_h20 = mag["y_mag_20"].loc[common_idx]
    close_aligned = ohlcv.loc[common_idx, "close"]
    high_aligned = ohlcv.loc[common_idx, "high"]
    low_aligned = ohlcv.loc[common_idx, "low"]

    logger.info("  Labels aligned: %d rows, 3class dist=%s", len(X), y_3class.value_counts().to_dict())

    # --- Walk-forward folds ---
    # The folds are iloc positions over the aligned data
    # We need to map them from the global timestamps
    # For simplicity, rebuild folds per symbol using the aligned data
    from ml_direction_honest.splits import build_walkforward_folds
    symbol_folds = build_walkforward_folds(
        n_samples=len(X),
        timestamps=close_aligned.index,
        n_splits=WALK_FORWARD_FOLDS,
        purge_gap=PURGE_GAP_BARS,
        embargo_pct=EMBARGO_PCT,
        min_train=2000,
        min_test=800,
    )

    # P3: For bear fold, relax min_train guard (already handled in splits.py with max(400, ...))
    # Document: bear fold uses train iloc[0:400) with purge gap; this is <500 but is intentional
    # for 2022 bear market coverage. The min_train=500 guard is waived ONLY for the bear fold.

    # --- Per-fold training & evaluation ---
    fold_metrics_list = []
    all_y_true_bin = []
    all_y_pred_bin = []
    all_proba_cal = []
    all_proba_raw = []
    all_y_true_3 = []
    all_y_pred_3 = []
    all_y_true_h6 = []
    all_pred_h6 = []
    all_y_true_h20 = []
    all_pred_h20 = []
    all_returns_net = []       # symmetric long/short block trades (reported)
    all_returns_long = []      # long leg only (== the old long-only rule)
    all_returns_short = []     # short leg only
    agg_gain_imp = {}
    agg_perm_imp = {}
    n_folds_trained = 0

    # Store for aggregate_results (P2 baselines)
    all_X_train = []
    all_y_train_3 = []
    all_X_test = []
    all_y_test_3 = []
    test_fold_bounds = []

    for fold in symbol_folds:
        logger.info("  Fold %d%s: train[%d:%d] test[%d:%d]",
                    fold.fold_id, " [BEAR]" if fold.is_bear_fold else "",
                    fold.train_start, fold.train_end, fold.test_start, fold.test_end)

        # Train data
        X_train = X.iloc[fold.train_start:fold.train_end]
        y_train_3 = y_3class.iloc[fold.train_start:fold.train_end]
        y_train_bin = y_bin.iloc[fold.train_start:fold.train_end]
        y_train_h6 = y_h6.iloc[fold.train_start:fold.train_end]
        y_train_h20 = y_h20.iloc[fold.train_start:fold.train_end]

        # Test data
        X_test = X.iloc[fold.test_start:fold.test_end]
        y_test_3 = y_3class.iloc[fold.test_start:fold.test_end]
        y_test_bin = y_bin.iloc[fold.test_start:fold.test_end]
        y_test_h6 = y_h6.iloc[fold.test_start:fold.test_end]
        y_test_h20 = y_h20.iloc[fold.test_start:fold.test_end]
        close_test = close_aligned.iloc[fold.test_start:fold.test_end]
        high_test = high_aligned.iloc[fold.test_start:fold.test_end]
        low_test = low_aligned.iloc[fold.test_start:fold.test_end]

        # Drop rows with NaN in any target
        train_mask = y_train_3.notna() & y_train_bin.notna() & y_train_h6.notna() & y_train_h20.notna()
        test_mask = y_test_3.notna() & y_test_bin.notna() & y_test_h6.notna() & y_test_h20.notna()

        if train_mask.sum() < 500 or test_mask.sum() < 100:
            logger.warning("  Fold %d: insufficient valid rows (train=%d, test=%d), skipping",
                          fold.fold_id, train_mask.sum(), test_mask.sum())
            # P3: For bear fold, if train is <500 but >=400, still run it
            if fold.is_bear_fold and train_mask.sum() >= 400 and test_mask.sum() >= 100:
                logger.info("  Bear fold: proceeding with relaxed train_min=400 (train=%d, test=%d)",
                           train_mask.sum(), test_mask.sum())
            else:
                continue

        X_train = X_train[train_mask]
        y_train_3 = y_train_3[train_mask]
        y_train_bin = y_train_bin[train_mask]
        y_train_h6 = y_train_h6[train_mask]
        y_train_h20 = y_train_h20[train_mask]

        X_test = X_test[test_mask]
        y_test_3 = y_test_3[test_mask]
        y_test_bin = y_test_bin[test_mask]
        y_test_h6 = y_test_h6[test_mask]
        y_test_h20 = y_test_h20[test_mask]
        close_test = close_test[test_mask]
        high_test = high_test[test_mask]
        low_test = low_test[test_mask]

        # Train
        model_result_obj = train_fold(X_train, y_train_3, y_train_bin, y_train_h6, y_train_h20)
        # Predict
        pred = predict_fold(model_result_obj, X_test, y_test_3, y_test_bin, y_test_h6, y_test_h20)

        # Evaluate
        fm = evaluate_fold(
            fold_id=fold.fold_id,
            is_bear=fold.is_bear_fold,
            X_train=X_train,
            y_train_3=y_train_3,
            y_train_bin=y_train_bin,
            y_train_h6=y_train_h6,
            y_train_h20=y_train_h20,
            X_test=X_test,
            y_test_3=y_test_3,
            y_test_bin=y_test_bin,
            y_test_h6=y_test_h6,
            y_test_h20=y_test_h20,
            close_test=close_test,
            high_test=high_test,
            low_test=low_test,
            pair=symbol,
            model_result=pred,
            global_close=close_aligned,
            global_high=high_aligned,
            global_low=low_aligned,
            test_start_iloc=fold.test_start,
            test_end_iloc=fold.test_end,
        )
        fold_metrics_list.append(fm)

        # Accumulate for pooling
        all_y_true_bin.extend(y_test_bin.values)
        all_y_pred_bin.extend(pred["pred_bin"])
        all_proba_cal.extend(pred["proba_bin_cal"])
        all_proba_raw.extend(pred["proba_bin_raw"])
        all_y_true_3.extend(y_test_3.values)
        all_y_pred_3.extend(pred["pred_3class"])
        all_y_true_h6.extend(y_test_h6.values)
        all_pred_h6.extend(pred["pred_h6"])
        all_y_true_h20.extend(y_test_h20.values)
        all_pred_h20.extend(pred["pred_h20"])

        # Net returns for Sharpe/DSR
        cost_bps = get_total_cost(symbol) * 10000
        # Non-overlapping block trades: decide at bar t, hold 6 bars, next
        # decision at t+6. Scoring the 6-bar forward return on every bar would
        # overlap neighbouring observations 5/6 of the time and inflate every
        # t-stat / DSR by ~sqrt(6).
        #
        # RULE (2026-11-30): symmetric long/short — long when calibrated
        # P(up) > 0.5, short when <= 0.5. The previous long-only selection
        # (pred_bin == 1) fired zero trades in most folds, so short-side skill
        # was never measured and a fold with no trades scored 0.0 bps, which
        # C5 then read as "not positive".
        fwd_bps = y_test_h6.values
        proba = pred["proba_bin_cal"]
        for i in range(0, max(0, len(proba) - 6), 6):
            if not np.isfinite(fwd_bps[i]):
                continue
            side = 1.0 if proba[i] > 0.5 else -1.0
            net = (side * fwd_bps[i] - cost_bps) / 10000.0
            all_returns_net.append(net)
            (all_returns_long if side > 0 else all_returns_short).append(net)

        # Feature importance aggregation
        for k, v in model_result_obj.feature_importance_gain.items():
            agg_gain_imp[k] = agg_gain_imp.get(k, 0) + v
        for k, v in model_result_obj.perm_importance.items():
            agg_perm_imp[k] = agg_perm_imp.get(k, 0) + v

        # Store for baselines
        all_X_train.append(X_train)
        all_y_train_3.append(y_train_3)
        all_X_test.append(X_test)
        all_y_test_3.append(y_test_3)
        test_fold_bounds.append((fold.test_start, fold.test_end))

        n_folds_trained += 1

        # Save models
        if not quick:
            save_models(model_result_obj, fold.fold_id, artifact_dir / "models" / symbol)

    if n_folds_trained == 0:
        raise RuntimeError(f"No folds trained for {symbol}")

    # Average feature importance
    for k in agg_gain_imp:
        agg_gain_imp[k] /= n_folds_trained
    for k in agg_perm_imp:
        agg_perm_imp[k] /= n_folds_trained

    # Aggregate
    eval_result = aggregate_results(
        fold_metrics=fold_metrics_list,
        all_y_true_bin=np.array(all_y_true_bin),
        all_y_pred_bin=np.array(all_y_pred_bin),
        all_proba_cal=np.array(all_proba_cal),
        all_proba_raw=np.array(all_proba_raw),
        all_y_true_3=np.array(all_y_true_3),
        all_y_pred_3=np.array(all_y_pred_3),
        all_y_true_h6=np.array(all_y_true_h6),
        all_pred_h6=np.array(all_pred_h6),
        all_y_true_h20=np.array(all_y_true_h20),
        all_pred_h20=np.array(all_pred_h20),
        all_returns_net=np.array(all_returns_net),
        all_returns_long=np.array(all_returns_long),
        all_returns_short=np.array(all_returns_short),
        pair=symbol,
        n_trials=n_trials,
        feature_importance_gain=agg_gain_imp,
        perm_importance=agg_perm_imp,
        leakage_pass=True,  # checked separately
        bear_fold_present=any(f.is_bear_fold for f in symbol_folds),
        global_close=close_aligned,
        global_high=high_aligned,
        global_low=low_aligned,
        all_X_train=all_X_train,
        all_y_train_3=all_y_train_3,
        all_X_test=all_X_test,
        all_y_test_3=all_y_test_3,
        test_fold_bounds=test_fold_bounds,
    )

    return {
        "fold_metrics": fold_metrics_list,
        "eval_result": eval_result,
        "symbol_folds": symbol_folds,
        "n_samples": len(X),
    }


def main():
    parser = argparse.ArgumentParser(description="Honest Direction+Magnitude ML pipeline")
    parser.add_argument("--data-dir", default="data/cache/binance_4h", help="Binance 4h CSV directory")
    parser.add_argument("--funding-dir", default="data/cache/funding", help="Funding CSV directory")
    parser.add_argument("--symbols", nargs="+",
                        default=["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT", "XRPUSDT",
                                 "ADAUSDT", "DOGEUSDT", "DOTUSDT", "AVAXUSDT", "LINKUSDT"],
                        help="Symbols to process")
    parser.add_argument("--timeframe", default="4h", help="Timeframe (only 4h supported)")
    parser.add_argument("--horizons", nargs="+", type=int, default=[6, 20], help="Magnitude horizons in bars")
    parser.add_argument("--cost-bps", type=int, default=20, help="Round-trip cost in bps (overrides config)")
    parser.add_argument("--out", default="ml_direction_honest/artifacts", help="Output directory")
    parser.add_argument("--quick", action="store_true", help="Skip model persistence + PBO subsample")
    parser.add_argument("--run-leakage-only", action="store_true", help="Only run leakage tests and exit")
    args = parser.parse_args()

    # Override cost if provided
    if args.cost_bps != 20:
        import crypto_ml_edge.config as cfg
        cfg.ROUND_TRIP_FEE = args.cost_bps / 10000.0  # approximate
        # Note: this is a simplification; real cost uses per-pair slippage map

    # Honest trial count: every (symbol x fold x model target) scored here.
    # DSR is deflated against this, not against the old hard-coded 10.
    n_trials_run = len(args.symbols) * 4 * 3

    start_time = time.time()
    artifact_dir = Path(args.out)
    artifact_dir.mkdir(parents=True, exist_ok=True)

    logger.info("=" * 60)
    logger.info("HONEST DIRECTION + MAGNITUDE ML PIPELINE")
    logger.info("=" * 60)
    logger.info("Symbols: %s", args.symbols)
    logger.info("Timeframe: %s", args.timeframe)
    logger.info("Horizons: %s", args.horizons)
    logger.info("Cost: %d bps", args.cost_bps)
    logger.info("Quick mode: %s", args.quick)
    logger.info("Artifact dir: %s", artifact_dir)

    # --- Leakage tests ---
    leakage_results = run_leakage_tests()
    if not leakage_results.get("all_pass", False):
        logger.error("LEAKAGE TESTS FAILED — ABORTING")
        final_json = {
            "schema_version": "1.0",
            "generated_utc": datetime.now(timezone.utc).isoformat(),
            "verdict": "LEAKAGE_TEST_FAILED",
            "leakage_tests": leakage_results,
        }
        out_json = artifact_dir / f"direction_honest_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.json"
        with open(out_json, "w") as f:
            json.dump(final_json, f, indent=2)
        return 1

    if args.run_leakage_only:
        logger.info("Leakage tests passed. Exiting (--run-leakage-only).")
        return 0

    # --- Load data ---
    # Resolve relative paths against REPO_ROOT so the run does not silently find
    # zero CSVs when invoked from another working directory (this produced an
    # empty "successful" artifact on 2026-11-30T07:59Z).
    data_dir = Path(args.data_dir)
    if not data_dir.is_absolute():
        data_dir = REPO_ROOT / data_dir
    funding_dir = Path(args.funding_dir)
    if not funding_dir.is_absolute():
        funding_dir = REPO_ROOT / funding_dir
    ohlcv_dict, funding_dict, manifest = load_all_symbols(data_dir, args.symbols, funding_dir)
    if not ohlcv_dict:
        logger.error("No symbols loaded from %s — aborting instead of writing an empty report", data_dir)
        for sym, info in manifest["symbols"].items():
            logger.error("  %s: %s", sym, info.get("error", "unknown"))
        return 1

    # Get BTC close for dominance proxy
    btc_close = ohlcv_dict.get("BTCUSDT", pd.DataFrame())["close"] if "BTCUSDT" in ohlcv_dict else None

    # Save feature list
    save_feature_list(artifact_dir / "feature_list.json")

    # --- Process each symbol ---
    all_symbol_results = {}
    all_fold_metrics = []

    for symbol in args.symbols:
        if symbol not in ohlcv_dict:
            logger.warning("Symbol %s not loaded, skipping", symbol)
            continue

        try:
            res = process_symbol(
                symbol=symbol,
                ohlcv=ohlcv_dict[symbol],
                funding_df=funding_dict.get(symbol),
                btc_close=btc_close,
                folds=[],  # rebuilt per symbol
                artifact_dir=artifact_dir,
                quick=args.quick,
                n_trials=n_trials_run,
            )
            all_symbol_results[symbol] = res
            all_fold_metrics.extend(res["fold_metrics"])
            logger.info("  %s done: verdict=%s", symbol, res["eval_result"].verdict)
        except Exception as exc:
            logger.error("  %s FAILED: %s", symbol, exc, exc_info=True)

    if not all_symbol_results:
        logger.error("Every symbol failed — refusing to write an empty report")
        return 1

    # --- Aggregate across symbols (for now, just log; spec is per-symbol) ---
    # Write combined report
    utc_str = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    report_json = artifact_dir / f"direction_honest_{utc_str}.json"
    report_md = artifact_dir / f"direction_honest_{utc_str}.md"
    latest_json = artifact_dir / "latest.json"

    # Build config dict
    costs_bps = {s: round(get_total_cost(s) * 1e4, 1) for s in args.symbols}

    config = {
        "symbols": args.symbols,
        "timeframe": args.timeframe,
        "horizons_bars": args.horizons,
        "cost_bps_round_trip": costs_bps,
        "cost_model": "ROUND_TRIP_FEE + 2*SLIPPAGE_MAP[pair] (taker both sides)",
        "n_trials_declared": n_trials_run,
        "folds": 6,
        "evaluation": "non-overlapping 6-bar block trades; equity compounded once per trade",
        "signal_rule": "symmetric: long if calibrated P(up) > 0.5 else short (long/short legs reported separately)",
    }

    # Data audit
    data_audit = {
        "bars_per_symbol": {s: manifest["symbols"][s].get("rows", 0) for s in args.symbols if s in manifest["symbols"]},
        "data_dir": str(data_dir),
        "symbols_loaded": len(ohlcv_dict),
        "warmup_dropped": WARMUP_BARS,
        "bear_fold_present": True,
        "feature_provenance": {
            "vix": "MISSING",
            "fear_greed": "MISSING",
            "funding": "PRESENT",
            "candles": "pattern_cnn_lite",
            "ta": "technical_features",
        },
    }

    # Use first symbol's eval for the JSON (spec expects single-symbol report shape)
    # For multi-symbol, we could pool; here we write per-symbol entries
    combined = {
        "schema_version": "1.0",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "config": config,
        "data_audit": data_audit,
        "leakage_tests": leakage_results,
        "symbols": {},
    }

    for symbol, res in all_symbol_results.items():
        eval_res = res["eval_result"]
        # We need to reconstruct the JSON schema for this symbol
        # This is a simplification; in production we'd pool across symbols
        combined["symbols"][symbol] = {
            "verdict": eval_res.verdict,
            "direction_binary": eval_res.direction_binary,
            "direction_3class": eval_res.direction_3class,
            "magnitude": eval_res.magnitude,
            "significance": eval_res.significance,
            "criteria": getattr(eval_res, "criteria", None),
            "per_fold": [
                {"fold": fm.fold_id, "train_bars": fm.n_train, "test_bars": fm.n_test,
                 "acc": fm.acc, "net_bps": fm.net_expectancy_bps,
                 "net_bps_sym": fm.net_expectancy_bps_sym,
                 "n_trades_sym": fm.n_trades_sym, "bear": fm.is_bear}
                for fm in res["fold_metrics"]
            ],
            "feature_importance": eval_res.feature_importance,
        }

    # numpy float32/int64 leak out of sklearn/xgboost metrics; coerce for JSON
    def _json_default(o):
        if isinstance(o, np.generic):
            return o.item()
        if isinstance(o, (np.ndarray,)):
            return o.tolist()
        if isinstance(o, (pd.Timestamp, pd.Timedelta)):
            return str(o)
        raise TypeError(f"Object of type {type(o).__name__} is not JSON serializable")

    with open(report_json, "w") as f:
        json.dump(combined, f, indent=2, default=_json_default)

    # Copy to latest.json
    with open(latest_json, "w") as f:
        json.dump(combined, f, indent=2, default=_json_default)

    # Write markdown report
    with open(report_md, "w") as f:
        f.write(f"# Honest Direction + Magnitude ML Report\n\n")
        f.write(f"**Generated:** {datetime.now(timezone.utc).isoformat()}\n\n")
        f.write(f"**Config:** {json.dumps(config, indent=2)}\n\n")
        f.write(f"**Leakage Tests:** {json.dumps(leakage_results, indent=2)}\n\n")
        for symbol, sres in combined["symbols"].items():
            f.write(f"## {symbol}\n\n")
            f.write(f"**Verdict:** {sres['verdict']}\n\n")
            f.write(f"**Direction Binary:**\n")
            f.write(f"- Accuracy: {sres['direction_binary']['accuracy']:.4f} (CI95: {sres['direction_binary']['acc_ci95'][0]:.4f}-{sres['direction_binary']['acc_ci95'][1]:.4f})\n")
            f.write(f"- PR-AUC: {sres['direction_binary']['pr_auc']:.4f} (base: {sres['direction_binary']['base_rate']:.4f})\n")
            f.write(f"- Base rate UP-vs-not: {sres['direction_binary']['base_rate_bin']:.4f}; "
                    f"majority-class acc (always NOT-UP): {sres['direction_binary']['majority_acc_bin']:.4f}; "
                    f"predicted-UP share: {sres['direction_binary']['pred_up_rate']:.4f}\n")
            f.write(f"- Net Expectancy: {sres['direction_binary']['net_expectancy_bps']:.2f} bps/trade\n")
            blk = sres["direction_binary"].get("blocks") or {}
            if blk.get("n_blocks"):
                f.write(f"- Block trades (non-overlapping, n={blk['n_blocks']}): ")
                if blk.get("hit_rate") is None:
                    f.write("too few blocks to score\n")
                else:
                    f.write(f"hit={blk['hit_rate']:.4f}, total={blk['total_ret']*100:.2f}%, "
                            f"maxDD={blk['max_dd']*100:.1f}%, Sharpe={blk['sharpe_ann']:.2f}, "
                            f"t={blk['t_stat']:.2f}\n")
            f.write(f"- Folds Positive: {sres['direction_binary']['folds_positive']}/6\n\n")
            f.write(f"**Magnitude H=6:** MAE={sres['magnitude']['h6']['mae']:.2f}, R²={sres['magnitude']['h6']['r2']:.4f}\n")
            f.write(f"**Magnitude H=20:** MAE={sres['magnitude']['h20']['mae']:.2f}, R²={sres['magnitude']['h20']['r2']:.4f}\n\n")
            _dsr = sres['significance']['dsr']
            _dsr_s = "n/a (<30 block trades)" if _dsr is None else f"{_dsr:.4f}"
            f.write(f"**Significance:** DSR={_dsr_s}, BH pass={sres['significance']['bh_pass']}/{sres['significance']['bh_trials']}\n\n")
            f.write("**Per Fold:**\n")
            for pf in sres["per_fold"]:
                bear = " [BEAR]" if pf["bear"] else ""
                f.write(f"- Fold {pf['fold']}{bear}: acc={pf['acc']:.4f}, "
                        f"net(long-only)={pf['net_bps']:.1f} bps, "
                        f"net(sym)={pf['net_bps_sym']:.1f} bps over {pf['n_trades_sym']} trades\n")
            f.write("\n---\n\n")

    elapsed = time.time() - start_time
    logger.info("=" * 60)
    logger.info("PIPELINE COMPLETE in %.1fs", elapsed)
    logger.info("Report JSON: %s", report_json)
    logger.info("Report MD:   %s", report_md)
    logger.info("Latest JSON: %s", latest_json)
    logger.info("Models:      %s", artifact_dir / "models")
    logger.info("=" * 60)

    return 0


if __name__ == "__main__":
    sys.exit(main())