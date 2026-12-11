"""Ordering contract for the mega-mutation live tracker's kline conversion.

`_klines_from_raw` is the only provider->array conversion point, and every
consumer indexes from the end (`closes[-1]` = newest bar). Binance returns
oldest-first but the Bybit v5 and KuCoin v1 fallbacks return NEWEST-first, so
the conversion must normalise the order. Before this test existed, a fallback
response made `closes[-1]` the OLDEST of the fetched bars; entries were then
recorded ~99 bars (~16 days at 4h/100) stale and every indicator ran on a
time-reversed series.

Run:
    python3 -m pytest tests/test_mega_mutation_kline_order.py -q
"""
from __future__ import annotations

from genome.mega_mutation_live_tracker import _klines_from_raw


def _row(ts: int, close: float) -> list:
    """A Binance-shaped kline row: [openTime, o, h, l, c, v]."""
    return [ts, close, close, close, close, 1.0]


CASES = {
    "oldest_first (binance)": [_row(1000, 1.0), _row(2000, 2.0), _row(3000, 3.0)],
    "newest_first (bybit/kucoin)": [_row(3000, 3.0), _row(2000, 2.0), _row(1000, 1.0)],
    "shuffled": [_row(2000, 2.0), _row(3000, 3.0), _row(1000, 1.0)],
}


def test_every_provider_order_yields_an_oldest_first_series():
    for label, raw in CASES.items():
        data = _klines_from_raw(raw)
        assert data is not None, label
        assert data["timestamp"] == [1000, 2000, 3000], label
        assert list(data["close"]) == [1.0, 2.0, 3.0], label
        # the contract every caller relies on
        assert data["close"][-1] == 3.0, label
        assert data["close"][-2] == 2.0, label


def test_newest_first_input_does_not_put_the_oldest_bar_at_the_end():
    """The exact incident: closes[-1] must never be the oldest bar."""
    newest_first = [_row(3000, 3.0), _row(2000, 2.0), _row(1000, 1.0)]
    closes = _klines_from_raw(newest_first)["close"]
    assert closes[-1] != 1.0
    assert closes[-1] == 3.0


def test_all_ohlcv_fields_travel_together_after_sorting():
    raw = [
        [3000, 30.0, 33.0, 29.0, 31.0, 9.0],
        [1000, 10.0, 13.0, 9.0, 11.0, 7.0],
        [2000, 20.0, 23.0, 19.0, 21.0, 8.0],
    ]
    data = _klines_from_raw(raw)
    assert [float(x) for x in data["open"]] == [10.0, 20.0, 30.0]
    assert [float(x) for x in data["high"]] == [13.0, 23.0, 33.0]
    assert [float(x) for x in data["low"]] == [9.0, 19.0, 29.0]
    assert [float(x) for x in data["close"]] == [11.0, 21.0, 31.0]
    assert [float(x) for x in data["volume"]] == [7.0, 8.0, 9.0]


def test_empty_rows_are_no_evidence_not_a_flat_price():
    assert _klines_from_raw([]) is None
    assert _klines_from_raw(None) is None
