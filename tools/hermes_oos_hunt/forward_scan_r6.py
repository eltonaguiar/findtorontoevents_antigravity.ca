#!/usr/bin/env python3
"""T2: R6_v3 weekly forward-signal runner (crypto risk-parity momentum, top-3).

Strategy (matches candidates.py r6_crypto_rp_mom + evidence_R18 conventions):
  - Universe: BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT (daily closes).
  - Signal each Friday close: 90d return = C_f / C_{f-90} - 1;
    30d vol = std of the 30 closes immediately before f (mirrors R6 code).
    score = 90d return / 30d vol; require positive momentum (mom > 0).
  - LONG the top-3 positive-score names.
  - Entry: Monday open (first trading day after signal Friday).
    Exit: next Friday open (4 trading days after entry Monday).
    Cost: 40 bps round-trip (COST['CRYPTO']).

Data sources (tried in order):
  1. yfinance (if installed)
  2. Binance public REST klines (keyless, daily, completed bars only)
  3. Repo cache data/cache/ooshunt/CRYPTO/<SYM>.csv (fallback; final cached bar may be stale)

Output: r6_forward_open.json next {generated_at, data_vintage, positions:[...]}.
Never modifies forward_book.json or any existing file. Paper-only signal file.
"""
import json
import math
import os
import sys
import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
CACHE_DIR = os.path.join(ROOT, "data", "cache", "ooshunt", "CRYPTO")
OUT_PATH = os.path.join(HERE, "r6_forward_open.json")

UNIVERSE = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT"]
LOOKBACK = 90      # trading days for momentum
VOL_WIN = 30       # trading days for std window (mirrors R6: closes[-31:-1])
TOP_N = 3
COST_BPS_RT = 40

TZ_UTC = datetime.timezone.utc


class DataFetchError(Exception):
    pass


def _download(url, timeout=20):
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _parse_daily(dates, closes):
    """Return list of (date, close) sorted, dropping incomplete/duplicate rows."""
    rows = []
    seen = set()
    for d, c in zip(dates, closes):
        if d in seen or c is None:
            continue
        try:
            c = float(c)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(c) or c <= 0:
            continue
        seen.add(d)
        rows.append((d, c))
    rows.sort(key=lambda x: x[0])
    return rows


def fetch_yfinance():
    try:
        import yfinance as yf
    except Exception:
        raise DataFetchError("yfinance not installed")
    out = {}
    for sym in UNIVERSE:
        ysym = sym.replace("USDT", "-USD")
        df = yf.download(ysym, period="2y", interval="1d", progress=False, auto_adjust=False)
        if df is None or len(df) == 0:
            raise DataFetchError(f"yfinance no data for {ysym}")
        idx = [d.date() if hasattr(d, "date") else d for d in df.index]
        out[sym] = _parse_daily(idx, df["Close"].tolist())
    return out, "yfinance daily closes"


def fetch_binance():
    """Keyless public REST; returns only COMPLETED daily bars (excludes today's partial bar)."""
    urls = {
        "BTCUSDT": "https://api.binance.com/api/v3/klines?symbol=BTCUSDT&interval=1d&limit=400",
        "ETHUSDT": "https://api.binance.com/api/v3/klines?symbol=ETHUSDT&interval=1d&limit=400",
        "SOLUSDT": "https://api.binance.com/api/v3/klines?symbol=SOLUSDT&interval=1d&limit=400",
        "BNBUSDT": "https://api.binance.com/api/v3/klines?symbol=BNBUSDT&interval=1d&limit=400",
    }
    now = datetime.datetime.now(TZ_UTC)
    today_start = datetime.datetime(now.year, now.month, now.day, tzinfo=TZ_UTC)
    out = {}
    for sym, url in urls.items():
        raw = _download(url)
        data = json.loads(raw.decode("utf-8"))
        dates, closes = [], []
        for k in data:
            open_dt = datetime.datetime.fromtimestamp(k[0] / 1000.0, TZ_UTC)
            if open_dt >= today_start:
                continue  # still-forming current day
            dates.append(open_dt.date())
            closes.append(k[4])
        rows = _parse_daily(dates, closes)
        if len(rows) < LOOKBACK + VOL_WIN + 5:
            raise DataFetchError(f"binance too few bars for {sym}: {len(rows)}")
        out[sym] = rows
    return out, "Binance public REST daily closes (keyless), completed bars only"


