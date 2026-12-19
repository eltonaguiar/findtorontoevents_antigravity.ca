"""#2394 — unblock_rules must survive Binance HTTP 451 on the GitHub runner.

The Strategy Exploration run 49795144601 (2026-12-16 13:26Z) got HTTP 451 from
fapi.binance.com / api.binance.com for BTCUSDT/ETHUSDT/SOLUSDT.  fetch_funding()
and crypto_klines() then wrote an empty list to data/cache/funding/*.json, so
CR-01/CR-08 raised "Binance funding prints / spot klines unavailable", dropped
out of unblocked_ledger.json, and panel freshness failed the run (CR-08
row_emptied, 21 trades lost).

These tests pin the fallback: when the HTML API fails, the public
data.binance.vision monthly archive is used, and an existing non-empty cache is
never overwritten with an empty list.
"""
import io
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import unblock_rules  # noqa: E402


def _zip_bytes(name, text):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(name, text)
    return buf.getvalue()


FUNDING_CSV = (
    "calc_time,funding_interval_hours,last_funding_rate\n"
    "1793491200000,8,0.00010000\n"
    "1796054400000,8,0.00003966\n"
)
MARK_CSV = (
    "open_time,open,high,low,close,volume,close_time,quote_volume,count,"
    "taker_buy_volume,taker_buy_quote_volume,ignore\n"
    "1793491200000,77582.02,78068.0,77517.2,77991.28,2052.9,1793519999999,0,0,0,0,0\n"
    "1796054400000,58880.04,59785.71,57845.0,59586.8,0,1796083199999,0,0,0,0,0\n"
)
KLINES_CSV = (
    "1793491200000000,77582.02000000,78068.00000000,77517.20000000,77991.28000000,2052.98\n"
    "1796054400000000,58894.66000000,59807.99000000,57873.00000000,59612.76000000,9462.60\n"
)


def _fake_get(url, timeout=30):
    if "fapi.binance.com" in url or "api.binance.com" in url:
        raise OSError("HTTP Error 451: Unavailable For Legal Reasons")
    if "fundingRate" in url:
        return _zip_bytes("BTCUSDT-fundingRate-2026-11.csv", FUNDING_CSV)
    if "markPriceKlines" in url:
        return _zip_bytes("BTCUSDT-8h-2026-11.csv", MARK_CSV)
    if "klines" in url:
        return _zip_bytes("BTCUSDT-8h-2026-11.csv", KLINES_CSV)
    raise AssertionError("unexpected url: " + url)


def test_funding_falls_back_to_vision_archive_on_451(tmp_path, monkeypatch):
    monkeypatch.setattr(unblock_rules, "FUND", str(tmp_path))
    monkeypatch.setattr(unblock_rules, "_get", _fake_get)
    monkeypatch.setattr(unblock_rules, "_vision_months", lambda n=60, today=None: iter([(2026, 11)]))

    p = unblock_rules.fetch_funding("BTCUSDT")
    rows = json.loads(Path(p).read_text())
    assert len(rows) == 2
    assert rows[0]["fundingTime"] == 1793491200000
    assert rows[0]["fundingRate"] == "0.00010000"
    # markPrice comes from the markPriceKlines archive (r_cr08 needs it)
    assert rows[0]["markPrice"] == "77582.02"


def test_klines_fall_back_to_vision_archive_on_451(tmp_path, monkeypatch):
    monkeypatch.setattr(unblock_rules, "FUND", str(tmp_path))
    monkeypatch.setattr(unblock_rules, "_get", _fake_get)
    monkeypatch.setattr(unblock_rules, "_vision_months", lambda n=60, today=None: iter([(2026, 11)]))

    rows = unblock_rules.crypto_klines("BTCUSDT", "8h")
    assert len(rows) == 2
    # Vision klines are microseconds; the api rows are milliseconds
    assert rows[0][0] == 1793491200000
    assert rows[0][4] == "77991.28000000"


def test_existing_cache_is_not_overwritten_by_empty_fetch(tmp_path, monkeypatch):
    monkeypatch.setattr(unblock_rules, "FUND", str(tmp_path))
    monkeypatch.setattr(unblock_rules, "_get", _fake_get)
    monkeypatch.setattr(unblock_rules, "_vision_months", lambda n=60, today=None: iter([]))

    p = tmp_path / "BTCUSDT_funding.json"
    p.write_text(json.dumps([{"fundingTime": 1, "fundingRate": "0.1"}]))
    unblock_rules.fetch_funding("BTCUSDT")
    assert json.loads(p.read_text()) == [{"fundingTime": 1, "fundingRate": "0.1"}]

    k = tmp_path / "BTCUSDT_8h.json"
    k.write_text(json.dumps([[1, "1", "1", "1", "1", "1"]]))
    unblock_rules.crypto_klines("BTCUSDT", "8h")
    assert json.loads(k.read_text()) == [[1, "1", "1", "1", "1", "1"]]


def test_refresh_merges_new_rows_and_never_shrinks_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(unblock_rules, "FUND", str(tmp_path))
    p = tmp_path / "BTCUSDT_funding.json"
    old = {"fundingTime": 1, "fundingRate": "0.5", "markPrice": "1"}
    p.write_text(json.dumps([old]))
    new = {"fundingTime": 1793491200000, "fundingRate": "0.1", "markPrice": "2"}

    def fake(url, timeout=30):
        if "endTime" in url:
            return b"[]"
        return json.dumps([new]).encode()

    monkeypatch.setattr(unblock_rules, "_get", fake)
    _, total, fresh = unblock_rules.refresh_funding("BTCUSDT")
    rows = json.loads(p.read_text())
    assert [r["fundingTime"] for r in rows] == [1, 1793491200000]
    assert total == 2 and fresh == 1

    # an empty refresh leaves the cache intact
    monkeypatch.setattr(unblock_rules, "_get", lambda url, timeout=30: b"[]")
    unblock_rules.refresh_funding("BTCUSDT")
    assert [r["fundingTime"] for r in json.loads(p.read_text())] == [1, 1793491200000]


def test_fetch_fred_retries_transient_timeout(monkeypatch, tmp_path):
    import unblock_rules as u
    monkeypatch.setattr(u, 'FRED', str(tmp_path))
    monkeypatch.setattr(u.time, 'sleep', lambda s: None)
    calls = []

    def flaky(url, timeout=30):
        calls.append(timeout)
        if len(calls) < 3:
            raise TimeoutError('The read operation timed out')
        return b'DATE,T10Y2Y\n2000-01-01,1.0\n2000-01-02,1.1\n'

    monkeypatch.setattr(u, '_get', flaky)
    p = u.fetch_fred('T10Y2Y')
    assert open(p).read().startswith('DATE,T10Y2Y')
    assert calls == [30, 60, 90]


def test_fetch_fred_raises_after_exhausting_retries(monkeypatch, tmp_path):
    import pytest
    import unblock_rules as u
    monkeypatch.setattr(u, 'FRED', str(tmp_path))
    monkeypatch.setattr(u.time, 'sleep', lambda s: None)
    monkeypatch.setattr(u, '_get', lambda url, timeout=30: (_ for _ in ()).throw(TimeoutError('x')))
    with pytest.raises(TimeoutError):
        u.fetch_fred('T10Y2Y')
    assert not (tmp_path / 'T10Y2Y.csv').exists()
