#!/usr/bin/env python3
"""Guard: the forward signal scanner must not ask Binance spot for equities.

WHY THIS FILE EXISTS
    `incubator/backtest_team/forward_signal_scanner.py` registers Tier-1
    strategies from their backtests, and the equity/ETF ships list SPY, QQQ,
    XLK, NVDA, XBI... in `passed_pairs`. The scanner then fetched every pair
    from the Binance *spot* klines endpoint, which only lists crypto, so each
    equity walked all three hosts and printed

        [ERROR] Binance spot /api/v3/klines {'symbol': 'NVDA', ...}:
                all hosts failed, last=451 Client Error

    Run 47769186234 (2026-12-07) produced 22 of these. Rotating hosts cannot
    fix it — the symbol is not listed anywhere on Binance — so the scanner now
    filters to crypto pairs before fetching.

    These are unit tests: no network access.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

SCANNER_PATH = (
    REPO_ROOT / "incubator" / "backtest_team" / "forward_signal_scanner.py"
)


def _load_filter():
    """Import `is_binance_spot_symbol` without executing the module's main()."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("_fss_under_test", SCANNER_PATH)
    module = importlib.util.module_from_spec(spec)
    # The scanner only guards main() with __main__, so importing is safe; pandas
    # and numpy are already installed for the test job.
    spec.loader.exec_module(module)
    return module.is_binance_spot_symbol


is_binance_spot_symbol = _load_filter()


@pytest.mark.parametrize(
    "symbol",
    [
        "BTCUSDT",
        "ETHUSDT",
        "1000PEPEUSDT",
        "SOLUSDC",
        "ETHBTC",
        "BNBUSDT",
    ],
)
def test_crypto_pairs_are_tradable(symbol):
    assert is_binance_spot_symbol(symbol) is True


@pytest.mark.parametrize(
    "symbol",
    [
        "SPY",
        "QQQ",
        "NVDA",
        "AAPL",
        "XLK",
        "XBI",
        "ARKK",
        "GDX",
        "SLV",
        "",
        "   ",
        "USDT",  # quote asset alone is not a pair
        # Binance spot does not use dashed pairs; these must not be requested.
        "BTC-USD",
        "ETH-USDT",
    ],
)
def test_equities_and_junk_are_rejected(symbol):
    assert is_binance_spot_symbol(symbol) is False
