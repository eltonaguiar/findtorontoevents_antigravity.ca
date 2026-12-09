#!/usr/bin/env python3
"""Fail when a published class-benchmark panel changes PRICE BASIS.

Every published class panel is a buy-and-hold baseline in
``docs/strategy_hub/class_benchmarks/``. Two panels on different bases are not
comparable: a dividend-adjusted series (yfinance ``auto_adjust=True``) compounds
dividends into the price, so the same instrument over the same window
annualises ~1-3 pp/yr higher than its price-only twin.

That is not hypothetical. On 2026-12-09 the IWC panel was the ONE adjusted panel
among seven (first close 39.467827 on 2005-08-16 instead of 49.84), because it
had been rebuilt from a local fetch while the pipeline's own refresh
(``tools/cron_explore_strategies.py``) uses ``auto_adjust=False``. The PC-09
anchor was pinned to the adjusted value (10.7%/yr vs 9.41 price-only), so every
regen produced 9.4, ``tools/ci_anchor_gate.py`` refused it, and the published hub
froze at 2026-12-08T12:15:39Z while the runs reported success.

A basis change moves the FIRST bar of the series, which is why this gate pins it:
``tools/class_panel_pins.json`` records each panel's first date, first close and
row count. An unpinned panel is also a failure - a new class panel must be
declared deliberately, with the basis named.

Usage:
    python3 tools/check_class_panel_pins.py            # gate (exit 1 on drift)
    python3 tools/check_class_panel_pins.py --update    # re-pin (deliberate act)
"""

import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PANEL_DIR = os.path.join(ROOT, "docs", "strategy_hub", "class_benchmarks")
PIN_FILE = os.path.join(HERE, "class_panel_pins.json")


def load_pins(path=PIN_FILE):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def panel_first_row(path):
    with open(path, encoding="utf-8", newline="") as fh:
        rd = csv.DictReader(fh)
        first = next(rd)
        n = 1 + sum(1 for _ in rd)
    date = (first.get("Date") or first.get("date") or "")[:10]
    close = first.get("Close") or first.get("close")
    return date, float(close), n


def scan(panel_dir=PANEL_DIR, pins_doc=None):
    """Return (reports, failures). Pure read: never writes."""
    pins_doc = pins_doc or load_pins()
    pins = pins_doc.get("panels") or {}
    tol = float(pins_doc.get("tolerance_pct") or 0.5) / 100.0
    on_disk = sorted(f for f in os.listdir(panel_dir) if f.endswith("_1d.csv"))
    reports, failures = [], []
    for name in on_disk:
        date, close, n = panel_first_row(os.path.join(panel_dir, name))
        pin = pins.get(name)
        if pin is None:
            failures.append("%s: unpinned panel (declare it in tools/class_panel_pins.json "
                            "with its basis)" % name)
            continue
        if date != pin["first_date"]:
            failures.append("%s: first date %s != pinned %s (window or series changed)"
                            % (name, date, pin["first_date"]))
        pc = float(pin["first_close"])
        if pc <= 0 or abs(close - pc) / pc > tol:
            failures.append("%s: first close %.6f != pinned %.6f (>%.2f%% off) - a price-BASIS "
                            "change (price-only vs dividend-adjusted) looks exactly like this"
                            % (name, close, pc, tol * 100))
        reports.append({"panel": name, "first_date": date, "first_close": close,
                        "pinned_close": pc, "rows": n, "pinned_rows": pin.get("rows")})
    for name in sorted(set(pins) - set(on_disk)):
        failures.append("%s: pinned but missing from %s" % (name, panel_dir))
    return reports, failures


def main(argv):
    update = "--update" in argv
    reports, failures = scan()
    if update:
        doc = load_pins()
        doc["panels"] = {r["panel"]: {"first_date": r["first_date"],
                                      "first_close": round(r["first_close"], 6),
                                      "rows": r["rows"]} for r in reports}
        with open(PIN_FILE, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(doc, fh, indent=2)
            fh.write("\n")
        print("re-pinned %d panel(s) in %s" % (len(reports), PIN_FILE))
        return 0
    print("class panel basis: %s" % load_pins().get("basis"))
    for r in reports:
        print("  %-16s %s first close %12.6f (pinned %.6f) %5d rows"
              % (r["panel"], r["first_date"], r["first_close"], r["pinned_close"], r["rows"]))
    if failures:
        print("\nBASIS DRIFT:")
        for f in failures:
            print("  FAIL " + f)
        return 1
    print("PASS: every published class panel matches its pinned basis")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
