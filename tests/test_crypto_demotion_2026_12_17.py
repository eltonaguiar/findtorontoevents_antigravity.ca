"""2026-12-17: CRYPTO per-strategy demotion keeps the validated winners.

Pins the split made from alpha_engine/data/walkforward_results.json: strategies
with negative walk-forward OOS Sharpe are blocked, the positive-OOS ones are not.
This is a per-source demotion, not a class block, so the keepers must stay open.
"""
from audit_trail.quality_gates import BLOCKED_ASSET_STRATEGY_PAIRS

# Positive WF-OOS Sharpe in walkforward_results.json -- must remain unblocked.
CRYPTO_KEEPERS = (
    "prediction_market_consensus",      # 0.716, OOSsh 16.68
    "clone_hl_copy_lb_None",             # 0.693, OOSsh 9.56
    "vwap_deviation_reversion_eth_v1",   # 0.521, OOSsh 1.97 (mean-reversion)
    "luxalgo_confluence",               # borderline keep-observe, OOSsh +0.17
)

# Negative WF-OOS Sharpe -- must be blocked.
CRYPTO_DEMOTED = (
    "crypto-momentum-scout",
    "crypto-rsi-divergence-scout",
    "btc-4h-rsi-macd-scout",
    "crypto_signal_engine",
    "cci-crypto-reversal",
    # "rsi-divergence-scalp-scout",  # OOS now +3.595 -- stale block dropped 2026-12-18
    "crypto-bb-squeeze-scout",
    "ema-ribbon-momentum-scout",
    "price-accel-scout",
    "crypto-funding-confluence",
    "extreme_fear",
    # "macd_rsi_m048",  # no-op typo -- real key mega_mutation_macd_rsi_m048 2026-12-18
)


def test_crypto_keepers_not_blocked():
    for s in CRYPTO_KEEPERS:
        assert ("CRYPTO", s) not in BLOCKED_ASSET_STRATEGY_PAIRS, (
            f"{s} has positive WF-OOS Sharpe and must not be blocked"
        )


def test_crypto_losers_blocked():
    for s in CRYPTO_DEMOTED:
        assert ("CRYPTO", s) in BLOCKED_ASSET_STRATEGY_PAIRS, (
            f"{s} has negative WF-OOS Sharpe and should be blocked"
        )
