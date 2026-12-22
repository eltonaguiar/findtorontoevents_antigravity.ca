"""
tests/test_data_fetcher_enhanced_freshness.py
===============================================
Unit tests for EnhancedDataFetcher.validate_data_freshness and the data-pipeline
healthcheck exit code.

Context (2026-12-21): the "Data Pipeline Reliability Test" workflow was green while
BTC/USDT and ETH/USDT returned 0 rows. The freshness check compared the candle OPEN
timestamp of a 1h ccxt frame against a 15-minute limit, so from minute 16 of every hour
every exchange was reported "Data stale" and the healthcheck still exited 0 because it
only required ONE source (EUR/USD via Frankfurter) to succeed.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import data_fetcher_enhanced  # noqa: E402
from data_fetcher_enhanced import EnhancedDataFetcher  # noqa: E402


def _frame(ts, tz=None):
    ts = pd.Timestamp(ts, tz=tz)
    return pd.DataFrame({"open": [1.0], "high": [1.0], "low": [1.0], "close": [1.0], "volume": [1.0]}, index=[ts])


def _fake_datetime(local_now, utc_now):
    class _FakeDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            if tz is None:
                return local_now
            return utc_now.replace(tzinfo=tz)
    return _FakeDatetime


@pytest.fixture
def utc_runner():
    """The GitHub Actions runner: local clock == UTC. 2026-12-21 16:21 UTC."""
    utc = datetime(2026, 12, 21, 16, 21, 0)
    with patch.object(data_fetcher_enhanced, "datetime", _fake_datetime(utc, utc)):
        yield


@pytest.fixture
def est_machine():
    """A developer machine in EST: local clock 5 hours behind UTC."""
    utc = datetime(2026, 12, 21, 16, 21, 0)
    with patch.object(data_fetcher_enhanced, "datetime", _fake_datetime(utc - timedelta(hours=5), utc)):
        yield


def test_live_one_hour_candle_is_fresh_past_minute_15(utc_runner):
    f = EnhancedDataFetcher()
    # 1h candle opened at 16:00 UTC, evaluated at 16:21 UTC: 21 minutes old, still the live candle.
    # Before the fix this returned False ("Data stale: 21.0 minutes old") on every run after :15.
    assert f.validate_data_freshness(_frame("2026-12-21 16:00:00"), interval_minutes=60) is True


def test_candle_older_than_interval_plus_grace_is_stale(utc_runner):
    f = EnhancedDataFetcher()
    # 14:00 UTC at 16:21 UTC = 141 minutes old -> stale for 1h data
    assert f.validate_data_freshness(_frame("2026-12-21 14:00:00"), interval_minutes=60) is False
    # ...but fresh if the timeframe is 4h (candle still live, limit 240 + 15)
    assert f.validate_data_freshness(_frame("2026-12-21 14:00:00"), interval_minutes=240) is True


def test_naive_index_is_compared_in_utc_not_local_time(est_machine):
    f = EnhancedDataFetcher()
    # A naive timestamp is UTC (ccxt). Read against the EST local clock this 14:00 candle
    # would look 2h39m in the future and pass; read in UTC it is 141 minutes old and stale.
    assert f.validate_data_freshness(_frame("2026-12-21 14:00:00"), interval_minutes=60) is False
    assert f.validate_data_freshness(_frame("2026-12-21 16:00:00"), interval_minutes=60) is True


def test_tz_aware_index_is_supported(utc_runner):
    f = EnhancedDataFetcher()
    assert f.validate_data_freshness(_frame("2026-12-21 16:00:00", tz="UTC"), interval_minutes=60) is True
    assert f.validate_data_freshness(_frame("2026-12-21 14:00:00", tz="UTC"), interval_minutes=60) is False


def test_explicit_max_age_minutes_is_the_total_limit(utc_runner):
    f = EnhancedDataFetcher()
    df = _frame("2026-12-21 16:00:00")  # 21 minutes old
    assert f.validate_data_freshness(df, max_age_minutes=15) is False
    assert f.validate_data_freshness(df, max_age_minutes=30) is True


def test_empty_frame_is_not_fresh(utc_runner):
    f = EnhancedDataFetcher()
    empty = pd.DataFrame({"close": []}, index=pd.DatetimeIndex([]))
    assert f.validate_data_freshness(empty) is False


@pytest.mark.parametrize("timeframe,minutes", [
    ("1h", 60), ("4h", 240), ("15m", 15), ("1d", 1440), ("garbage", 60), ("", 60),
])
def test_interval_minutes(timeframe, minutes):
    assert EnhancedDataFetcher._interval_minutes(timeframe) == minutes


def _run_healthcheck(tmp_path, crypto_ok, forex_ok):
    fake = tmp_path / "data_fetcher_enhanced.py"
    fake.write_text(
        "import pandas as pd\n"
        "class EnhancedDataFetcher:\n"
        "    def __init__(self, **kwargs): pass\n"
        f"    def fetch_crypto(self, symbol): return pd.DataFrame({{'close': [1.0]}}, index=pd.to_datetime(['2026-12-21'])) if {crypto_ok!r} else None\n"
        f"    def fetch_forex(self, symbol): return pd.DataFrame({{'close': [1.0]}}, index=pd.to_datetime(['2026-12-21'])) if {forex_ok!r} else None\n",
        encoding="utf-8",
    )
    env = dict(os.environ)
    env["PYTHONPATH"] = str(tmp_path) + os.pathsep + str(REPO_ROOT)
    return subprocess.run(
        [sys.executable, str(REPO_ROOT / "tools" / "data_pipeline_healthcheck.py")],
        cwd=str(tmp_path), env=env, capture_output=True, text=True, timeout=120,
    )


def test_healthcheck_fails_when_crypto_fails_even_if_forex_succeeds(tmp_path):
    r = _run_healthcheck(tmp_path, crypto_ok=False, forex_ok=True)
    assert r.returncode == 1, r.stdout + r.stderr
    assert "FAILED: BTC/USDT, ETH/USDT" in r.stdout
    health = json.loads((tmp_path / "data_source_health.json").read_text(encoding="utf-8"))
    assert health["sources"]["BTC/USDT"]["success"] is False
    assert health["sources"]["EUR/USD"]["success"] is True


def test_healthcheck_passes_when_all_sources_succeed(tmp_path):
    r = _run_healthcheck(tmp_path, crypto_ok=True, forex_ok=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "FAILED:" not in r.stdout
    health = json.loads((tmp_path / "data_source_health.json").read_text(encoding="utf-8"))
    assert all(v["success"] for v in health["sources"].values())


def test_healthcheck_fails_when_forex_fails(tmp_path):
    r = _run_healthcheck(tmp_path, crypto_ok=True, forex_ok=False)
    assert r.returncode == 1, r.stdout + r.stderr
    assert "FAILED: EUR/USD" in r.stdout
