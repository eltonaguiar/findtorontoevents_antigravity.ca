"""
Guard test: `live_spike_trading` must fail loud when the data layer is dead.

Before this guard, a geo-blocked run looped for the full 14-minute cap with
zero price fills, printed nothing useful, and still reported success
(issue #1966 class 2/7: 57x HTTP 451, "Exported 0 spike trader picks").
"""

import asyncio
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import live_spike_trader as lst


def _dead_feed(trader):
    async def nothing(*args, **kwargs):
        return None
    trader.data_feed.get_binance_klines = nothing
    trader.data_feed.get_binance_price = nothing
    trader.data_feed.get_funding_rate = nothing
    return trader


def test_no_data_after_two_scans_exits_nonzero():
    trader = _dead_feed(lst.AutonomousSpikeTrader(capital=10000.0))

    async def drive():
        # The guard must terminate the loop itself; wait_for only bounds the test
        # so a regression shows up as a timeout instead of a hung CI job.
        await asyncio.wait_for(trader.run(check_interval=0), timeout=20)

    with pytest.raises(SystemExit) as excinfo:
        asyncio.run(drive())
    assert excinfo.value.code == 1, "a dead data layer must fail the job, not exit 0"


def test_health_counters_record_both_outcomes():
    trader = _dead_feed(lst.AutonomousSpikeTrader(capital=10000.0))
    asyncio.run(trader.scan_all_assets())
    assert trader.data_failures == len(trader.crypto_assets)
    assert trader.data_successes == 0
