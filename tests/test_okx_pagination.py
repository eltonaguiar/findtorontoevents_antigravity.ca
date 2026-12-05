"""Offline tests for OKX kline pagination (`enhanced_models.data_fetcher`).

Why these exist: on a GitHub runner Binance answers 451 and OKX is the only price
source, so `_fetch_okx_klines` is the whole data path for that workflow. The
single-request version returned at most 300 candles, every pair then reported
"Only 0 samples, skipping", and enhanced-ml-crypto exited 1 on "trained 0 models"
(runs 47520860716, 47527125095). These tests pin the pagination contract without
touching the network.
"""
import pytest

from ml_crypto_predictor.enhanced_models import data_fetcher as dfm

DAY_MS = 86_400_000
NEWEST = 1_700_000_000_000


class FakeResp:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


def candle(ts):
    """One OKX row: [ts, o, h, l, c, vol, volCcy, volCcyQuote, confirm]."""
    return [str(ts), "100.0", "101.0", "99.0", "100.5", "12.5", "1250", "1250", "1"]


def series(n):
    """n descending timestamps, newest first — the order OKX uses."""
    return [NEWEST - i * DAY_MS for i in range(n)]


class FakeOKX:
    """Mimics both OKX endpoints, honouring their different row caps and `after`."""

    def __init__(self, timestamps, history_cap=100, candles_cap=300):
        self.ts = list(timestamps)          # descending
        self.history_cap = history_cap
        self.candles_cap = candles_cap
        self.calls = []

    def __call__(self, url, params=None, timeout=None):
        params = dict(params or {})
        self.calls.append((url, params))
        limit = int(params["limit"])
        if "after" in params:
            after = int(params["after"])
            # OKX `after`: data OLDER than the requested timestamp.
            older = [t for t in self.ts if t < after]
            rows = older[: min(limit, self.history_cap)]
        else:
            rows = self.ts[: min(limit, self.candles_cap)]
        return FakeResp({"code": "0", "msg": "", "data": [candle(t) for t in rows]})


@pytest.fixture
def patch_get(monkeypatch):
    def _install(fake):
        monkeypatch.setattr(dfm.requests, "get", fake)
        monkeypatch.setattr(dfm.time, "sleep", lambda *_: None)
        return fake
    return _install


def test_paginates_past_the_single_page_cap(patch_get):
    fake = patch_get(FakeOKX(series(1000)))
    df = dfm._fetch_okx_klines("BTCUSDT", "1d", 1000)
    assert len(df) == 1000
    assert df.index.is_monotonic_increasing
    assert df.index.is_unique
    # 300 rows on the /market/candles first page, then 7 history pages of 100.
    history_calls = [c for c in fake.calls if c[0] == dfm.OKX_HISTORY_URL]
    assert len(history_calls) == 7
    assert all("after" in c[1] for c in history_calls)


def test_first_page_uses_candles_endpoint_then_history(patch_get):
    fake = patch_get(FakeOKX(series(400)))
    dfm._fetch_okx_klines("ETHUSDT", "1h", 400)
    assert fake.calls[0][0] == dfm.OKX_CANDLES_URL
    assert "after" not in fake.calls[0][1]
    assert fake.calls[0][1]["bar"] == "1H"      # Binance 1h -> OKX 1H
    assert fake.calls[0][1]["instId"] == "ETH-USDT"
    assert fake.calls[1][0] == dfm.OKX_HISTORY_URL


def test_returns_only_the_requested_count(patch_get):
    patch_get(FakeOKX(series(1000)))
    df = dfm._fetch_okx_klines("BTCUSDT", "1d", 250)
    assert len(df) == 250
    # The window kept is the most RECENT 250, not the first page it happened to see.
    newest = df.index.max().value // 1_000_000
    assert newest == NEWEST


def test_stops_when_history_is_exhausted(patch_get):
    fake = patch_get(FakeOKX(series(150)))
    df = dfm._fetch_okx_klines("BTCUSDT", "1d", 5000)
    assert len(df) == 150
    assert len(fake.calls) <= 3          # first page + one partial history page
    assert len(fake.calls) < dfm.OKX_MAX_PAGES


def test_overlapping_pages_are_deduplicated(patch_get):
    """`after` is inclusive at the boundary; a repeated timestamp must not duplicate."""
    timestamps = series(300)

    class Overlapping(FakeOKX):
        def __call__(self, url, params=None, timeout=None):
            params = dict(params or {})
            self.calls.append((url, params))
            if "after" in params:
                after = int(params["after"])
                older = [t for t in self.ts if t <= after]   # inclusive, on purpose
                rows = older[: int(params["limit"])]
            else:
                rows = self.ts[: min(int(params["limit"]), self.candles_cap)]
            return FakeResp({"code": "0", "data": [candle(t) for t in rows]})

    fake = patch_get(Overlapping(timestamps))
    df = dfm._fetch_okx_klines("BTCUSDT", "1d", 300)
    assert len(df) == 300
    assert df.index.is_unique
    assert len(fake.calls) < dfm.OKX_MAX_PAGES


def test_nonzero_okx_code_is_reported_and_yields_empty(patch_get, capsys):
    class Refusing:
        def __call__(self, url, params=None, timeout=None):
            return FakeResp({"code": "51001", "msg": "Instrument ID does not exist",
                             "data": []})

    patch_get(Refusing())
    df = dfm._fetch_okx_klines("NOPEUSDT", "1d", 500)
    assert df.empty
    out = capsys.readouterr().out
    assert "51001" in out, "a rejected request must not look like 'no data'"
    assert "NOPE-USDT" in out


def test_unsupported_quote_asset_returns_empty_without_a_request(patch_get):
    fake = patch_get(FakeOKX(series(10)))
    assert dfm._fetch_okx_klines("BTCUSDC", "1d", 100).empty
    assert fake.calls == []


def test_batch_fetch_passes_full_history_to_okx_after_a_451(patch_get, monkeypatch):
    """The caller used to cap the fallback at 300, which re-created the 0-sample bug."""
    okx = FakeOKX(series(1200))
    seen = []

    def router(url, params=None, timeout=None):
        seen.append(url)
        if "binance" in url:
            raise RuntimeError("451 Client Error: Unavailable For Legal Reasons")
        return okx(url, params=params, timeout=timeout)

    monkeypatch.setattr(dfm.requests, "get", router)
    monkeypatch.setattr(dfm.time, "sleep", lambda *_: None)
    df = dfm._batch_fetch_klines("BTCUSDT", "1d", 1200)
    assert len(df) == 1200, "geo-blocked path must return the full requested history"
    first_okx = next(p for u, p in okx.calls)
    assert first_okx["limit"] == "300" or int(first_okx["limit"]) >= 300
