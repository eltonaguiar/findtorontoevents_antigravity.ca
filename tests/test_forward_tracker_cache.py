"""Offline tests for the forward-tracker cache guard.

The daily CI job ran `tools/forward_tracker.py sync` on a runner whose clone
contains almost none of `data/cache/hub_scan/` (the directory is a local artifact;
NVDA_1d.csv has never existed in git), so `load_daily()` raised FileNotFoundError
and the step "Sync pre-registered forward ledger" failed run 47501316366. These
tests pin the guard: missing symbols are fetched when possible, skipped when not,
and never take the whole ledger down.
"""
import os
import sys

import pandas as pd
import pytest

from tools import forward_tracker as ft


def write_csv(path, rows=300, start="2020-01-01"):
    idx = pd.bdate_range(start, periods=rows, name="Date")
    base = 100.0
    pd.DataFrame({
        "Date": idx,
        "open": [base + i for i in range(rows)],
        "high": [base + i + 1 for i in range(rows)],
        "low": [base + i - 1 for i in range(rows)],
        "close": [base + i + 0.5 for i in range(rows)],
        "volume": [1000] * rows,
    }).to_csv(path, index=False)
    return path


@pytest.fixture
def hub(tmp_path, monkeypatch):
    d = tmp_path / "hub_scan"
    d.mkdir()
    monkeypatch.setattr(ft, "HUB", str(d))
    return d


def test_missing_cache_returns_none_instead_of_raising(hub, capsys):
    assert ft.load_daily("NVDA") is None
    out = capsys.readouterr().out
    assert "NVDA" in out and "skipped" in out


def test_load_daily_reads_a_present_cache(hub):
    write_csv(hub / "SPY_1d.csv", rows=50)
    df = ft.load_daily("SPY")
    assert df is not None
    assert list(df.columns) == ["open", "high", "low", "close", "volume"]
    assert len(df) == 50
    assert df.index.is_monotonic_increasing


def test_write_target_uses_the_ticker_as_is_spelling(hub):
    assert ft._write_target("GC=F").endswith("GC=F_1d.csv")
    assert ft._write_target("BTC-USD").endswith("BTC-USD_1d.csv")


def test_reader_prefers_the_spelling_with_more_history(hub):
    """The reason panel_paths exists: `GC_F_1d.csv` can start years later."""
    write_csv(hub / "GC_F_1d.csv", rows=40)      # sanitised spelling, short
    write_csv(hub / "GC=F_1d.csv", rows=300)     # cron spelling, long
    assert ft.load_daily("GC=F").shape[0] == 300


def test_reader_still_resolves_the_sanitised_spelling_when_it_is_the_only_one(hub):
    write_csv(hub / "GC_F_1d.csv", rows=40)
    assert ft.load_daily("GC=F").shape[0] == 40


def test_ensure_cache_no_fetch_reports_missing(hub):
    write_csv(hub / "SPY_1d.csv")
    missing = ft.ensure_cache(fetch=False)
    assert "SPY" not in missing
    assert "NVDA" in missing and "VIX3M" in missing
    assert len(missing) == len(ft.CACHE_SYMBOLS) - 1


def test_ensure_cache_fetches_only_what_is_missing(hub, monkeypatch):
    write_csv(hub / "SPY_1d.csv")
    asked = []

    def download(sym, **kwargs):
        asked.append(sym)
        idx = pd.bdate_range("2020-01-01", periods=40, name="Date")
        frame = pd.DataFrame({
            "Open": 1.0, "High": 2.0, "Low": 0.5, "Close": 1.5, "Volume": 10.0,
        }, index=idx)
        return frame

    fake = type(sys)("yfinance")
    fake.download = download
    monkeypatch.setitem(sys.modules, "yfinance", fake)

    missing = ft.ensure_cache()
    assert missing == []
    assert "SPY" not in asked, "a present cache must not be re-downloaded"
    expected = {ft.YF_TICKER.get(s, s) for s in ft.CACHE_SYMBOLS} - {"SPY"}
    assert set(asked) == expected
    # The written file must be readable by the loader it feeds.
    df = ft.load_daily("NVDA")
    assert df is not None and len(df) == 40
    assert list(df.columns) == ["open", "high", "low", "close", "volume"]


def test_index_symbols_are_downloaded_under_their_yfinance_tickers(hub, monkeypatch):
    """yfinance has no "VIX"; the panel name must map to ^VIX / ^VIX3M."""
    asked = []

    def download(sym, **kwargs):
        asked.append(sym)
        idx = pd.bdate_range("2020-01-01", periods=30, name="Date")
        return pd.DataFrame({"Open": 1.0, "High": 2.0, "Low": 0.5,
                             "Close": 1.5, "Volume": 10.0}, index=idx)

    fake = type(sys)("yfinance")
    fake.download = download
    monkeypatch.setitem(sys.modules, "yfinance", fake)

    ft.ensure_cache()
    assert "^VIX" in asked and "^VIX3M" in asked
    assert "VIX" not in asked and "VIX3M" not in asked
    # The file still lands under the panel name the strategies ask for.
    assert (hub / "VIX_1d.csv").is_file()
    assert ft.load_daily("VIX").shape[0] == 30


def test_forward_clock_reads_the_module_that_owns_the_plan():
    """Regression: it imported tools/forward_tracker.py, which has no load_plan."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), "tools"))
    import build_forward_clock as bfc

    assert bfc.ft.__name__ == "forward_tracker_of_edges"
    assert hasattr(bfc.ft, "load_plan") and hasattr(bfc.ft, "load_trades")
    assert hasattr(bfc.ft, "decide") and hasattr(bfc.ft, "interim_verdict")


def test_ensure_cache_survives_a_failure_and_reports_survivors(hub, monkeypatch):
    def boom(sym, **kwargs):
        raise RuntimeError("429 Too Many Requests")

    fake = type(sys)("yfinance")
    fake.download = boom
    monkeypatch.setitem(sys.modules, "yfinance", fake)

    still = ft.ensure_cache()
    assert set(still) == set(ft.CACHE_SYMBOLS)


def test_ensure_cache_without_yfinance_degrades(hub, monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "yfinance", None)  # makes `import yfinance` raise ImportError
    still = ft.ensure_cache()
    assert len(still) == len(ft.CACHE_SYMBOLS)
    assert "yfinance is not installed" in capsys.readouterr().out


def test_builders_skip_missing_symbols(hub):
    """N01 trades 5 names; with 2 cached it must return 2 replays, not raise."""
    write_csv(hub / "SPY_1d.csv")
    write_csv(hub / "QQQ_1d.csv")
    out = ft.build("N01")
    assert len(out) == 2
    assert all(isinstance(x, tuple) and len(x) == 2 for x in out)


def test_strategy_returning_nothing_when_its_inputs_are_absent(hub):
    write_csv(hub / "BTC-USD_1d.csv")       # DOGE-USD deliberately absent
    assert ft.build("N05") == []
    assert ft.build("N06") == []            # VIX/VIX3M/VXX all absent
    assert ft.build("N07") == []            # SPY absent here too
