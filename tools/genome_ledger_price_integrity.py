#!/usr/bin/env python3
"""Price-integrity sweep over the pick ledgers in ``genome/data``.

Answers one question per ledger: *are the recorded entry prices actually the
market price at the recorded time?* A ledger whose prices are fabricated or
stale cannot be evidence for an edge no matter how good its PnL looks — that is
how ``closed_picks.json`` came to claim +2.51 %/trade on prices that match the
market 0.5–3.3 % of the time (see updates/2026-12-11-mega-mutation-stale-price-fix.md).

A price is consistent with the market when it is within 1 % of the bar close
OR inside the bar's [low, high] (1 % tolerance). The second case matters for
ledgers that record a spot price at an arbitrary intra-bar timestamp
(mutation_lab, momentum_scalp): the close includes price action AFTER the
timestamp, so a real quote can be several percent away from it while still
being inside the range the market actually traded in during that bar.

For every row it reports:

  within1%   share of entries within 1 % of the real close at that timestamp
  inbar      share of entries within 1 % of the close OR inside the bar range
  mad        mean absolute deviation from that close
  best_off   median offset (in bars before the signal bar) at which the
             recorded price best matches a real close — a systematic offset
             means a stale/reversed series rather than noise
  at_99      share of rows sitting exactly 99 bars back (the Bybit/KuCoin
             newest-first signature seen in closed_picks.json)

Read-only. Run:
    python3 tools/genome_ledger_price_integrity.py [--dir genome/data]

CI use: ``--fail-on-bad`` exits 2 when any ledger is PRICES_NOT_MARKET, so a
new ledger written by a broken provider order fails the job instead of being
read as evidence.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import statistics as st
import sys
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.crypto_bars import fetch_klines  # noqa: E402

# Bars are fetched at the ledger's own native interval. Comparing a 1h snapshot to
# a 4h close makes ~1.3 % of normal intra-bar drift look like a fake price — the
# false positive that made dna_winner_picks.json read PRICES_NOT_MARKET.
INTERVAL_MS = {
    "1h": 3600 * 1000,
    "2h": 2 * 3600 * 1000,
    "4h": 4 * 3600 * 1000,
    "1d": 24 * 3600 * 1000,
}
DEFAULT_INTERVAL = "4h"
BAR_MS = INTERVAL_MS[DEFAULT_INTERVAL]
PRICE_KEYS = ("entry_price", "entry", "entry_px", "price")
TIME_KEYS = ("timestamp", "opened_at", "created_at", "entry_time", "ts")
LIST_KEYS = ("picks", "closed_picks", "open_picks", "trades", "results")
LOOKBACK_BARS = 260
OFFSET_SIGNATURE = 99


def rows_of(obj) -> list[dict]:
    if isinstance(obj, list):
        return [r for r in obj if isinstance(r, dict)]
    if isinstance(obj, dict):
        for key in LIST_KEYS:
            if isinstance(obj.get(key), list):
                return [r for r in obj[key] if isinstance(r, dict)]
    return []


def pick_key(rows: list[dict], candidates: tuple[str, ...]) -> str | None:
    keys = set().union(*(set(r) for r in rows))
    for c in candidates:
        if c in keys:
            return c
    return None


def to_dt(value) -> dt.datetime | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return dt.datetime.fromtimestamp(float(value) / (1000.0 if value > 1e11 else 1.0),
                                         dt.timezone.utc)
    try:
        return dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def ledger_interval(obj) -> str:
    """The bar size the ledger recorded its prices at, from its own metadata."""
    meta = obj.get("metadata") if isinstance(obj, dict) else None
    iv = (meta or {}).get("interval") if isinstance(meta, dict) else None
    return iv if iv in INTERVAL_MS else DEFAULT_INTERVAL


def bars_for(symbol: str, start: dt.datetime, end: dt.datetime, cache: dict,
             interval: str = DEFAULT_INTERVAL) -> list[dict]:
    key = (symbol, interval, start.date(), end.date())
    if key in cache:
        return cache[key]
    step = INTERVAL_MS[interval]
    out: list[dict] = []
    cur, guard = int(start.timestamp() * 1000), 0
    while cur < int(end.timestamp() * 1000) and guard < 25:
        chunk = fetch_klines(symbol, interval, cur, int(end.timestamp() * 1000), limit=1000)
        if not chunk:
            break
        out.extend(chunk)
        nxt = chunk[-1]["timestamp"] + step
        if nxt <= cur:
            break
        cur, guard = nxt, guard + 1
    seen, dedup = set(), []
    for b in out:
        if b["timestamp"] not in seen:
            seen.add(b["timestamp"])
            dedup.append(b)
    cache[key] = dedup
    return dedup


def price_matches_bar(price: float, bar: dict, tol: float = 0.01) -> bool:
    """True when ``price`` is consistent with the market during ``bar``.

    A ledger row recorded at an arbitrary intra-bar timestamp (mutation_lab,
    momentum_scalp) stores a spot price, not the bar close. The bar's
    [low, high] is the range the market actually traded in during that bar, so
    a price inside it (with ``tol``) is a real quote even when it is far from
    the close - the close includes price action AFTER the timestamp. A price
    within ``tol`` of the close is accepted too (bar-aligned ledgers).
    """
    close = float(bar.get("close") or 0.0)
    if close > 0 and abs(price / close - 1.0) < tol:
        return True
    low, high = bar.get("low"), bar.get("high")
    if low is None or high is None:
        return False
    return float(low) * (1.0 - tol) <= price <= float(high) * (1.0 + tol)


def analyse(path: Path, cache: dict) -> dict | None:
    try:
        obj = json.load(open(path))
        rows = rows_of(obj)
    except Exception as exc:  # noqa: BLE001 — a broken ledger is a finding, not a crash
        return {"file": path.name, "error": str(exc)}
    interval = ledger_interval(obj)
    step = INTERVAL_MS[interval]
    if not rows:
        return None
    pkey = pick_key(rows, PRICE_KEYS)
    tkey = pick_key(rows, TIME_KEYS)
    if not pkey or not tkey or "symbol" not in set().union(*(set(r) for r in rows)):
        return None

    fresh = [(r, to_dt(r.get(tkey))) for r in rows]
    fresh = [(r, t) for r, t in fresh if t and isinstance(r.get(pkey), (int, float))]
    if not fresh:
        return {"file": path.name, "n_rows": len(rows), "n_usable": 0}

    t0 = min(t for _, t in fresh) - dt.timedelta(days=45)
    t1 = max(t for _, t in fresh) + dt.timedelta(days=2)

    within1, within_market, devs, offsets = [], [], [], []
    for r, t in fresh:
        bars = bars_for(str(r["symbol"]).upper(), t0, t1, cache, interval)
        if not bars:
            continue
        bt = (int(t.timestamp()) * 1000 // step) * step
        i = next((j for j, b in enumerate(bars) if b["timestamp"] == bt), None)
        if i is None:
            continue
        price = float(r[pkey])
        if not price:
            continue
        devs.append((price / bars[i]["close"] - 1.0) * 100.0)
        within1.append(abs(devs[-1]) < 1.0)
        # 2026-12-22: live-priced ledgers (mutation_lab, momentum_scalp) record
        # the spot price at an arbitrary intra-bar timestamp, not the bar close.
        # The containing bar's low/high IS the market range observed during
        # that bar, so a price inside it is a real quote even when it is far
        # from the close (which includes price action AFTER the timestamp).
        # Measured on 2026-12-22 data: mutation_lab 32/32 and momentum_scalp
        # 42/42 prices are inside their bar's [low, high] while the 4h close
        # matches only 26%/12%; on the known-bad closed_picks ledger only 5/44
        # sample rows fall inside the range, so STALE_99_BARS is unaffected.
        within_market.append(price_matches_bar(price, bars[i]))
        start = max(0, i - LOOKBACK_BARS)
        window = bars[start:i + 2]
        j = min(range(len(window)), key=lambda k: abs(window[k]["close"] / price - 1.0))
        offsets.append(i - (start + j))

    if not devs:
        return {"file": path.name, "n_rows": len(rows), "n_usable": 0}
    return {
        "file": path.name,
        "n_rows": len(rows),
        "interval": interval,
        "n_checked": len(devs),
        "within_1pct": round(100.0 * sum(within1) / len(within1), 1),
        "within_bar_range_pct": round(100.0 * sum(within_market) / len(within_market), 1),
        "mean_abs_dev_pct": round(st.mean(abs(d) for d in devs), 2),
        "median_best_offset_bars": st.median(offsets),
        "pct_at_offset_99": round(100.0 * Counter(offsets).get(OFFSET_SIGNATURE, 0) / len(offsets), 1),
        "verdict": _verdict(within_market, offsets),
    }


MIN_ROWS_FOR_VERDICT = 10


def _verdict(within1: list[bool], offsets: list[int]) -> str:
    # Two rows can "disagree" by a cent on a bar boundary and look fraudulent.
    # Below the threshold the honest answer is that there is not enough evidence.
    if len(within1) < MIN_ROWS_FOR_VERDICT:
        return "TOO_FEW_ROWS"
    share = sum(within1) / len(within1)
    if share >= 0.95:
        return "OK"
    if Counter(offsets).get(OFFSET_SIGNATURE, 0) / len(offsets) >= 0.20:
        return "STALE_99_BARS"
    if share >= 0.70:
        return "MINOR_DEVIATION"
    return "PRICES_NOT_MARKET"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=str(REPO_ROOT / "genome" / "data"))
    ap.add_argument("--out", default=str(REPO_ROOT / "reports" / "genome_ledger_price_integrity.json"))
    ap.add_argument("--fail-on-bad", action="store_true",
                    help="exit 2 when any ledger prices are not the market price")
    ap.add_argument("--baseline", default=str(REPO_ROOT / "tools" / "genome_price_integrity_baseline.json"),
                    help="JSON of {ledger: reason} accepted as already-defective history")
    args = ap.parse_args()

    baseline: dict = {}
    if args.fail_on_bad:
        try:
            baseline = json.load(open(args.baseline))
        except FileNotFoundError:
            baseline = {}

    cache: dict = {}
    results = []
    for path in sorted(Path(args.dir).glob("*.json")):
        r = analyse(path, cache)
        if r:
            results.append(r)

    if not results:
        print("no price-bearing ledgers found")
        if args.fail_on_bad:
            # A guard pointed at the wrong directory must not report green.
            print("FAIL-CLOSED: no price-bearing ledger found to check")
            return 3
        return 0

    print(f"{'file':44s} {'bar':>3s} {'rows':>5s} {'chk':>5s} {'<1%':>6s} {'inbar':>6s} {'mad%':>7s} {'off':>5s} {'@99':>6s}  verdict")
    for r in results:
        if "error" in r:
            print(f"{r['file']:44s} ERROR {r['error'][:60]}")
            continue
        if not r.get("n_checked"):
            print(f"{r['file']:44s} {r.get('interval', DEFAULT_INTERVAL):>3s} "
                  f"{r['n_rows']:5d} —     no usable rows")
            continue
        print(f"{r['file']:44s} {r['interval']:>3s} {r['n_rows']:5d} {r['n_checked']:5d} "
              f"{r['within_1pct']:5.1f}% {r.get('within_bar_range_pct', r['within_1pct']):5.1f}% "
              f"{r['mean_abs_dev_pct']:7.2f} "
              f"{r['median_best_offset_bars']:5.0f} {r['pct_at_offset_99']:5.1f}%  {r['verdict']}")

    bad = [r for r in results if r.get("verdict") in ("PRICES_NOT_MARKET", "STALE_99_BARS")]
    print(f"\n{len(bad)} ledger(s) hold prices that are not the market price at their timestamp.")
    for r in bad:
        tag = "  (baselined)" if r['file'] in baseline else ""
        print(f"  - {r['file']}: {r['within_1pct']}% within 1% of close, "
              f"{r.get('within_bar_range_pct', r['within_1pct'])}% inside the bar range, "
              f"median offset {r['median_best_offset_bars']:.0f} bars, "
              f"mad {r['mean_abs_dev_pct']}%{tag}")
    new_bad = [r for r in bad if r['file'] not in baseline]
    if baseline:
        print(f"  baseline accepts {len(baseline)} known-defective ledger(s); "
              f"{len(new_bad)} NEW defective ledger(s)")
    small = [r['file'] for r in results if r.get('verdict') == 'TOO_FEW_ROWS']
    if small:
        print(f"  ({len(small)} ledger(s) below {MIN_ROWS_FOR_VERDICT} rows: not judged)")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    json.dump(results, open(out, "w"), indent=1)
    print(f"written {out}")
    if not args.fail_on_bad:
        return 0
    if new_bad:
        return 2
    if not any(r.get("n_checked") for r in results):
        # Every ledger was unjudgeable — no bars fetched, or none usable. Exit 0
        # here would report a green guard that never looked at a price.
        blob = " ".join(str(r.get("error", "")) for r in results)
        if "451" in blob or "403" in blob:
            # Binance/others refuse US-hosted GitHub runners ("Unavailable For Legal
            # Reasons"). That is an environment limit, not a defective ledger, so it
            # must not paint the fleet red every week. The guard still fails closed on
            # a wrong --dir and still exits 2 on a genuinely bad ledger.
            print("::warning title=Price integrity guard skipped::bar providers refused this runner "
                  "(HTTP 451/403 geo-block); no ledger could be checked - not a data defect")
            return 0
        print("FAIL-CLOSED: no ledger could be checked (bar fetch unavailable)")
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