def fetch_cache_fallback():
    """Fallback: repo cached CSVs. Final cached bar may be stale (snapshot)."""
    out = {}
    for sym in UNIVERSE:
        p = os.path.join(CACHE_DIR, sym + ".csv")
        if not os.path.exists(p):
            raise DataFetchError(f"no cache file {p}")
        dates, closes = [], []
        with open(p, newline="", encoding="utf-8") as f:
            import csv
            for row in csv.DictReader(f):
                try:
                    d = datetime.date.fromisoformat(row["Date"].strip())
                except Exception:
                    continue
                dates.append(d)
                closes.append(row["Close"])
        rows = _parse_daily(dates, closes)
        if len(rows) < LOOKBACK + VOL_WIN + 5:
            raise DataFetchError(f"cache too few bars for {sym}: {len(rows)}")
        out[sym] = rows
    return out, "repo cache data/cache/ooshunt/CRYPTO/*.csv (final bar may be a same-day snapshot; not a confirmed close)"


def compute_signal(series, f_date):
    """Score at signal date f_date close. Returns (score, mom, vol) or None."""
    dates = [d for d, _ in series]
    closes = [c for _, c in series]
    try:
        i = dates.index(f_date)
    except ValueError:
        return None
    if i < LOOKBACK + VOL_WIN:
        return None
    c_f = closes[i]
    c_90 = closes[i - LOOKBACK]
    mom = c_f / c_90 - 1.0
    win = closes[i - VOL_WIN:i]          # closes[-31:-1] relative to f
    vol = 0.0
    if len(win) >= 2:
        m = sum(win) / len(win)
        var = sum((x - m) ** 2 for x in win) / (len(win) - 1)
        vol = math.sqrt(var)
    if not (mom > 0 and vol > 0):
        return None
    return (mom / vol, mom, vol)


def main():
    fetch_errors = []
    source_data = None
    vintage = None
    for name, fn in (("yfinance", fetch_yfinance), ("binance", fetch_binance),
                     ("cache", fetch_cache_fallback)):
        try:
            source_data, vintage = fn()
            break
        except DataFetchError as e:
            fetch_errors.append(f"{name}: {e}")
        except Exception as e:  # noqa: BLE001
            fetch_errors.append(f"{name}: {e!r}")
    if source_data is None:
        sys.exit("FATAL: no data source reachable: " + "; ".join(fetch_errors))

    # ---- signal date: last completed Friday in the (union) calendar ----
    fridays = []
    for sym, rows in source_data.items():
        fridays.extend(d for d, _ in rows if d.weekday() == 4)
    f_date = max(fridays)

    # ---- score all symbols at f_date ----
    scored = []
    for sym in UNIVERSE:
        rows = source_data.get(sym)
        if not rows:
            continue
        res = compute_signal(rows, f_date)
        if res is None:
            continue
        score, mom, vol = res
        scored.append({"symbol": sym, "score": score, "mom": mom, "vol": vol})
    scored.sort(key=lambda x: x["score"], reverse=True)

    # ---- top-N positive-score names (all LONG) ----
    picks = scored[:TOP_N]

    # ---- entry Monday open / exit next Friday open ----
    # Signal Friday -> entry Monday (3 days later), exit Friday of the entry week (Mon+4).
    entry_date = f_date + datetime.timedelta(days=3)
    exit_date = entry_date + datetime.timedelta(days=4)

    positions = []
    for p in picks:
        positions.append({
            "symbol": p["symbol"],
            "side": "LONG",
            "score": round(p["score"], 6),
            "entry_ts": entry_date.isoformat(),
            "exit_ts": exit_date.isoformat(),
            "cost_bps_rt": COST_BPS_RT,
        })

    generated_at = datetime.datetime.now(TZ_UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    payload = {
        "generated_at": generated_at,
        "data_vintage": f"{vintage}; signal Friday {f_date.isoformat()} close; entry Monday {entry_date.isoformat()} open, exit Friday {exit_date.isoformat()} open",
        "positions": positions,
    }

    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
        f.write("\n")

    print(json.dumps({
        "output_path": OUT_PATH,
        "generated_at": generated_at,
        "data_vintage": payload["data_vintage"],
        "signal_friday": f_date.isoformat(),
        "entry": entry_date.isoformat(),
        "exit": exit_date.isoformat(),
        "positions": positions,
        "scored_all": scored,
        "source_errors": fetch_errors,
    }, indent=2))


if __name__ == "__main__":
    main()
