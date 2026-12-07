"""Fetch TradingView technical analysis ratings for tracked symbols."""

try:
    from tradingview_ta import TA_Handler, Interval
    _HAS_TV_TA = True
except ImportError:
    _HAS_TV_TA = False
    print("WARNING: tradingview-ta not installed. Run: pip install tradingview-ta")

from signal_recorder.db import get_db, log_signal

CRYPTO_SYMBOLS = {
    "BTCUSDT": {"screener": "crypto", "exchange": "BINANCE"},
    "ETHUSDT": {"screener": "crypto", "exchange": "BINANCE"},
    "SOLUSDT": {"screener": "crypto", "exchange": "BINANCE"},
    "BNBUSDT": {"screener": "crypto", "exchange": "BINANCE"},
    "XRPUSDT": {"screener": "crypto", "exchange": "BINANCE"},
    "DOGEUSDT": {"screener": "crypto", "exchange": "BINANCE"},
    "ADAUSDT": {"screener": "crypto", "exchange": "BINANCE"},
    "AVAXUSDT": {"screener": "crypto", "exchange": "BINANCE"},
    "LINKUSDT": {"screener": "crypto", "exchange": "BINANCE"},
    "DOTUSDT": {"screener": "crypto", "exchange": "BINANCE"},
    # MATIC was renamed to POL (Polygon migration); the old ticker is delisted
    # on BINANCE, so every timeframe raised "Exchange or symbol not found" while
    # the recorder still exited green.
    "POLUSDT": {"screener": "crypto", "exchange": "BINANCE"},
    "SUIUSDT": {"screener": "crypto", "exchange": "BINANCE"},
}

FOREX_SYMBOLS = {
    "EURUSD": {"screener": "forex", "exchange": "FX_IDC"},
    "GBPUSD": {"screener": "forex", "exchange": "FX_IDC"},
    "USDJPY": {"screener": "forex", "exchange": "FX_IDC"},
    "AUDUSD": {"screener": "forex", "exchange": "FX_IDC"},
}

STOCK_SYMBOLS = {
    "SPY": {"screener": "america", "exchange": "AMEX"},
    "QQQ": {"screener": "america", "exchange": "NASDAQ"},
    "AAPL": {"screener": "america", "exchange": "NASDAQ"},
    "TSLA": {"screener": "america", "exchange": "NASDAQ"},
}

RECOMMENDATION_MAP = {
    "STRONG_BUY":  ("BUY", 0.95),
    "BUY":         ("BUY", 0.70),
    "NEUTRAL":     ("NEUTRAL", 0.50),
    "SELL":        ("SELL", 0.70),
    "STRONG_SELL": ("SELL", 0.95),
}


def fetch_tv_technicals(batch_id=None):
    if not _HAS_TV_TA:
        return {"error": "tradingview-ta not installed"}

    conn = get_db()
    stats = {"symbols_checked": 0, "signals_logged": 0, "errors": [],
             "unresolved_symbols": []}
    failures_by_symbol: dict[str, int] = {}
    all_symbols = {**CRYPTO_SYMBOLS, **FOREX_SYMBOLS, **STOCK_SYMBOLS}

    # Build timeframes dict inside function (only when library is available)
    timeframes = {
        "1h": Interval.INTERVAL_1_HOUR,
        "4h": Interval.INTERVAL_4_HOURS,
        "1d": Interval.INTERVAL_1_DAY,
        "1w": Interval.INTERVAL_1_WEEK,
    }

    for symbol, info in all_symbols.items():
        for tf_name, tf_interval in timeframes.items():
            try:
                handler = TA_Handler(
                    symbol=symbol,
                    screener=info["screener"],
                    exchange=info["exchange"],
                    interval=tf_interval,
                )
                analysis = handler.get_analysis()
                rec = analysis.summary.get("RECOMMENDATION", "NEUTRAL")
                signal, strength = RECOMMENDATION_MAP.get(rec, ("NEUTRAL", 0.50))

                extra = {
                    "recommendation": rec,
                    "buy_count": analysis.summary.get("BUY", 0),
                    "sell_count": analysis.summary.get("SELL", 0),
                    "neutral_count": analysis.summary.get("NEUTRAL", 0),
                    "rsi": analysis.indicators.get("RSI"),
                    "macd": analysis.indicators.get("MACD.macd"),
                    "ema20": analysis.indicators.get("EMA20"),
                    "sma50": analysis.indicators.get("SMA50"),
                    "close": analysis.indicators.get("close"),
                }
                price = analysis.indicators.get("close")

                db_symbol = symbol if symbol.endswith("USDT") else symbol
                system_id = f"tv_tech_{tf_name}"
                log_signal(
                    conn, system_id=system_id, symbol=db_symbol,
                    signal=signal, strength=strength,
                    price_at_signal=price,
                    extra=extra, batch_id=batch_id,
                )
                stats["signals_logged"] += 1
            except Exception as e:
                stats["errors"].append(f"{symbol}/{tf_name}: {e}")
                failures_by_symbol[symbol] = failures_by_symbol.get(symbol, 0) + 1

        stats["symbols_checked"] += 1

    # A symbol that fails on EVERY timeframe does not resolve at all (delisted,
    # renamed, or wrong exchange). That is not transient and must not be
    # reported as a successful run.
    stats["unresolved_symbols"] = [
        sym for sym, n in failures_by_symbol.items() if n == len(timeframes)
    ]
    conn.close()
    return stats


def exit_code_for(stats: dict) -> int:
    """Return 1 when the run must not be reported as successful.

    This script used to always exit 0, so a delisted symbol looked identical to
    a healthy one and a run that recorded nothing looked healthy too: the two
    conditions worth an alert were the two that stayed silent. Kept as a pure
    function so the decision is testable without a subprocess.
    """
    failed = False
    unresolved = stats.get("unresolved_symbols") or []
    if unresolved:
        print("SYMBOL_UNRESOLVED: no timeframe resolved for: " + ", ".join(unresolved))
        failed = True
    if stats.get("signals_logged", 0) == 0:
        print("NO_SIGNALS_RECORDED: the recorder logged zero signals")
        failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    import sys

    stats = fetch_tv_technicals()
    print(f"Symbols checked: {stats['symbols_checked']}")
    print(f"Signals logged: {stats['signals_logged']}")
    if stats["errors"]:
        print(f"Errors ({len(stats['errors'])}):")
        for e in stats["errors"]:
            print(f"  {e}")

    sys.exit(exit_code_for(stats))
