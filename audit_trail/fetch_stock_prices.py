"""Fetch stock prices server-side and write to JSON for dashboard consumption.
Run in CI where there's no CORS restriction."""
import json
import os
import sys
import time


def fetch_prices(symbols):
    """Fetch stock prices using yfinance (no API key needed, no CORS)."""
    prices = {}
    try:
        import yfinance as yf
        # Batch fetch - yfinance handles this efficiently
        tickers = yf.Tickers(' '.join(symbols))
        for sym in symbols:
            try:
                t = tickers.tickers.get(sym)
                if t:
                    info = t.fast_info
                    p = getattr(info, 'last_price', None) or getattr(info, 'previous_close', None)
                    if p and p > 0:
                        prices[sym] = round(float(p), 2)
            except Exception:
                pass
    except ImportError:
        print("yfinance not available, trying requests fallback")

    # Fallback for missing symbols: FMP API (server-side, no CORS issue)
    # API key is read from the environment — never hardcode credentials in source.
    fmp_api_key = os.getenv("FMP_API_KEY", "")
    missing = [s for s in symbols if s not in prices]
    if missing and fmp_api_key:
        try:
            import requests
            for i in range(0, len(missing), 5):
                batch = missing[i:i+5]
                for sym in batch:
                    try:
                        r = requests.get(
                            f"https://financialmodelingprep.com/stable/profile?symbol={sym}&apikey={fmp_api_key}",
                            timeout=10
                        )
                        if r.status_code == 200:
                            data = r.json()
                            if isinstance(data, list) and data:
                                prices[data[0].get('symbol', sym)] = data[0].get('price', 0)
                            elif isinstance(data, dict) and data.get('price'):
                                prices[sym] = data['price']
                    except Exception:
                        pass
                time.sleep(1)  # rate limit protection
        except ImportError:
            pass

    return prices


# `picks` in dashboard_payload.json is a DICT, not a list. These are the
# sections that actually carry pick rows. The legacy top-level
# `active_picks` / `closed_picks` keys do NOT exist in the current payload.
PICKS_SECTIONS = ('active', 'active_raw', 'recent_closed')


def _warn(msg):
    """Loud, greppable warning. This script's output is the only signal CI has."""
    print(f"WARN: {msg}", file=sys.stderr)


def _is_stock_symbol(sym, ac):
    """Membership rule for the stock-price fetcher.

    Deliberately unchanged by the picks-dict fix — this PR corrects how picks
    are READ, not which symbols are routed to the stock fetcher.
    """
    return ac in ('equity', 'stock', 'etf', 'futures') or bool(
        sym and not sym.endswith('USDT') and '-USD' not in sym
        and len(sym) <= 5 and sym.isalpha()
    )


def collect_pick_symbols(payload, warn=_warn):
    """Collect stock symbols from the pick sections of a dashboard payload.

    Returns (symbols, report), where `report` maps a section name to
    {'rows': rows seen, 'added': new symbols contributed by that section}.

    Before this fix the reader walked `active_picks` / `closed_picks` / `picks`
    as if each were a list of picks. `picks` is a dict, so every section
    contributed 0 symbols and only the hardcoded ticker list was ever priced.
    """
    symbols = set()
    report = {}

    if not isinstance(payload, dict):
        warn(f"dashboard payload is {type(payload).__name__}, expected dict — "
             "no pick symbols collected")
        return symbols, report

    picks = payload.get('picks')
    if picks is None:
        warn("dashboard payload has no 'picks' key — no pick symbols collected")
        return symbols, report
    if not isinstance(picks, dict):
        warn(f"payload['picks'] is {type(picks).__name__}, expected dict — "
             "no pick symbols collected (payload schema changed?)")
        return symbols, report

    for section in PICKS_SECTIONS:
        rows = picks.get(section)
        if not isinstance(rows, list):
            warn(f"picks.{section} is {type(rows).__name__}, expected list — "
                 "section contributes 0 symbols")
            report[section] = {'rows': 0, 'added': 0}
            continue
        before = len(symbols)
        for pick in rows:
            if not isinstance(pick, dict):
                continue
            sym = pick.get('symbol') or ''
            ac = (pick.get('asset_class') or '').lower()
            if _is_stock_symbol(sym, ac):
                symbols.add(sym)
        report[section] = {'rows': len(rows), 'added': len(symbols) - before}

    return symbols, report


def main(payload_path=None, output_path=None):
    # Collect all unique stock symbols from dashboard data
    symbols = set()
    report = {}

    # Read dashboard_payload.json for pick symbols
    if payload_path is None:
        payload_path = os.path.join(os.path.dirname(__file__), 'data', 'dashboard_payload.json')
    if not os.path.exists(payload_path):
        _warn(f"dashboard payload not found at {payload_path} — "
              "only the hardcoded ticker list will be fetched")
    else:
        with open(payload_path) as f:
            payload = json.load(f)
        pick_symbols, report = collect_pick_symbols(payload)
        symbols.update(pick_symbols)
        rows_total = 0
        for section in PICKS_SECTIONS:
            entry = report.get(section, {'rows': 0, 'added': 0})
            rows_total += entry['rows']
            print(f"  picks.{section}: {entry['rows']} rows -> {entry['added']} new stock symbols")
        print(f"Collected {len(pick_symbols)} unique stock symbols "
              f"from {rows_total} pick rows in {payload_path}")
        if not pick_symbols:
            _warn(f"ZERO stock symbols collected from {rows_total} pick rows in {payload_path}. "
                  "The picks reader is broken — only the hardcoded tickers will be priced, "
                  "so non-crypto pick rows will carry stale or absent prices.")

    # Also add known goldmine + smart money symbols
    known = [
        'AAPL', 'MSFT', 'GOOGL', 'GOOG', 'AMZN', 'NVDA', 'TSLA', 'META', 'JPM', 'V',
        'JNJ', 'UNH', 'XOM', 'BAC', 'NFLX', 'CAT', 'MCD', 'WMT', 'ADBE', 'NKE',
        'KO', 'LIN', 'IBM', 'AMT', 'CRM', 'PLD', 'ABBV', 'PEP', 'MS', 'GS',
        'SLB', 'RTX', 'COST', 'SCHW', 'LLY', 'UPS', 'ORCL', 'WFC', 'AVGO', 'HON',
        'SO', 'HD', 'DIS', 'BA', 'PG', 'COP', 'CSCO', 'AMD', 'CVX', 'NEE',
        'GE', 'PFE', 'MRK', 'SPY', 'QQQ', 'IWM', 'XLE', 'XLF', 'GLD', 'SLV', 'HYG',
    ]
    symbols.update(known)

    symbols = sorted(symbols)
    print(f"Fetching prices for {len(symbols)} stock symbols...")

    prices = fetch_prices(symbols)
    print(f"Got {len(prices)}/{len(symbols)} prices")

    # Write to JSON
    output = {
        'prices': prices,
        'updated_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'count': len(prices),
    }

    output_path = output_path or os.path.join(
        os.path.dirname(__file__), 'data', 'stock_prices.json')
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    tmp_path = f"{output_path}.tmp"
    with open(tmp_path, 'w', encoding='utf-8') as f:
        json.dump(output, f, indent=2, sort_keys=True)
        f.write('\n')
    os.replace(tmp_path, output_path)
    print(f"Written to {output_path}")


if __name__ == '__main__':
    main()
