#!/usr/bin/env python3
"""verify_tracker.py - Check R7 prediction tracker falsifiers at horizon.

Usage:
    python verify_tracker.py tracker.json prices.json

    prices.json format:
    {
        "SPY": 740.00,
        "BTC-USD": 45000.00,
        ...
    }

    Only symbols relevant to the rubric are needed; missing keys yield UNCHECKED.

Output: Prints JSON array of per-class results to stdout.
"""

import json
import sys
import os


def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def check_class(cls, prices):
    """Return (class_name, status, detail) based on rubric and horizon prices."""
    name = cls["class"]
    falsifier = cls["falsifier"]
    rubric_item = None

    # --- CRYPTO ---
    if name == "CRYPTO":
        close_12_04 = prices.get("BTC-USD_12_04")
        close_12_10 = prices.get("BTC-USD")
        if close_12_04 is None or close_12_10 is None:
            return (name, "UNCHECKED", "missing BTC-USD price(s)")
        if close_12_10 <= close_12_04:
            return (name, "FALSIFIED", f"BTC-USD 12/10 close {close_12_10} <= 12/04 close {close_12_04}")
        return (name, "SURVIVED", f"BTC-USD 12/10 close {close_12_10} > 12/04 close {close_12_04}")

    # --- EQUITY ---
    if name == "EQUITY":
        spy = prices.get("SPY")
        if spy is None:
            return (name, "UNCHECKED", "missing SPY price")
        if spy < 734.94:
            return (name, "FALSIFIED", f"SPY {spy} < 734.94 stop")
        return (name, "SURVIVED", f"SPY {spy} >= 734.94 stop")

    # --- ETF ---
    if name == "ETF":
        spy = prices.get("SPY")
        qqq = prices.get("QQQ")
        xlk = prices.get("XLK")
        if any(p is None for p in [spy, qqq, xlk]):
            return (name, "UNCHECKED", "missing one or more of SPY/QQQ/XLK")
        net = ((spy / 728.08 - 1) + (qqq / prices.get("QQQ_baseline", qqq) - 1) +
               (xlk / prices.get("XLK_baseline", xlk) - 1)) / 3
        if net < 0:
            return (name, "FALSIFIED", f"Top-3 basket net {net:+.4f} negative")
        return (name, "SURVIVED", f"Top-3 basket net {net:+.4f} positive")

    # --- BOND ---
    if name == "BOND":
        hyg = prices.get("HYG")
        ief = prices.get("IEF")
        if hyg is None or ief is None:
            return (name, "UNCHECKED", "missing HYG or IEF")
        hyg_baseline = 76.35
        if hyg < hyg_baseline:
            return (name, "FALSIFIED", f"HYG {hyg} < baseline {hyg_baseline} (negative 5d)")
        spread_narrow = (hyg / ief) - (hyg_baseline / 90.88)
        if spread_narrow < -0.005:
            return (name, "FALSIFIED", f"HYG-IEF spread narrowed >0.5% ({spread_narrow:+.4f})")
        return (name, "SURVIVED", f"HYG >= baseline, spread within bounds")

    # --- FOREX ---
    if name == "FOREX":
        eurusd = prices.get("EURUSD=X")
        gbpusd = prices.get("GBPUSD=X")
        if eurusd is None:
            return (name, "UNCHECKED", "missing EURUSD=X")
        # Simplified z-score check; full check requires 200d history
        baseline = 1.0813
        sigma_approx = 0.01  # approximate daily 1σ for EURUSD
        if abs(eurusd - baseline) > 1.5 * sigma_approx:
            return (name, "FALSIFIED", f"EURUSD=X {eurusd} deviates >1.5σ from baseline {baseline}")
        if gbpusd is not None and abs(gbpusd - 1.27) > 1.5 * 0.008:
            return (name, "FALSIFIED", f"GBPUSD=X {gbpusd} deviates >1.5σ")
        return (name, "SURVIVED", f"EURUSD=X within 1.5σ band")

    # --- COMMODITY ---
    if name == "COMMODITY":
        ng = prices.get("NG=F")
        cl = prices.get("CL=F")
        if ng is None or cl is None:
            return (name, "UNCHECKED", "missing NG=F or CL=F")
        reasons = []
        if ng < 3.00:
            reasons.append(f"NG=F {ng} < 3.00")
        if cl < 78.00:
            reasons.append(f"CL=F {cl} < 78.00")
        if reasons:
            return (name, "FALSIFIED", "; ".join(reasons))
        return (name, "SURVIVED", f"NG=F {ng} >= 3.00, CL=F {cl} >= 78.00")

    # --- FUTURES ---
    if name == "FUTURES":
        ng = prices.get("NG=F")
        if ng is None:
            return (name, "UNCHECKED", "missing NG=F")
        if ng < 3.30:
            return (name, "FALSIFIED", f"NG=F {ng} < 3.30 (donchian lower)")
        return (name, "SURVIVED", f"NG=F {ng} >= 3.30")

    # --- PENNY ---
    if name == "PENNY":
        # Requires strategy log cross-check; price-only cannot verify
        return (name, "UNCHECKED", "requires strategy-log cross-check (PC-11 entry/trade data)")

    # --- OPTIONS ---
    if name == "OPTIONS":
        vxx = prices.get("VXX")
        if vxx is None:
            return (name, "UNCHECKED", "missing VXX")
        if vxx > 21.50:
            return (name, "FALSIFIED", f"VXX {vxx} > 21.50")
        return (name, "SURVIVED", f"VXX {vxx} <= 21.50")

    # --- MEMECOIN ---
    if name == "MEMECOIN":
        doge = prices.get("DOGE-USD")
        if doge is None:
            return (name, "UNCHECKED", "missing DOGE-USD")
        if doge < 0.0505:
            return (name, "FALSIFIED", f"DOGE-USD {doge} < 0.0505 stop")
        return (name, "SURVIVED", f"DOGE-USD {doge} >= 0.0505")

    return (name, "UNCHECKED", "unknown class")


def main():
    if len(sys.argv) != 3:
        print("Usage: python verify_tracker.py <tracker.json> <prices.json>", file=sys.stderr)
        sys.exit(1)

    tracker = load_json(sys.argv[1])
    prices = load_json(sys.argv[2])

    results = []
    for cls in tracker["classes"]:
        name, status, detail = check_class(cls, prices)
        results.append({
            "class": name,
            "status": status,
            "detail": detail,
            "prediction": cls["prediction"],
            "falsifier": cls["falsifier"]
        })

    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
