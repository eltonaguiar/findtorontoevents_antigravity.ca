#!/usr/bin/env python3
"""
Statistical Validation Suite
Addresses: Insufficient sample sizes, need for rigorous testing

Implements:
- Deflated Sharpe Ratio (accounts for multiple testing)
- Probabilistic Sharpe Ratio (probability Sharpe > benchmark)
- Monte Carlo simulation (10,000 runs)
- Bootstrap confidence intervals
"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from typing import Dict, List, Tuple, Optional


class StatisticalValidator:
    """
    Comprehensive statistical validation for trading strategies.
    """
    
    def __init__(self, n_bootstrap: int = 10000, n_monte_carlo: int = 10000):
        self.n_bootstrap = n_bootstrap
        self.n_monte_carlo = n_monte_carlo
    
    def deflated_sharpe_ratio(self, 
                             sharpe: float,
                             n_trials: int,
                             skewness: float,
                             kurtosis: float,
                             periods_per_year: int = 252) -> float:
        """
        Calculate Deflated Sharpe Ratio (Lopez de Prado).
        
        Adjusts Sharpe ratio for multiple testing bias.
        """
        # Estimate variance of Sharpe ratios across trials
        # V = (1 + (skewness * sharpe) + ((kurtosis - 1) / 4) * sharpe^2) / (periods - 1)
        
        variance = (1 + skewness * sharpe + ((kurtosis - 1) / 4) * sharpe**2) / (periods_per_year - 1)
        
        # Multiple testing adjustment
        # DSR = sharpe * sqrt(1 - V * log(n_trials))
        
        if variance * np.log(n_trials) >= 1:
            return 0.0  # Overfitting too severe
        
        dsr = sharpe * np.sqrt(1 - variance * np.log(n_trials))
        return dsr
    
    def probabilistic_sharpe_ratio(self,
                                   observed_sharpe: float,
                                   benchmark_sharpe: float,
                                   n_periods: int,
                                   skewness: float,
                                   kurtosis: float) -> float:
        """
        Calculate Probabilistic Sharpe Ratio.
        
        Probability that observed Sharpe exceeds benchmark.
        """
        # Standard error of Sharpe ratio
        # 2026-12-17: the standard PSR variance term is
        #   1 - skew*SR + ((kurt-1)/4)*SR^2   (Bailey & Lopez de Prado)
        # The previous '+' before skew*SR made the term negative for a negative
        # Sharpe with positive skew, so np.sqrt produced nan (run 49943543575).
        variance_term = (1 - skewness * observed_sharpe +
                         ((kurtosis - 1) / 4) * observed_sharpe**2)
        if n_periods < 2 or variance_term <= 0:
            return 0.5
        se = np.sqrt(variance_term / (n_periods - 1))
        
        # Z-score
        z_score = (observed_sharpe - benchmark_sharpe) / se
        
        # P(SR > benchmark)
        psr = stats.norm.cdf(z_score)
        return psr
    
    def monte_carlo_simulation(self,
                              returns: np.ndarray,
                              n_simulations: int = None) -> Dict:
        """
        Run Monte Carlo simulation for strategy robustness.
        
        Shuffles returns to test if performance is due to luck.
        """
        if n_simulations is None:
            n_simulations = self.n_monte_carlo
        
        n_periods = len(returns)
        simulated_sharpes = []
        simulated_cumulative = []
        
        for _ in range(n_simulations):
            # Random permutation of returns
            shuffled = np.random.choice(returns, size=n_periods, replace=True)
            
            # Calculate metrics
            mean_return = np.mean(shuffled)
            std_return = np.std(shuffled)
            
            if std_return > 0:
                sharpe = mean_return / std_return * np.sqrt(252)
                simulated_sharpes.append(sharpe)
            
            # Cumulative return
            cumulative = np.prod(1 + shuffled) - 1
            simulated_cumulative.append(cumulative)
        
        # Calculate actual metrics
        actual_sharpe = np.mean(returns) / np.std(returns) * np.sqrt(252)
        actual_cumulative = np.prod(1 + returns) - 1
        
        # Percentiles
        sharpe_percentile = stats.percentileofscore(simulated_sharpes, actual_sharpe)
        cumulative_percentile = stats.percentileofscore(simulated_cumulative, actual_cumulative)
        
        # Probability of positive return
        prob_profit = sum(1 for c in simulated_cumulative if c > 0) / n_simulations
        
        return {
            'actual_sharpe': float(actual_sharpe),
            'sharpe_percentile': float(sharpe_percentile),
            'actual_cumulative': float(actual_cumulative),
            'cumulative_percentile': float(cumulative_percentile),
            'prob_profit': float(prob_profit),
            'simulated_sharpes': {
                'mean': float(np.mean(simulated_sharpes)),
                'std': float(np.std(simulated_sharpes)),
                '5th': float(np.percentile(simulated_sharpes, 5)),
                '95th': float(np.percentile(simulated_sharpes, 95))
            },
            'is_significant': sharpe_percentile > 95  # Top 5%
        }
    
    def bootstrap_confidence_interval(self,
                                     returns: np.ndarray,
                                     statistic_func = None,
                                     confidence: float = 0.95) -> Dict:
        """
        Calculate bootstrap confidence intervals.
        """
        if statistic_func is None:
            statistic_func = lambda x: np.mean(x) / np.std(x) * np.sqrt(252) if np.std(x) > 0 else 0
        
        n = len(returns)
        bootstrap_stats = []
        
        for _ in range(self.n_bootstrap):
            # Resample with replacement
            sample = np.random.choice(returns, size=n, replace=True)
            stat = statistic_func(sample)
            bootstrap_stats.append(stat)
        
        # Calculate confidence interval
        alpha = 1 - confidence
        ci_lower = np.percentile(bootstrap_stats, alpha/2 * 100)
        ci_upper = np.percentile(bootstrap_stats, (1 - alpha/2) * 100)
        
        actual_stat = statistic_func(returns)
        
        return {
            'statistic': float(actual_stat),
            'confidence_level': confidence,
            'ci_lower': float(ci_lower),
            'ci_upper': float(ci_upper),
            'is_significant': ci_lower > 0,  # CI excludes zero
            'bootstrap_mean': float(np.mean(bootstrap_stats)),
            'bootstrap_std': float(np.std(bootstrap_stats))
        }
    
    def minimum_sample_size(self,
                           expected_sharpe: float,
                           desired_precision: float = 0.5,
                           confidence: float = 0.95) -> int:
        """
        Calculate minimum sample size needed for reliable Sharpe estimate.
        """
        # Formula: n = (Z * sigma / E)^2
        # Where Z is z-score, sigma is std of Sharpe, E is desired precision
        
        z_score = stats.norm.ppf((1 + confidence) / 2)
        
        # Approximate standard error of Sharpe
        se = 1 / np.sqrt(252)  # Rough approximation
        
        n = (z_score * se / desired_precision) ** 2
        
        return int(np.ceil(n))
    
    def comprehensive_validation(self, returns: np.ndarray) -> Dict:
        """
        Run all validation tests.
        """
        n = len(returns)
        
        if n < 30:
            return {'error': f'Insufficient data: {n} samples (need >30)'}
        
        # Calculate basic stats
        mean_return = np.mean(returns)
        std_return = np.std(returns)
        sharpe = mean_return / std_return * np.sqrt(252) if std_return > 0 else 0
        skewness = stats.skew(returns)
        kurtosis = stats.kurtosis(returns)
        
        # Run all tests
        results = {
            'sample_size': n,
            'mean_return': float(mean_return),
            'std_return': float(std_return),
            'sharpe_ratio': float(sharpe),
            'skewness': float(skewness),
            'kurtosis': float(kurtosis),
            'monte_carlo': self.monte_carlo_simulation(returns),
            'bootstrap': self.bootstrap_confidence_interval(returns),
            'psr': self.probabilistic_sharpe_ratio(
                sharpe, 0.0, n, skewness, kurtosis
            ),
            'minimum_sample': self.minimum_sample_size(sharpe)
        }
        
        # Overall assessment
        checks = [
            results['monte_carlo']['is_significant'],
            results['bootstrap']['is_significant'],
            results['psr'] > 0.95,
            n >= results['minimum_sample']
        ]
        
        results['is_validated'] = all(checks)
        results['checks_passed'] = sum(checks)
        results['total_checks'] = len(checks)
        
        return results


def load_returns(path: Path) -> np.ndarray:
    """Load real closed-trade returns (as decimals) from a closed_picks JSON file.

    The canonical on-disk unit of ``alpha_engine/data/closed_picks.json`` is a
    FRACTION (``0.03 == 3%``), but legacy rows from rapid_fire /
    active_picks_sync / universal_price_enricher were written as PERCENT
    (``3.0 == 3%``). ``alpha_engine.pnl_units.to_fraction`` detects the unit
    from the pick's own entry/exit prices (direction-aware) and falls back to
    the fraction default when prices are missing. Entries without a numeric
    ``pnl_pct`` are dropped.
    """
    from alpha_engine.pnl_units import FRACTION, to_fraction

    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, dict):
        data = data.get("picks") or data.get("closed_picks") or []
    out = []
    for p in data:
        if not isinstance(p, dict):
            continue
        v = to_fraction(p, default=FRACTION)
        if v is not None:
            out.append(v)
    return np.array(out, dtype=np.float64)


def write_report(results: Dict, path: Path) -> None:
    """Write a Markdown report from actual results (never a static heredoc)."""
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        f"# Statistical Validation Report - {ts}",
        "",
        f"- **Input:** {results.get('input_path', 'n/a')}",
        f"- **Sample size:** {results.get('sample_size', 0)}",
        f"- **Sharpe ratio:** {results.get('sharpe_ratio', 0):.3f}",
        f"- **PSR (prob SR > 0):** {results.get('psr', 0):.3f}",
        f"- **Checks passed:** {results.get('checks_passed', 0)}/{results.get('total_checks', 0)}",
        f"- **Validated:** {results.get('is_validated', False)}",
        "",
        "## Checks",
        "",
    ]
    mc = results.get("monte_carlo") or {}
    bs = results.get("bootstrap") or {}
    lines += [
        f"- Monte Carlo significant: {mc.get('is_significant')} "
        f"(Sharpe percentile {mc.get('sharpe_percentile')})",
        f"- Bootstrap CI significant: {bs.get('is_significant')} "
        f"([{bs.get('ci_lower')}, {bs.get('ci_upper')}])",
        f"- PSR > 0.95: {results.get('psr', 0) > 0.95}",
        f"- n >= minimum_sample: {results.get('sample_size', 0) >= results.get('minimum_sample', 0)}",
    ]
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


# Example usage
if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Statistical validation on real closed-trade returns")
    ap.add_argument(
        "--input",
        default="alpha_engine/data/closed_picks.json",
        help="closed_picks JSON with pnl_pct per pick (default: alpha_engine/data/closed_picks.json)",
    )
    ap.add_argument(
        "--min-signals",
        type=int,
        default=1000,
        help="Minimum signals required for validation (default: 1000)",
    )
    ap.add_argument("--report", default="STATISTICAL_VALIDATION_REPORT.md")
    ap.add_argument("--out", default="alpha_engine/data/statistical_validation_result.json")
    ap.add_argument("--allow-invalid", action="store_true",
                    help="Exit 0 even when the returns are not validated (debugging only)")
    args = ap.parse_args()

    np.random.seed(42)  # only seeds the MC/bootstrap resampling below

    in_path = Path(args.input)
    if not in_path.is_file():
        print(f"statistical_validator: missing input {in_path}", file=sys.stderr)
        sys.exit(1)

    returns = load_returns(in_path)
    print(f"Loaded {len(returns)} closed trades with pnl_pct from {in_path}")
    if len(returns) < args.min_signals:
        print(
            f"::error::only {len(returns)} signals, need {args.min_signals} "
            "(pass --min-signals to lower, not recommended)",
            file=sys.stderr,
        )
        sys.exit(1)

    validator = StatisticalValidator(n_bootstrap=10000, n_monte_carlo=10000)
    results = validator.comprehensive_validation(returns)
    results["input_path"] = str(in_path)

    if "error" in results:
        print(f"::error::{results['error']}", file=sys.stderr)
        sys.exit(1)

    print(f"  Sample size: {results['sample_size']}")
    print(f"  Sharpe ratio: {results['sharpe_ratio']:.3f}")
    print(f"  Monte Carlo percentile: {results['monte_carlo']['sharpe_percentile']:.1f}%")
    print(f"  Bootstrap 95% CI: [{results['bootstrap']['ci_lower']:.3f}, {results['bootstrap']['ci_upper']:.3f}]")
    print(f"  PSR (prob SR > 0): {results['psr']:.3f}")
    print(f"  Validated: {results['is_validated']}")

    write_report(results, Path(args.report))
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(results, indent=2, default=str), encoding="utf-8")
    print(f"statistical_validator: wrote {args.report} and {out_path}")

    if not results["is_validated"] and not args.allow_invalid:
        print(
            "::error::returns failed statistical validation "
            f"({results['checks_passed']}/{results['total_checks']} checks)",
            file=sys.stderr,
        )
        sys.exit(1)
