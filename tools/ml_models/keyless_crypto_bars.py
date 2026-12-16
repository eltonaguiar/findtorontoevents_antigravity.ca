"""Keyless public OHLCV adapter for the enhanced_models trainer.

The trainer (``ml_crypto_predictor.enhanced_models.data_fetcher``) already
speaks to Binance's public ``/api/v3/klines`` endpoint and falls back to OKX
when Binance answers 451 (US GitHub runners).  What it does NOT do is rotate
across Binance mirrors or the futures host before giving up, and on a runner
where Binance is geo-blocked its only remaining provider is OKX's public
candle endpoint.

This module is the small, dependency-light (stdlib + pandas) data adapter used
by ``tools/ml_models/train_models.py``:

  * Binance spot mirrors  api.binance.com -> api1..api4
  * Binance futures        fapi.binance.com (same kline schema)
  * OKX public candles     www.okx.com/api/v5/market/{candles,history-candles}

No API key, signature or cookie is ever sent.  Pagination is explicit so a
caller can ask for as many bars as its training window needs; results are
normalised to the trainer's parquet cache layout
(``<symbol>_<interval>_<limit>.parquet``, UTC DatetimeIndex named
``timestamp``, columns open/high/low/close/volume).

Every network call goes through an injectable ``getter(url, params) -> parsed
JSON`` so the tests can run entirely offline on fixture rows.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable, Dict, List, Optional

import pandas as pd

SPOT_HOSTS = [
    "https://api.binance.com",
    "https://api1.binance.com",
    "https://api2.binance.com",
    "https://api3.binance.com",
    "https://api4.binance.com",
]
FUTURES_HOSTS = [
    "https://fapi.binance.com",
    "https://fapi1.binance.com",
    "https://fapi2.binance.com",
    "https://fapi3.binance.com",
]
OKX_HOSTS = ["https://www.okx.com"]

BINANCE_KLINES_PATH = "/api/v3/klines"
BINANCE_FUTURES_KLINES_PATH = "/fapi/v1/klines"
OKX_CANDLES_PATH = "/api/v5/market/candles"
OKX_HISTORY_PATH = "/api/v5/market/history-candles"

OKX_INTERVAL_MAP = {
    "1m": "1m", "3m": "3m", "5m": "5m", "15m": "15m", "30m": "30m",
    "1h": "1H", "2h": "2H", "4h": "4H", "6h": "6H", "12h": "12H",
    "1d": "1D", "1w": "1W",
}

INTERVAL_MS = {
    "1m": 60_000, "3m": 180_000, "5m": 300_000, "15m": 900_000,
    "30m": 1_800_000, "1h": 3_600_000, "2h": 7_200_000,
    "4h": 14_400_000, "6h": 21_600_000, "12h": 43_200_000,
    "1d": 86_400_000, "1w": 604_800_000,
}

PAGE_CAP = 1000  # Binance spot/futures max rows per request
OKX_PAGE_CAP = 100
OKX_HARD_PAGE_LIMIT = 60  # matches data_fetcher's OKX_MAX_PAGES

_UA = "findtorontoevents-ml-models/1.0 (+keyless public data)"


class KlineError(RuntimeError):
    """Raised when every provider in the keyless chain failed."""


def _default_getter(url: str, params: Dict[str, str], timeout: int = 15):
    query = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
    full = f"{url}?{query}" if query else url
    req = urllib.request.Request(full, headers={"User-Agent": _UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def default_sleep(seconds: float) -> None:
    time.sleep(seconds)


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------

def parse_binance_klines(rows: List[list]) -> pd.DataFrame:
    """Convert Binance kline arrays into the trainer's OHLCV frame.

    Accepts the 12-column spot/futures payload or a truncated 6-column row.
    Duplicate timestamps are dropped (first wins) and the index is sorted
    ascending.
    """
    if not rows:
        return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])

    parsed = []
    for r in rows:
        if len(r) < 6:
            continue
        parsed.append({
            "timestamp": pd.to_datetime(int(r[0]), unit="ms", utc=True),
            "open": float(r[1]),
            "high": float(r[2]),
            "low": float(r[3]),
            "close": float(r[4]),
            "volume": float(r[5]),
        })
    if not parsed:
        return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])

    df = pd.DataFrame(parsed)
    df = df.drop_duplicates(subset="timestamp", keep="first")
    df = df.sort_values("timestamp").set_index("timestamp")
    df.index.name = "timestamp"
    return df[["open", "high", "low", "close", "volume"]]


def parse_okx_candles(rows: List[list]) -> pd.DataFrame:
    """Convert OKX candle arrays (newest-first) into the trainer frame."""
    converted = []
    for c in rows:
        if len(c) < 6:
            continue
        converted.append([
            int(c[0]), c[1], c[2], c[3], c[4], c[5],
            0, 0, 0, 0, 0, 0,
        ])
    return parse_binance_klines(converted)


def _okx_inst_id(symbol: str) -> Optional[str]:
    if symbol.endswith("USDT"):
        return symbol[:-4] + "-USDT"
    return None


# ---------------------------------------------------------------------------
# Binance (spot mirror chain, then futures)
# ---------------------------------------------------------------------------

def _fetch_binance_batch(
    hosts: List[str],
    path: str,
    symbol: str,
    interval: str,
    batch_size: int,
    end_time_ms: Optional[int],
    getter: Callable,
) -> Optional[list]:
    """One 1000-row page, rotating hosts.  Returns None when all hosts failed."""
    params = {
        "symbol": symbol,
        "interval": interval,
        "limit": str(min(batch_size, PAGE_CAP)),
    }
    if end_time_ms is not None:
        params["endTime"] = str(int(end_time_ms))

    last_err = None
    for host in hosts:
        try:
            data = getter(host + path, params)
            if isinstance(data, dict) and data.get("code"):
                # Binance error payload (e.g. invalid symbol) - not retryable
                last_err = KlineError(f"{host}{path}: {data}")
                continue
            if isinstance(data, list):
                return data
            last_err = KlineError(f"{host}{path}: unexpected payload {type(data).__name__}")
        except Exception as exc:  # noqa: BLE001 - mirror rotation on any transport error
            last_err = exc
            continue
    if last_err is not None:
        raise KlineError(f"Binance klines failed on all hosts for {symbol} {interval}: {last_err}")
    return None


def fetch_binance_klines(
    symbol: str,
    interval: str,
    limit: int,
    end_time_ms: Optional[int] = None,
    market: str = "spot",
    getter: Optional[Callable] = None,
    sleep: Callable[[float], None] = default_sleep,
) -> pd.DataFrame:
    """Paginate backward from ``end_time_ms`` (default: now) until ``limit``."""
    getter = getter or _default_getter
    hosts = SPOT_HOSTS if market == "spot" else FUTURES_HOSTS
    path = BINANCE_KLINES_PATH if market == "spot" else BINANCE_FUTURES_KLINES_PATH

    remaining = int(limit)
    end = end_time_ms
    pages: List[pd.DataFrame] = []

    while remaining > 0:
        batch_size = min(remaining, PAGE_CAP)
        data = _fetch_binance_batch(hosts, path, symbol, interval, batch_size, end, getter)
        if not data:
            break
        df_page = parse_binance_klines(data)
        if df_page.empty:
            break
        pages.append(df_page)
        earliest_ms = int(data[0][0])
        end = earliest_ms - 1
        remaining -= len(data)
        if len(data) < batch_size:
            break  # history exhausted (listing date reached)
        if earliest_ms <= 0:
            break
        sleep(0.12)

    if not pages:
        return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])

    df = pd.concat(pages)
    df = df[~df.index.duplicated(keep="first")].sort_index()
    if len(df) > limit:
        df = df.tail(int(limit))
    return df


# ---------------------------------------------------------------------------
# OKX fallback
# ---------------------------------------------------------------------------

def fetch_okx_klines(
    symbol: str,
    interval: str,
    limit: int,
    end_time_ms: Optional[int] = None,
    getter: Optional[Callable] = None,
    sleep: Callable[[float], None] = default_sleep,
) -> pd.DataFrame:
    """Paginate OKX history-candles backward.  Newest-first response is sorted."""
    getter = getter or _default_getter
    inst = _okx_inst_id(symbol)
    bar = OKX_INTERVAL_MAP.get(interval)
    if not inst or not bar:
        return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])

    want = max(1, int(limit))
    rows, seen = [], set()
    after = end_time_ms

    for page in range(OKX_HARD_PAGE_LIMIT):
        if len(rows) >= want:
            break
        page_limit = min(OKX_PAGE_CAP, want - len(rows)) if after is not None else min(300, want)
        url = OKX_HISTORY_PATH if after is not None else OKX_CANDLES_PATH
        params = {"instId": inst, "bar": bar, "limit": str(page_limit)}
        if after is not None:
            params["after"] = str(int(after))
        try:
            payload = getter(OKX_HOSTS[0] + url, params)
        except Exception as exc:  # noqa: BLE001
            raise KlineError(f"OKX klines failed for {symbol} {interval}: {exc}") from exc
        if not isinstance(payload, dict):
            raise KlineError(f"OKX unexpected payload for {symbol}")
        if str(payload.get("code", "0")) != "0":
            raise KlineError(f"OKX code={payload.get('code')} msg={payload.get('msg')!r}")
        data = payload.get("data") or []
        if not data:
            break
        fresh = 0
        for c in data:
            ts = int(c[0])
            if ts in seen:
                continue
            seen.add(ts)
            fresh += 1
            rows.append(c)
        oldest = min(int(c[0]) for c in data)
        if fresh == 0 or (after is not None and oldest >= int(after)):
            break
        after = oldest
        if len(data) < page_limit:
            break
        sleep(0.12)
        _ = page

    if not rows:
        return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
    df = parse_okx_candles(sorted(rows, key=lambda c: int(c[0]))[-want:])
    return df


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def fetch_klines_keyless(
    symbol: str,
    interval: str,
    limit: int,
    end_time_ms: Optional[int] = None,
    getter: Optional[Callable] = None,
    sleep: Callable[[float], None] = default_sleep,
) -> pd.DataFrame:
    """Fetch OHLCV using the full keyless chain: spot mirrors -> futures -> OKX.

    Returns an empty frame only if every provider has no data; raises
    KlineError if every provider errored.
    """
    errors: List[str] = []
    for market in ("spot", "futures"):
        try:
            df = fetch_binance_klines(
                symbol, interval, limit, end_time_ms=end_time_ms,
                market=market, getter=getter, sleep=sleep,
            )
            if not df.empty:
                return df
        except Exception as exc:  # noqa: BLE001 - try the next provider/market
            errors.append(str(exc))
    try:
        df = fetch_okx_klines(
            symbol, interval, limit, end_time_ms=end_time_ms,
            getter=getter, sleep=sleep,
        )
        if not df.empty:
            return df
    except Exception as exc:  # noqa: BLE001
        errors.append(str(exc))
    if errors:
        raise KlineError("all keyless providers failed: " + " | ".join(errors))
    return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])


# ---------------------------------------------------------------------------
# Cache writer (trainer-compatible)
# ---------------------------------------------------------------------------

def cache_path(cache_dir: Path, symbol: str, interval: str, limit: int) -> Path:
    """Path layout that ``data_fetcher.fetch_klines`` reads back."""
    return Path(cache_dir) / f"{symbol}_{interval}_{limit}.parquet"


def write_cache(df: pd.DataFrame, cache_dir: Path, symbol: str, interval: str,
                limit: int) -> Path:
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_path(cache_dir, symbol, interval, limit)
    df.to_parquet(path)
    return path


def read_cache(cache_dir: Path, symbol: str, interval: str, limit: int) -> Optional[pd.DataFrame]:
    path = cache_path(cache_dir, symbol, interval, limit)
    if not path.exists():
        return None
    try:
        df = pd.read_parquet(path)
    except Exception:  # noqa: BLE001
        return None
    return df if not df.empty else None


def trainer_cache_dir(repo_root: Path) -> Path:
    return Path(repo_root) / "ml_crypto_predictor" / "enhanced_models" / "data" / "klines"
