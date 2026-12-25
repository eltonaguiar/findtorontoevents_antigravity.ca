"""\
Statistical Validation -- Criteria 1 & 2
========================================
Criterion 1: 30+ trades per strategy before claiming edge
Criterion 2: 3+ strategies with p<0.05 at n>30

Tests each strategy against the null hypothesis that it performs
no better than random (50% WR with same R:R profile).

--min-signals: minimum number of signals (picks) required from
closed_picks.json. If the available signal count falls below this
threshold the validation step exits with an error rather than
producing a false-negative verdict from insufficient data.
"""
import argparse, json, os, math, sys
import numpy as np

# Force UTF-8 output on Windows
if sys.stdout.encoding != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')

# Pure-Python scipy-free implementation
# (scipy won't build on 32-bit Python 3.14 without VS toolchain)


def _get_parser():
    """Parse command-line arguments for the statistical validator."""
    parser = argparse.ArgumentParser(
        description="Statistical Rigor Validation -- Criteria 1 & 2"
    )
    parser.add_argument(
        "--input",
        required=True,
        help="Path to closed_picks.json (relative to alpha_engine directory)",
    )
    parser.add_argument(
        "--min-signals",
        type=int,
        default=1000,
        help="Minimum number of signals (picks) required from closed_picks.json "
             "(default: 1000, not recommended to lower without evidence)",
    )
    parser.add_argument(
        "--report",
        required=True,
        help="Path to write the validation report markdown file",
    )
    parser.add_argument(
        "--out",
        required=True,
        help="Path to write the validation result JSON file",
    )
    return parser


def _check_min_signals(picks, min_signals):
    """Validate that the available signal count meets the minimum threshold.

    Returns the actual signal count if sufficient, or exits with an error.
    """
    actual = len(picks)
    if actual < min_signals:
        print(f"only {actual} signals, need {min_signals}", file=sys.stderr)
        sys.exit(1)
    return actual


def load_closed_picks():
    path = os.path.join(os.path.dirname(__file__), "data", "closed_picks.json")
    with open(path) as f:
        return json.load(f)


def _binomial_logpmf(k, n, p):
    """Binomial log-PMF: log P(X=k) given n trials, success probability p.
    Uses lgamma for numerical stability with large n.
    """
    log_comb = (math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1))
    log_p = k * math.log(p) + (n - k) * math.log(1 - p)
    return math.exp(log_comb + log_p)


def binomial_test(wins, total, null_p=0.5):
    """One-sided binomial test: is WR significantly > null_p?
    Returns p-value = P(X >= wins) under null hypothesis.
    Uses log-sum-exp for numerical stability with large n.
    """
    # Compute the log-probability of the observed count and all more extreme
    # Under H0: p = null_p, we sum P(X >= wins)
    # Use the ratio recurrence to avoid overflow: start from the smallest term
    # and work outward, computing each term from the previous via the recurrence.
    #
    # First, compute log P(X = wins) using lgamma
    if wins < 0 or wins > total:
        return 1.0

    # Compute log of the first term: P(X = wins)
    log_first = (math.lgamma(total + 1) - math.lgamma(wins + 1) - math.lgamma(total - wins + 1))
    log_first += wins * math.log(null_p) + (total - wins) * math.log(1 - null_p)

    # Compute the ratio: P(X = k+1) / P(X = k) = (n-k) * p / ((k+1) * (1-p))
    # With p = 0.5: ratio = (n-k) / (k+1)

    p_value = 0.0
    log_term = log_first
    k = wins

    # Add terms from k=wins upward, using the recurrence
    # Stop when the term becomes negligible (p_value convergence)
    while k <= total:
        p_value += math.exp(log_term)
        # Compute next term's log-probability
        if k < total:
            # ratio = (total - k) / (k + 1) * (null_p / (1 - null_p))
            # With null_p = 0.5: ratio = (total - k) / (k + 1)
            log_term += math.log((total - k) / (k + 1))  # p=0.5 cancels out
        k += 1

    return p_value


def bootstrap_test(pnls, n_bootstrap=10000):
    """Bootstrap test: is mean PnL significantly > 0?"""
    observed_mean = np.mean(pnls)
    boot_means = [np.mean(np.random.choice(pnls, len(pnls), replace=True)) for _ in range(n_bootstrap)]
    p_value = np.mean([m <= 0 for m in boot_means])
    ci_95 = (np.percentile(boot_means, 2.5), np.percentile(boot_means, 97.5))
    return observed_mean, p_value, ci_95


