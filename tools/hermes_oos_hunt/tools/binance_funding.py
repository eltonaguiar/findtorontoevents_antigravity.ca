#!/usr/bin/env python3
"""Binance USDⓈ-M futures funding-rate probe (keyless).

Queries the public GET /fapi/v1/premiumIndex endpoint for the OOS hunt's
crypto universe (BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT) and prints per-symbol
lastFundingRate / nextFundingTime (epoch ms) / time. Writes the same data
as JSON to evidence/funding_probe.json (next to this tool's parent dir).

Run:  python tools/binance_funding.py   (no API key required)
"""
import json
import os
import sys

try:
    import requests
except ImportError:  # pragma: no cover
    requests = None

ENDPOINT = "https://fapi.binance.com/fapi/v1/premiumIndex"
SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT"]
TIMEOUT = 15


def fetch_one(sym):
    """Return {symbol, lastFundingRate, nextFundingTime, time} for one symbol."""
    if requests is not None:
        resp = requests.get(ENDPOINT, params={"symbol": sym}, timeout=TIMEOUT)
        if resp.status_code != 200:
            raise RuntimeError("HTTP %s" % resp.status_code)
        row = resp.json()
    else:
        import urllib.parse
        import urllib.request
        url = ENDPOINT + "?" + urllib.parse.urlencode({"symbol": sym})
        with urllib.request.urlopen(url, timeout=TIMEOUT) as resp:
            if resp.status != 200:
                raise RuntimeError("HTTP %s" % resp.status)
            row = json.loads(resp.read().decode("utf-8"))
    return {
        "symbol": row["symbol"],
        "lastFundingRate": row["lastFundingRate"],
        "nextFundingTime": row["nextFundingTime"],
        "time": row["time"],
    }


def main():
    out = []
    for sym in SYMBOLS:
        try:
            rec = fetch_one(sym)
            print("%s lastFundingRate=%s nextFundingTime=%s time=%s"
                  % (rec["symbol"], rec["lastFundingRate"],
                     rec["nextFundingTime"], rec["time"]))
            out.append(rec)
        except Exception as exc:
            print("ERROR %s: %s" % (sym, exc), file=sys.stderr)
            out.append({"symbol": sym, "error": str(exc)})

    ev_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "..", "evidence")
    os.makedirs(ev_dir, exist_ok=True)
    ev_path = os.path.join(ev_dir, "funding_probe.json")
    with open(ev_path, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print("wrote %s" % ev_path)


if __name__ == "__main__":
    main()
