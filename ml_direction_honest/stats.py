"""
Statistical helpers: block-bootstrap accuracy CI, BH correction, bootstrap Sharpe CI.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as sp_stats


def block_bootstrap_accuracy(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    block_size: int = 24,
    n_boot: int = 2000,
    confidence: float = 0.95,
) -> tuple[float, float]:
    """Block bootstrap CI for accuracy.

    Resamples contiguous blocks of `block_size` (≈4 days at 4h) with replacement.
    Returns (ci_lower, ci_upper).
    """
    n = len(y_true)
    if n < block_size * 2:
        return (0.0, 0.0)

    n_blocks = n // block_size
    if n_blocks < 2:
        return (0.0, 0.0)

    accuracies = []
    for _ in range(n_boot):
        block_idx = np.random.randint(0, n_blocks, size=n_blocks)
        idx = []
        for b in block_idx:
            start = b * block_size
            end = min(start + block_size, n)
            idx.extend(range(start, end))
        idx = np.array(idx[:n])
        acc = (y_true[idx] == y_pred[idx]).mean()
        accuracies.append(acc)

    alpha = (1 - confidence) / 2
    lo = float(np.percentile(accuracies, 100 * alpha))
    hi = float(np.percentile(accuracies, 100 * (1 - alpha)))
    return (lo, hi)


def block_bootstrap_metric(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    metric_fn,
    block_size: int = 24,
    n_boot: int = 2000,
    confidence: float = 0.95,
) -> tuple[float, float]:
    """Block bootstrap CI for any scalar metric function.

    Resamples contiguous blocks of `block_size` with replacement.
    Returns (ci_lower, ci_upper).
    """
    n = len(y_true)
    if n < block_size * 2:
        return (0.0, 0.0)

    n_blocks = n // block_size
    if n_blocks < 2:
        return (0.0, 0.0)

    metrics = []
    for _ in range(n_boot):
        block_idx = np.random.randint(0, n_blocks, size=n_blocks)
        idx = []
        for b in block_idx:
            start = b * block_size
            end = min(start + block_size, n)
            idx.extend(range(start, end))
        idx = np.array(idx[:n])
        m = metric_fn(y_true[idx], y_pred[idx])
        metrics.append(m)

    alpha = (1 - confidence) / 2
    lo = float(np.percentile(metrics, 100 * alpha))
    hi = float(np.percentile(metrics, 100 * (1 - alpha)))
    return (lo, hi)


def bootstrap_sharpe_ci(
    pnls: np.ndarray,
    n_boot: int = 5000,
    confidence: float = 0.95,
    bars_per_year: int = 2190,
) -> tuple[float, float]:
    """Bootstrap CI for annualized Sharpe ratio.

    Reuses the pattern from alpha_engine.walkforward_validator.
    """
    if len(pnls) < 10:
        return (0.0, 0.0)

    sharpes = []
    for _ in range(n_boot):
        sample = np.random.choice(pnls, size=len(pnls), replace=True)
        if sample.std() > 1e-10:
            sr = sample.mean() / sample.std() * np.sqrt(bars_per_year)
            sharpes.append(sr)

    if not sharpes:
        return (0.0, 0.0)

    alpha = (1 - confidence) / 2
    lo = float(np.percentile(sharpes, 100 * alpha))
    hi = float(np.percentile(sharpes, 100 * (1 - alpha)))
    return (lo, hi)


def benjamini_hochberg(p_values: np.ndarray, q: float = 0.05) -> tuple[np.ndarray, int]:
    """Benjamini-Hochberg FDR correction.

    Returns (rejected_mask, n_rejected).
    """
    m = len(p_values)
    if m == 0:
        return (np.array([], dtype=bool), 0)

    sorted_idx = np.argsort(p_values)
    sorted_p = p_values[sorted_idx]
    thresholds = (np.arange(1, m + 1) / m) * q
    rejected = sorted_p <= thresholds
    n_rej = int(rejected.sum())

    # Map back to original order
    mask = np.zeros(m, dtype=bool)
    mask[sorted_idx] = rejected
    return (mask, n_rej)


def one_sided_pvalue_vs_baseline(acc: float, baseline_acc: float, n: int) -> float:
    """Binomial test: P(acc >= observed | baseline_acc)."""
    if n <= 0:
        return 1.0
    # Use normal approximation for speed
    p = baseline_acc
    se = np.sqrt(p * (1 - p) / n)
    if se == 0:
        return 1.0 if acc <= p else 0.0
    z = (acc - p) / se
    return float(1 - sp_stats.norm.cdf(z))


def nonoverlap_block_stats(
    net_returns,
    block_bars: int = 6,
    bars_per_year: int = 365 * 6,
) -> dict:
    """Stats over NON-overlapping block trades.

    Each element of ``net_returns`` is one complete trade (enter at t, exit at
    t + block_bars), so observations are independent. Equity is compounded once,
    in trade order, with no overlapping exposure and no leverage.
    """
    r = np.asarray(net_returns, dtype=float)
    r = r[np.isfinite(r)]
    out = {"n_blocks": int(len(r))}
    if len(r) < 2:
        out.update({"hit_rate": None, "mean_net_bps": None, "total_ret": None,
                    "max_dd": None, "sharpe_ann": None, "t_stat": None})
        return out
    eq = np.cumprod(1.0 + r)
    peak = np.maximum.accumulate(eq)
    dd = eq / peak - 1.0
    sd = float(r.std(ddof=1))
    se = sd / np.sqrt(len(r))
    out.update({
        "hit_rate": float((r > 0).mean()),
        "mean_net_bps": float(r.mean() * 1e4),
        "total_ret": float(eq[-1] - 1.0),
        "max_dd": float(dd.min()),
        "sharpe_ann": float(r.mean() / sd * np.sqrt(bars_per_year / block_bars)) if sd > 0 else 0.0,
        "t_stat": float(r.mean() / se) if se > 0 else 0.0,
    })
    return out


def deflated_sharpe_proxy(
    observed_sharpe: float,
    n_trials: int,
    n_obs: int,
    skew: float = 0.0,
    kurtosis: float = 3.0,
) -> tuple[float, str]:
    """Wrapper around crypto_ml_edge.validation.deflated_sharpe_ratio.

    Returns (dsr_value, status_string) where status_string is:
    - "computed" if valid
    - "insufficient_obs" if n_obs < 2
    - "degenerate_variance" if variance is zero/near-zero or NaN
    """
    if n_obs < 2:
        return (0.0, "insufficient_obs")
    if not np.isfinite(observed_sharpe):
        return (0.0, "degenerate_variance")
    from crypto_ml_edge.validation import deflated_sharpe_ratio
    try:
        dsr = deflated_sharpe_ratio(observed_sharpe, n_trials, n_obs, skew, kurtosis)
        if not np.isfinite(dsr):
            return (0.0, "degenerate_variance")
        return (float(dsr), "computed")
    except Exception:
        return (0.0, "degenerate_variance")


def compute_balanced_accuracy(y_true: np.ndarray, y_pred: np.ndarray, labels: list) -> float:
    """Balanced accuracy for multi-class (avg recall per class)."""
    from sklearn.metrics import balanced_accuracy_score
    return float(balanced_accuracy_score(y_true, y_pred))


def compute_macro_f1(y_true: np.ndarray, y_pred: np.ndarray, labels: list) -> float:
    """Macro F1 for multi-class."""
    from sklearn.metrics import f1_score
    return float(f1_score(y_true, y_pred, average="macro", zero_division=0, labels=labels))


def compute_per_class_pr(y_true: np.ndarray, y_pred: np.ndarray, labels: list) -> dict:
    """Per-class precision, recall, support."""
    from sklearn.metrics import precision_recall_fscore_support
    prec, rec, f1, support = precision_recall_fscore_support(y_true, y_pred, labels=labels, zero_division=0)
    return {
        str(labels[i]): {"precision": float(prec[i]), "recall": float(rec[i]), "support": int(support[i])}
        for i in range(len(labels))
    }


def compute_up_vs_down_binary(y_true: np.ndarray, y_pred: np.ndarray, label_up: int = 1, label_down: int = -1) -> dict:
    """Binary UP-vs-DOWN accuracy on non-FLAT subset."""
    mask = (y_true == label_up) | (y_true == label_down)
    if mask.sum() == 0:
        return {"accuracy": None, "base_rate": None, "n_samples": 0}
    y_true_sub = y_true[mask]
    y_pred_sub = y_pred[mask]
    acc = (y_true_sub == y_pred_sub).mean()
    base_rate = (y_true_sub == label_up).mean()
    return {"accuracy": float(acc), "base_rate": float(base_rate), "n_samples": int(mask.sum())}


def compute_trivial_baselines(y_true: np.ndarray, labels: list) -> dict:
    """Compute trivial baseline accuracies: always-UP, always-DOWN, always-FLAT, majority-class."""
    n = len(y_true)
    if n == 0:
        return {}
    class_counts = {l: int((y_true == l).sum()) for l in labels}
    majority = max(class_counts, key=class_counts.get)
    return {
        "always_up_acc": float((y_true == 1).mean()) if 1 in labels else 0.0,
        "always_down_acc": float((y_true == -1).mean()) if -1 in labels else 0.0,
        "always_flat_acc": float((y_true == 0).mean()) if 0 in labels else 0.0,
        "majority_class_acc": float(class_counts[majority] / n),
        "majority_class_label": majority,
        "class_balance": {str(k): float(v / n) for k, v in class_counts.items()},
    }


def compute_lift_with_ci(
    model_metric: float,
    baseline_metric: float,
    y_true: np.ndarray,
    y_pred: np.ndarray,
    metric_fn,
    block_size: int = 24,
    n_boot: int = 2000,
    confidence: float = 0.95,
) -> dict:
    """Compute lift = model - baseline with block-bootstrap CI."""
    # Bootstrap the lift directly
    n = len(y_true)
    if n < block_size * 2:
        return {"lift": model_metric - baseline_metric, "ci95": [0.0, 0.0]}
    n_blocks = n // block_size
    if n_blocks < 2:
        return {"lift": model_metric - baseline_metric, "ci95": [0.0, 0.0]}
    
    lifts = []
    for _ in range(n_boot):
        block_idx = np.random.randint(0, n_blocks, size=n_blocks)
        idx = []
        for b in block_idx:
            start = b * block_size
            end = min(start + block_size, n)
            idx.extend(range(start, end))
        idx = np.array(idx[:n])
        m_model = metric_fn(y_true[idx], y_pred[idx])
        lifts.append(m_model - baseline_metric)
    
    alpha = (1 - confidence) / 2
    lo = float(np.percentile(lifts, 100 * alpha))
    hi = float(np.percentile(lifts, 100 * (1 - alpha)))
    return {"lift": model_metric - baseline_metric, "ci95": [lo, hi]}


def pr_auc_diagnostic(y_true: np.ndarray, proba: np.ndarray) -> dict:
    """Diagnostic for PR-AUC=0: print prob distribution and ROC-AUC."""
    from sklearn.metrics import roc_auc_score, precision_recall_curve
    out = {
        "proba_min": float(np.nanmin(proba)) if len(proba) > 0 else None,
        "proba_median": float(np.nanmedian(proba)) if len(proba) > 0 else None,
        "proba_max": float(np.nanmax(proba)) if len(proba) > 0 else None,
        "proba_std": float(np.nanstd(proba)) if len(proba) > 0 else None,
        "roc_auc": None,
    }
    try:
        out["roc_auc"] = float(roc_auc_score(y_true, proba))
    except Exception:
        out["roc_auc"] = 0.5
    try:
        prec, rec, _ = precision_recall_curve(y_true, proba)
        out["pr_auc"] = float(np.trapz(prec, rec))
    except Exception:
        out["pr_auc"] = 0.0
    return out