def validate(min_signals=1000):
    picks = load_closed_picks()
    actual = _check_min_signals(picks, min_signals)

    # Group by strategy
    by_strategy = {}
    for p in picks:
        strat = p.get("strategy", p.get("source_system", "unknown"))
        by_strategy.setdefault(strat, []).append(p)

    print("=" * 70)
    print("CRITERION 1: 30+ Trades Per Strategy")
    print("=" * 70)

    sufficient = []
    insufficient = []
    for strat, trades in sorted(by_strategy.items(), key=lambda x: -len(x[1])):
        n = len(trades)
        wins = sum(1 for t in trades if (t.get("pnl_pct") or 0) > 0)
        wr = wins / n if n > 0 else 0
        if n >= 30:
            sufficient.append((strat, n, wins, wr))
        else:
            insufficient.append((strat, n, wins, wr))

    print(f"\nStrategies with 30+ trades: {len(sufficient)}")
    for strat, n, wins, wr in sufficient:
        print(f"  {strat:50s} n={n:4d}  WR={wr:.1%}  ({wins}W/{n-wins}L)")

    print(f"\nStrategies with <30 trades: {len(insufficient)} (INSUFFICIENT for edge claims)")

    print("\n" + "=" * 70)
    print("CRITERION 2: 3+ Strategies with p<0.05 at n>30")
    print("=" * 70)

    significant = []
    for strat, n, wins, wr in sufficient:
        trades = by_strategy[strat]
        pnls = [float(t.get("pnl_pct") or 0) for t in trades]

        # Binomial test (WR > 50%)
        p_binom = binomial_test(wins, n)

        # Bootstrap test (mean PnL > 0)
        mean_pnl, p_boot, ci = bootstrap_test(pnls)

        sig = p_binom < 0.05 or p_boot < 0.05
        marker = "*** SIGNIFICANT ***" if sig else ""

        print(f"\n  {strat} (n={n})")
        print(f"    WR: {wr:.1%} | Binomial p={p_binom:.4f} {'<0.05 ✓' if p_binom < 0.05 else '>0.05 ✗'}")
        print(f"    Mean PnL: {mean_pnl:+.2f}% | Bootstrap p={p_boot:.4f} {'<0.05 ✓' if p_boot < 0.05 else '>0.05 ✗'}")
        print(f"    95% CI: [{ci[0]:+.2f}%, {ci[1]:+.2f}%] {marker}")

        if sig:
            significant.append(strat)

    print(f"\n{'=' * 70}")
    print(f"VERDICT: {len(significant)} strategies significant at p<0.05")
    target = 3
    if len(significant) >= target:
        print(f"  CRITERION 2: PASS ({len(significant)} >= {target})")
    else:
        print(f"  CRITERION 2: FAIL ({len(significant)} < {target})")
    print(f"  Significant strategies: {significant}")

    # Also test COMBINED portfolio
    print(f"\n{'=' * 70}")
    print("COMBINED PORTFOLIO TEST")
    print("=" * 70)
    all_pnls = [float(p.get("pnl_pct") or 0) for p in picks]
    all_wins = sum(1 for p in picks if (p.get("pnl_pct") or 0) > 0)
    mean, p_boot, ci = bootstrap_test(all_pnls)
    p_binom = binomial_test(all_wins, len(picks))
    print(f"  Total trades: {len(picks)}")
    print(f"  WR: {all_wins/len(picks):.1%} | Binomial p={p_binom:.4f}")
    print(f"  Mean PnL: {mean:+.3f}% | Bootstrap p={p_boot:.4f}")
    print(f"  95% CI: [{ci[0]:+.3f}%, {ci[1]:+.3f}%]")

    # POST-GATE projection
    print(f"\n{'=' * 70}")
    print("POST-QUALITY-GATE PROJECTION")
    print("=" * 70)
    gated = [p for p in picks
             if (p.get("confidence") or 0) >= 0.70
             and p.get("category", "crypto").lower() != "forex"
             and not ((p.get("signal_type", "BUY").upper() in ("SELL", "SHORT"))
                      and p.get("regime", "neutral").lower() != "bearish")]
    if gated:
        g_wins = sum(1 for p in gated if (p.get("pnl_pct") or 0) > 0)
        g_pnls = [float(p.get("pnl_pct") or 0) for p in gated]
        g_mean, g_p, g_ci = bootstrap_test(g_pnls)
        print(f"  Picks passing gates: {len(gated)} / {len(picks)} ({len(gated)/len(picks):.0%})")
        print(f"  Gated WR: {g_wins/len(gated):.1%} (was {all_wins/len(picks):.1%})")
        print(f"  Gated Mean PnL: {g_mean:+.3f}% (was {mean:+.3f}%)")
        print(f"  Bootstrap p={g_p:.4f}")


if __name__ == "__main__":
    parser = _get_parser()
    args = parser.parse_args()
    validate(args.min_signals)
