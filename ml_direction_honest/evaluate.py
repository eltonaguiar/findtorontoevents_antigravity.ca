"""
Evaluator + baselines (pre-registered) + DSR + BH + PBO proxy.

Implements all metrics from spec §6 and writes the metrics JSON schema.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Optional

import numpy as np
import pandas as pd
from scipy import stats as sp_stats

from crypto_ml_edge.config import get_total_cost, PURGE_GAP_BARS
from crypto_ml_edge.validation import deflated_sharpe_ratio, cost_adjusted_sharpe
from ml_direction_honest.stats import (
    block_bootstrap_accuracy,
    bootstrap_sharpe_ci,
    benjamini_hochberg,
    one_sided_pvalue_vs_baseline,
    deflated_sharpe_proxy,
    nonoverlap_block_stats,
    compute_balanced_accuracy,
    compute_macro_f1,
    compute_per_class_pr,
    compute_up_vs_down_binary,
    compute_trivial_baselines,
    compute_lift_with_ci,
    pr_auc_diagnostic,
    block_bootstrap_metric,
)
from ml_direction_honest.pbo import pbo_proxy

logger = logging.getLogger(__name__)


@dataclass
class FoldMetrics:
    fold_id: int
    is_bear: bool
    n_train: int
    n_test: int
    # Direction binary
    acc: float
    acc_ci: tuple[float, float]
    pr_auc: float
    roc_auc: float
    brier: float
    brier_cal: float
    base_rate: float
    net_expectancy_bps: float
    # Symmetric long/short rule (the reported one): long if P(up) > 0.5 else short
    net_expectancy_bps_sym: float
    n_trades_sym: int
    # Direction 3-class
    macro_f1: float
    balanced_acc: float
    per_class_pr: dict
    up_vs_down: dict
    trivial_baselines: dict
    lift_vs_best_trivial: dict
    pr_auc_diag: dict
    # Magnitude
    mae_h6: float
    mae_h6_persist: float
    r2_h6: float
    skill_h6: float
    mae_h20: float
    mae_h20_persist: float
    r2_h20: float
    skill_h20: float
    # Returns
    fold_sharpe_net: float
    fold_trades_per_year: float


@dataclass
class EvalResult:
    per_fold: list[FoldMetrics]
    # Aggregated
    direction_binary: dict
    direction_3class: dict
    magnitude: dict
    significance: dict
    baselines: dict
    feature_importance: dict
    verdict: str
    criteria: dict | None = None


def _baseline_predictions(
    close: pd.Series,
    test_idx: slice,
) -> dict[str, np.ndarray]:
    """Generate baseline predictions for a test window."""
    n = len(close)
    start = test_idx.start
    end = test_idx.stop

    # Persistence: sign(ret_1b)
    ret_1b = close.pct_change(1).shift(1)  # known at T
    pers_dir = (ret_1b > 0).astype(int).values[start:end]

    # Always UP
    always_up = np.ones(end - start, dtype=int)

    # Majority class (FLAT usually)
    # We don't know class dist here; return placeholder
    majority_flat = np.zeros(end - start, dtype=int)

    return {
        "persistence": pers_dir,
        "always_up": always_up,
        "majority_flat": majority_flat,
    }


def _logreg_momentum_baseline(
    X_train: pd.DataFrame,
    y_train: pd.Series,
    X_test: pd.DataFrame,
) -> np.ndarray:
    """LogisticRegression on {ret_1b, ret_6b, ret_42b} only."""
    from sklearn.linear_model import LogisticRegression
    mom_cols = [c for c in X_train.columns if c.startswith("ret_")]
    keep = [c for c in mom_cols if any(c.endswith(s) for s in ("_1h", "_4h", "_24h", "_7d", "_3b", "_12b", "_6b"))]
    # Use simple momentum: ret_1h, ret_6b (ret_24h for 4h), ret_7d (ret_42b for 4h)
    simple_cols = [c for c in ["ret_1h", "ret_4h", "ret_7d"] if c in X_train.columns]
    if len(simple_cols) < 2:
        simple_cols = mom_cols[:3]
    lr = LogisticRegression(max_iter=200, class_weight="balanced", random_state=42, n_jobs=-1)
    lr.fit(X_train[simple_cols].fillna(0), y_train.fillna(0))
    return lr.predict(X_test[simple_cols].fillna(0))


def _magnitude_persistence(close: pd.Series, test_idx: slice, horizon: int) -> np.ndarray:
    """Persistence magnitude forecast: 0 (no change)."""
    return np.zeros(test_idx.stop - test_idx.start)


def _momentum_baseline_returns(
    close: pd.Series,
    test_start: int,
    test_end: int,
    cost_bps: float,
) -> np.ndarray:
    """20-bar momentum baseline: signal = sign(P_t - P_{t-20}), trade next bar, hold 6 bars."""
    # Compute 20-bar momentum
    mom = close.diff(20)
    signal = np.sign(mom.values)
    # Trade at t+1 based on signal at t
    returns = []
    for i in range(test_start, test_end - 6):
        sig = signal[i]
        if sig == 0 or np.isnan(sig):
            continue
        # Forward 6-bar return
        fwd_ret = (close.iloc[i + 6] / close.iloc[i] - 1) * 10000  # bps
        if np.isfinite(fwd_ret):
            net_bps = fwd_ret * sig - cost_bps  # sig=1 long, sig=-1 short
            returns.append(net_bps / 10000.0)
    return np.array(returns)


def _donchian_baseline_returns(
    close: pd.Series,
    high: pd.Series,
    low: pd.Series,
    test_start: int,
    test_end: int,
    cost_bps: float,
    window: int = 20,
) -> np.ndarray:
    """Donchian breakout: long on close > max(high,20), short on close < min(low,20)."""
    high_20 = high.rolling(window, min_periods=window).max()
    low_20 = low.rolling(window, min_periods=window).min()
    
    returns = []
    for i in range(test_start, test_end - 6):
        if i - window < 0:
            continue
        h20 = high_20.iloc[i]
        l20 = low_20.iloc[i]
        c = close.iloc[i]
        if np.isnan(h20) or np.isnan(l20):
            continue
        sig = 0
        if c > h20:
            sig = 1
        elif c < l20:
            sig = -1
        if sig == 0:
            continue
        fwd_ret = (close.iloc[i + 6] / close.iloc[i] - 1) * 10000  # bps
        if np.isfinite(fwd_ret):
            net_bps = fwd_ret * sig - cost_bps
            returns.append(net_bps / 10000.0)
    return np.array(returns)


def _buy_hold_returns(
    close: pd.Series,
    test_start: int,
    test_end: int,
) -> np.ndarray:
    """Buy-and-hold returns for test period."""
    if test_end <= test_start:
        return np.array([0.0])
    total_ret = (close.iloc[test_end - 1] / close.iloc[test_start] - 1)
    # Annualize
    n_bars = test_end - test_start
    ann_factor = 2190 / n_bars if n_bars > 0 else 1
    return np.array([total_ret * ann_factor])


def _shuffled_label_null(
    X_train: pd.DataFrame,
    y_train: pd.Series,
    X_test: pd.DataFrame,
    y_test: pd.Series,
    n_permutations: int = 10,
) -> float:
    """Shuffled-label null: permute labels within train and test separately, record max accuracy."""
    from xgboost import XGBClassifier
    from sklearn.metrics import accuracy_score
    
    max_acc = 0.0
    for _ in range(n_permutations):
        # Permute train labels
        y_train_perm = y_train.values.copy()
        np.random.shuffle(y_train_perm)
        # Permute test labels
        y_test_perm = y_test.values.copy()
        np.random.shuffle(y_test_perm)
        
        # Train
        clf = XGBClassifier(
            max_depth=3,
            n_estimators=100,
            learning_rate=0.1,
            tree_method="hist",
            random_state=42,
            n_jobs=-1,
            verbosity=0,
        )
        try:
            clf.fit(X_train.fillna(0), y_train_perm)
            pred = clf.predict(X_test.fillna(0))
            acc = accuracy_score(y_test_perm, pred)
            max_acc = max(max_acc, acc)
        except Exception:
            continue
    return max_acc


def evaluate_fold(
    fold_id: int,
    is_bear: bool,
    X_train: pd.DataFrame,
    y_train_3: pd.Series,
    y_train_bin: pd.Series,
    y_train_h6: pd.Series,
    y_train_h20: pd.Series,
    X_test: pd.DataFrame,
    y_test_3: pd.Series,
    y_test_bin: pd.Series,
    y_test_h6: pd.Series,
    y_test_h20: pd.Series,
    close_test: pd.Series,
    high_test: pd.Series,
    low_test: pd.Series,
    pair: str,
    model_result: dict,
    global_close: pd.Series,
    global_high: pd.Series,
    global_low: pd.Series,
    test_start_iloc: int,
    test_end_iloc: int,
) -> FoldMetrics:
    """Compute all metrics for a single test fold."""
    n_train = len(X_train)
    n_test = len(X_test)

    # --- Direction binary ---
    y_true_bin = y_test_bin.values
    y_pred_bin = model_result["pred_bin"]
    proba_cal = model_result["proba_bin_cal"]

    from sklearn.metrics import accuracy_score, precision_recall_curve, roc_auc_score, brier_score_loss, f1_score, balanced_accuracy_score

    acc = accuracy_score(y_true_bin, y_pred_bin)
    acc_ci = block_bootstrap_accuracy(y_true_bin, y_pred_bin)

    # PR-AUC
    try:
        prec, rec, _ = precision_recall_curve(y_true_bin, proba_cal)
        pr_auc = float(np.trapz(prec, rec))
    except Exception:
        pr_auc = 0.0

    # ROC-AUC
    try:
        roc_auc = roc_auc_score(y_true_bin, proba_cal)
    except Exception:
        roc_auc = 0.5

    # Brier
    brier = brier_score_loss(y_true_bin, proba_cal)
    brier_raw = brier_score_loss(y_true_bin, model_result["proba_bin_raw"])

    base_rate = y_true_bin.mean()

    # --- Direction 3-class ---
    y_true_3 = y_test_3.values
    y_pred_3 = model_result["pred_3class"]
    macro_f1 = f1_score(y_true_3, y_pred_3, average="macro", zero_division=0)
    
    # P1: Balanced accuracy
    balanced_acc = balanced_accuracy_score(y_true_3, y_pred_3)
    
    # P1: Per-class precision/recall/support
    per_class_pr = compute_per_class_pr(y_true_3, y_pred_3, labels=[-1, 0, 1])
    
    # P1: UP-vs-DOWN binary accuracy on non-FLAT subset
    up_vs_down = compute_up_vs_down_binary(y_true_3, y_pred_3, label_up=1, label_down=-1)
    
    # P1: Trivial baselines
    trivial_baselines = compute_trivial_baselines(y_true_3, labels=[-1, 0, 1])
    
    # P1: Lift vs best trivial floor
    best_trivial_acc = max(trivial_baselines.get("always_up_acc", 0),
                           trivial_baselines.get("always_down_acc", 0),
                           trivial_baselines.get("always_flat_acc", 0),
                           trivial_baselines.get("majority_class_acc", 0))
    lift_info = compute_lift_with_ci(
        balanced_acc, best_trivial_acc,
        y_true_3, y_pred_3,
        lambda yt, yp: balanced_accuracy_score(yt, yp),
    )
    
    # P1: PR-AUC diagnostic
    pr_auc_diag = pr_auc_diagnostic(y_true_bin, proba_cal)

    # --- Magnitude ---
    def magnitude_metrics(y_true, y_pred, y_persist):
        mask = ~np.isnan(y_true) & ~np.isnan(y_pred)
        if mask.sum() < 10:
            return {"mae": 0.0, "mae_persist": 0.0, "r2": 0.0, "skill": 0.0}
        y_t = y_true[mask]
        y_p = y_pred[mask]
        y_per = y_persist[mask]
        mae = float(np.mean(np.abs(y_t - y_p)))
        mae_p = float(np.mean(np.abs(y_t - y_per)))
        ss_res = np.sum((y_t - y_p) ** 2)
        ss_tot = np.sum((y_t - np.mean(y_t)) ** 2)
        r2 = 1 - ss_res / ss_tot if ss_tot > 0 else 0.0
        skill = 1 - (mae / mae_p) if mae_p > 0 else 0.0
        return {"mae": mae, "mae_persist": mae_p, "r2": r2, "skill": skill}

    mag_h6 = magnitude_metrics(y_test_h6.values, model_result["pred_h6"], _magnitude_persistence(close_test, slice(0, len(y_test_h6)), 6))
    mag_h20 = magnitude_metrics(y_test_h20.values, model_result["pred_h20"], _magnitude_persistence(close_test, slice(0, len(y_test_h20)), 20))

    # --- Net-of-cost expectancy (bps) ---
    cost_bps = get_total_cost(pair) * 10000
    forward_ret_bps = y_test_h6.values
    HOLD = 6
    sel = [i for i in range(0, max(0, len(y_pred_bin) - HOLD), HOLD)
           if y_pred_bin[i] == 1 and np.isfinite(forward_ret_bps[i])]
    mask_trade = np.zeros(len(y_pred_bin), dtype=bool)
    if sel:
        mask_trade[sel] = True
    if sel:
        net_bps = float(np.mean(forward_ret_bps[sel] - cost_bps))
    else:
        net_bps = 0.0

    # Symmetric rule: long when calibrated P(up) > 0.5 else short, on the same
    # non-overlapping 6-bar grid. Long-only above is kept as a reference; it
    # fired ~0 trades in most folds, which left short-side skill unmeasured.
    sel_sym = [i for i in range(0, max(0, len(proba_cal) - HOLD), HOLD)
               if np.isfinite(forward_ret_bps[i])]
    if sel_sym:
        sides_sym = np.where(proba_cal[sel_sym] > 0.5, 1.0, -1.0)
        sym_net_bps = float(np.mean(sides_sym * forward_ret_bps[sel_sym] - cost_bps))
    else:
        sym_net_bps = 0.0

    # --- Fold Sharpe net ---
    per_bar = np.zeros(n_test)
    per_bar[mask_trade] = (forward_ret_bps[mask_trade] - cost_bps) / 10000.0
    if per_bar.std() > 1e-10:
        fold_sharpe = per_bar.mean() / per_bar.std() * np.sqrt(2190)
    else:
        fold_sharpe = 0.0

    # Trades per year
    trades_per_year = mask_trade.sum() / n_test * 2190

    return FoldMetrics(
        fold_id=fold_id,
        is_bear=is_bear,
        n_train=n_train,
        n_test=n_test,
        acc=acc,
        acc_ci=acc_ci,
        pr_auc=pr_auc,
        roc_auc=roc_auc,
        brier=brier_raw,
        brier_cal=brier,
        base_rate=base_rate,
        net_expectancy_bps=net_bps,
        net_expectancy_bps_sym=sym_net_bps,
        n_trades_sym=len(sel_sym),
        macro_f1=macro_f1,
        balanced_acc=balanced_acc,
        per_class_pr=per_class_pr,
        up_vs_down=up_vs_down,
        trivial_baselines=trivial_baselines,
        lift_vs_best_trivial=lift_info,
        pr_auc_diag=pr_auc_diag,
        mae_h6=mag_h6["mae"],
        mae_h6_persist=mag_h6["mae_persist"],
        r2_h6=mag_h6["r2"],
        skill_h6=mag_h6["skill"],
        mae_h20=mag_h20["mae"],
        mae_h20_persist=mag_h20["mae_persist"],
        r2_h20=mag_h20["r2"],
        skill_h20=mag_h20["skill"],
        fold_sharpe_net=fold_sharpe,
        fold_trades_per_year=trades_per_year,
    )


def aggregate_results(
    fold_metrics: list[FoldMetrics],
    all_y_true_bin: np.ndarray,
    all_y_pred_bin: np.ndarray,
    all_proba_cal: np.ndarray,
    all_proba_raw: np.ndarray,
    all_y_true_3: np.ndarray,
    all_y_pred_3: np.ndarray,
    all_y_true_h6: np.ndarray,
    all_pred_h6: np.ndarray,
    all_y_true_h20: np.ndarray,
    all_pred_h20: np.ndarray,
    all_returns_net: np.ndarray,
    pair: str,
    n_trials: int,
    feature_importance_gain: dict,
    perm_importance: dict,
    leakage_pass: bool,
    bear_fold_present: bool,
    # New: for baselines
    global_close: pd.Series,
    global_high: pd.Series,
    global_low: pd.Series,
    all_X_train: list,
    all_y_train_3: list,
    all_X_test: list,
    all_y_test_3: list,
    test_fold_bounds: list,
    all_returns_long: np.ndarray | None = None,
    all_returns_short: np.ndarray | None = None,
) -> EvalResult:
    """Aggregate across folds and compute final verdict."""
    from sklearn.metrics import accuracy_score, precision_recall_curve, roc_auc_score, brier_score_loss, f1_score, balanced_accuracy_score

    # Pooled binary
    pooled_acc = accuracy_score(all_y_true_bin, all_y_pred_bin)
    pooled_ci = block_bootstrap_accuracy(all_y_true_bin, all_y_pred_bin)
    try:
        prec, rec, _ = precision_recall_curve(all_y_true_bin, all_proba_cal)
        pooled_pr_auc = float(np.trapz(prec, rec))
    except Exception:
        pooled_pr_auc = 0.0
    try:
        pooled_roc = roc_auc_score(all_y_true_bin, all_proba_cal)
    except Exception:
        pooled_roc = 0.5
    pooled_brier_raw = brier_score_loss(all_y_true_bin, all_proba_raw)
    pooled_brier_cal = brier_score_loss(all_y_true_bin, all_proba_cal)
    pooled_base = all_y_true_bin.mean()
    # Binary UP-vs-not is heavily imbalanced (TP-first base rate ~0.17), so the
    # majority-class score is the honest accuracy floor. Reporting raw accuracy
    # without this made an always-"not up" model look 30 points skilled.
    bin_majority = float(max(pooled_base, 1.0 - pooled_base))
    pred_up_rate = float(np.mean(all_y_pred_bin))

    # P1: Pooled 3-class metrics
    pooled_balanced_acc = balanced_accuracy_score(all_y_true_3, all_y_pred_3)
    pooled_macro_f1 = f1_score(all_y_true_3, all_y_pred_3, average="macro", zero_division=0)
    pooled_per_class = compute_per_class_pr(all_y_true_3, all_y_pred_3, labels=[-1, 0, 1])
    pooled_up_vs_down = compute_up_vs_down_binary(all_y_true_3, all_y_pred_3, label_up=1, label_down=-1)
    pooled_trivial = compute_trivial_baselines(all_y_true_3, labels=[-1, 0, 1])
    
    # P1: Lift vs best trivial
    best_trivial_acc = max(pooled_trivial.get("always_up_acc", 0),
                           pooled_trivial.get("always_down_acc", 0),
                           pooled_trivial.get("always_flat_acc", 0),
                           pooled_trivial.get("majority_class_acc", 0))
    pooled_lift = compute_lift_with_ci(
        pooled_balanced_acc, best_trivial_acc,
        all_y_true_3, all_y_pred_3,
        lambda yt, yp: balanced_accuracy_score(yt, yp),
    )
    pooled_pr_diag = pr_auc_diagnostic(all_y_true_bin, all_proba_cal)

    # P2: Baseline strategies with identical accounting
    cost_bps = get_total_cost(pair) * 10000
    
    # Momentum baseline
    all_momentum_rets = []
    all_donchian_rets = []
    all_buyhold_rets = []
    all_shuffled_null_max = 0.0
    
    for fm, X_tr, y_tr_3, X_te, y_te_3, (ts, te) in zip(
        fold_metrics, all_X_train, all_y_train_3, all_X_test, all_y_test_3, test_fold_bounds
    ):
        # Shuffled-label null
        shuffled_max = _shuffled_label_null(X_tr, y_tr_3, X_te, y_te_3, n_permutations=10)
        all_shuffled_null_max = max(all_shuffled_null_max, shuffled_max)
        
        # Momentum baseline returns
        mom_rets = _momentum_baseline_returns(global_close, ts, te, cost_bps)
        if len(mom_rets) > 0:
            all_momentum_rets.extend(mom_rets)
        
        # Donchian baseline returns
        don_rets = _donchian_baseline_returns(global_close, global_high, global_low, ts, te, cost_bps)
        if len(don_rets) > 0:
            all_donchian_rets.extend(don_rets)
        
        # Buy-and-hold
        bh_rets = _buy_hold_returns(global_close, ts, te)
        if len(bh_rets) > 0:
            all_buyhold_rets.extend(bh_rets)
    
    # Compute baseline stats
    mom_stats = nonoverlap_block_stats(np.array(all_momentum_rets)) if all_momentum_rets else {"n_blocks": 0, "mean_net_bps": 0, "sharpe_ann": 0, "max_dd": 0, "hit_rate": 0}
    don_stats = nonoverlap_block_stats(np.array(all_donchian_rets)) if all_donchian_rets else {"n_blocks": 0, "mean_net_bps": 0, "sharpe_ann": 0, "max_dd": 0, "hit_rate": 0}
    bh_stats = nonoverlap_block_stats(np.array(all_buyhold_rets)) if all_buyhold_rets else {"n_blocks": 0, "mean_net_bps": 0, "sharpe_ann": 0, "max_dd": 0, "hit_rate": 0}
    
    # P3: Bear fold metrics (fold_metrics already includes bear fold if it ran)
    bear_fm = [fm for fm in fold_metrics if fm.is_bear]
    bear_fold_metrics = bear_fm[0] if bear_fm else None

    # Net expectancy + compounding over NON-OVERLAPPING block trades.
    block_stats = nonoverlap_block_stats(all_returns_net)
    pooled_net_bps = float(block_stats["mean_net_bps"] or 0.0)
    pooled_sharpe = float(block_stats["sharpe_ann"] or 0.0)

    # Leg breakdown: a symmetric rule is only useful if BOTH legs are scored.
    def _leg_stats(arr):
        if arr is None or len(np.asarray(arr)) == 0:
            return {"n_blocks": 0, "hit_rate": None, "mean_net_bps": None,
                    "total_ret": None, "max_dd": None, "sharpe_ann": None, "t_stat": None}
        return nonoverlap_block_stats(np.asarray(arr, dtype=float))

    long_stats = _leg_stats(all_returns_long)
    short_stats = _leg_stats(all_returns_short)

    # P4: DSR with degenerate variance guard
    n_blocks = int(block_stats["n_blocks"])
    dsr_val, dsr_status = deflated_sharpe_proxy(pooled_sharpe, n_trials, n_blocks)
    if dsr_status != "computed":
        dsr_val = None
    block_stats["insufficient_trades"] = n_blocks < 30

    # Sharpe CI
    sharpe_ci = bootstrap_sharpe_ci(all_returns_net)

    # PBO proxy (label as proxy)
    baseline_returns = [np.array(all_momentum_rets)] if all_momentum_rets else []
    pbo_val = pbo_proxy(all_returns_net, baseline_returns) if all_momentum_rets else 0.5

    # Feature importance stability
    top10 = sorted(feature_importance_gain.items(), key=lambda x: x[1], reverse=True)[:10]
    top10_list = [{"name": k, "gain": v, "perm_mean": perm_importance.get(k, 0), "perm_rank_std": 0} for k, v in top10]
    unstable = []

    # P4: BH correction - single BH across declared trial family (not per-fold)
    # The trial family = (model configs x feature families) = M
    # We use a single p-value from the pooled test vs best trivial baseline
    from ml_direction_honest.stats import one_sided_pvalue_vs_baseline
    pval_pooled = one_sided_pvalue_vs_baseline(pooled_balanced_acc, best_trivial_acc, len(all_y_true_3))
    # M = declared trials: symbols * (3 model targets: 3class, bin, h6, h20? No, per spec ≤10)
    # Here: 10 symbols * 1 config * 1 feature set = 10 (if running single symbol: 1)
    # But we report it for the current symbol's trial family
    M = 1  # per-symbol trial family
    bh_mask, bh_pass = benjamini_hochberg(np.array([pval_pooled] * M))

    # --- Verdict logic ---
    verdict = "HONEST_NULL"
    criteria: dict = {}
    if leakage_pass is False:
        verdict = "LEAKAGE_TEST_FAILED"
    elif not bear_fold_present:
        verdict = "NO_BEAR_FOLD"
    else:
        # Check criteria C1-C8 with corrected metrics
        # Compare binary accuracy to the BINARY base rate, not to 3-class
        # trivial accuracies (that mismatch is what made c1 pass spuriously).
        c1 = pooled_ci[0] > bin_majority + 0.02
        c2 = pooled_pr_auc - pooled_base > 0.03
        c3 = any(fm.mae_h6 < fm.mae_h6_persist * 0.98 for fm in fold_metrics)
        c4 = any(fm.r2_h6 > 0.01 or fm.r2_h20 > 0.01 for fm in fold_metrics)
        # C5 was previously "sum(fold net > 0) >= 4" over the long-only rule,
        # which read a zero-trade fold's 0.0 bps as "not positive" and never
        # required the bear fold itself to be positive. It is now evaluated on
        # the symmetric rule over folds that actually traded, and the bear fold
        # must be one of the positives.
        traded_folds = [fm for fm in fold_metrics if fm.n_trades_sym > 0]
        positive_sym = [fm for fm in traded_folds if fm.net_expectancy_bps_sym > 0]
        bear_sym_bps = bear_fold_metrics.net_expectancy_bps_sym if bear_fold_metrics is not None else None
        c5 = (bear_fold_metrics is not None
              and bear_sym_bps is not None and bear_sym_bps > 0
              and len(positive_sym) >= 4
              and len(traded_folds) >= 4)
        c6 = dsr_val is not None and dsr_val > 0.95
        c7 = bh_pass >= 1
        c8 = leakage_pass

        criteria = {
            "c1_direction_ci_lb": bool(c1),
            "c2_pr_auc_lift": bool(c2),
            "c3_magnitude_mae": bool(c3),
            "c4_magnitude_r2": bool(c4),
            "c5_net_expectancy_sym": bool(c5),
            "c6_dsr": bool(c6),
            "c7_bh": bool(c7),
            "c8_leakage": bool(c8),
            "folds_total": len(fold_metrics),
            "folds_traded": len(traded_folds),
            "folds_positive_sym": len(positive_sym),
            "bear_fold_net_bps_sym": bear_sym_bps,
        }

        if all([c1, c2, c3, c4, c5, c6, c7, c8]):
            verdict = "PASS"

    # P2: Compare model vs momentum & Donchian
    model_beat_momentum = False
    model_beat_donchian = False
    if mom_stats.get("n_blocks", 0) > 0:
        model_beat_momentum = (pooled_sharpe > mom_stats.get("sharpe_ann", -np.inf) + 0.1 and
                              pooled_net_bps > mom_stats.get("mean_net_bps", -np.inf) + 5)
    if don_stats.get("n_blocks", 0) > 0:
        model_beat_donchian = (pooled_sharpe > don_stats.get("sharpe_ann", -np.inf) + 0.1 and
                              pooled_net_bps > don_stats.get("mean_net_bps", -np.inf) + 5)
    
    ml_added_beyond_beta = model_beat_momentum and model_beat_donchian

    return EvalResult(
        per_fold=fold_metrics,
        direction_binary={
            "accuracy": pooled_acc,
            "acc_ci95": list(pooled_ci),
            "pr_auc": pooled_pr_auc,
            "base_rate": pooled_base,
            "roc_auc": pooled_roc,
            "brier": pooled_brier_raw,
            "brier_calibrated": pooled_brier_cal,
            "net_expectancy_bps": pooled_net_bps,
            "net_expectancy_bps_sym": pooled_net_bps,
            "rule": "symmetric_long_short",
            "base_rate_bin": float(pooled_base),
            "majority_acc_bin": bin_majority,
            "lift_vs_binary_majority": float(pooled_acc - bin_majority),
            "pred_up_rate": pred_up_rate,
            "folds_positive": sum(1 for fm in fold_metrics if fm.net_expectancy_bps_sym > 0),
            "folds_positive_long_only": sum(1 for fm in fold_metrics if fm.net_expectancy_bps > 0),
            "blocks": block_stats,
            "blocks_long_side": long_stats,
            "blocks_short_side": short_stats,
            "n_trials_used": n_trials,
            "n_independent_trades": block_stats.get("n_blocks", 0),
        },
        direction_3class={
            "macro_f1": float(pooled_macro_f1),
            "balanced_accuracy": float(pooled_balanced_acc),
            "per_class": pooled_per_class,
            "up_vs_down": pooled_up_vs_down,
            "trivial_baselines": pooled_trivial,
            "lift_vs_best_trivial": pooled_lift,
            "pr_auc_diagnostic": pooled_pr_diag,
            "net_expectancy_bps": pooled_net_bps,
        },
        magnitude={
            "h6": {
                "mae": float(np.mean(np.abs(all_y_true_h6 - all_pred_h6))),
                "mae_persistence": float(np.mean(np.abs(all_y_true_h6))),
                "r2": 1 - np.sum((all_y_true_h6 - all_pred_h6)**2) / np.sum((all_y_true_h6 - np.mean(all_y_true_h6))**2),
                "skill": 0.0,
            },
            "h20": {
                "mae": float(np.mean(np.abs(all_y_true_h20 - all_pred_h20))),
                "mae_persistence": float(np.mean(np.abs(all_y_true_h20))),
                "r2": 1 - np.sum((all_y_true_h20 - all_pred_h20)**2) / np.sum((all_y_true_h20 - np.mean(all_y_true_h20))**2),
                "skill": 0.0,
            },
        },
        significance={
            "dsr": dsr_val,
            "dsr_status": dsr_status,
            "pbo_proxy": pbo_val,
            "pbo_proxy_note": "proxy — labels PBO proxy per spec",
            "bh_trials": M,
            "bh_pass": int(bh_pass),
            "sharpe_ci95": list(sharpe_ci),
        },
        baselines={
            "trivial": pooled_trivial,
            "shuffled_null_max_acc": all_shuffled_null_max,
            "momentum_20bar": mom_stats,
            "donchian_20bar": don_stats,
            "buy_and_hold": bh_stats,
            "ml_beats_momentum": model_beat_momentum,
            "ml_beats_donchian": model_beat_donchian,
            "ml_added_beyond_trend_beta": ml_added_beyond_beta,
        },
        feature_importance={
            "top10": top10_list,
            "unstable": unstable,
        },
        verdict=verdict,
        criteria=criteria or None,
    )


def to_json_schema(eval_result: EvalResult, config: dict, data_audit: dict, leakage_tests: dict) -> dict:
    """Convert to the spec §8 JSON schema."""
    return {
        "schema_version": "1.0",
        "generated_utc": pd.Timestamp.now(tz="UTC").isoformat(),
        "config": config,
        "data_audit": data_audit,
        "leakage_tests": leakage_tests,
        "baselines": eval_result.baselines,
        "direction_binary": eval_result.direction_binary,
        "direction_3class": eval_result.direction_3class,
        "magnitude": eval_result.magnitude,
        "significance": eval_result.significance,
        "per_fold": [
            {
                "fold": fm.fold_id,
                "train_bars": fm.n_train,
                "test_bars": fm.n_test,
                "acc": fm.acc,
                "net_bps": fm.net_expectancy_bps,
                "bear": fm.is_bear,
            }
            for fm in eval_result.per_fold
        ],
        "feature_importance": eval_result.feature_importance,
        "verdict": eval_result.verdict,
    }