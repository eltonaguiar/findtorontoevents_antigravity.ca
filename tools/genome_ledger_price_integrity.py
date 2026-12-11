#!/usr/bin/env python3
"""Price-integrity sweep over the pick ledgers in ``genome/data``.

Answers one question per ledger: *are the recorded entry prices actually the
market price at the recorded time?* A ledger whose prices are fabricated or
stale cannot be evidence for an edge no matter how good its PnL looks — that is
how ``closed_picks.json`` came to claim +2.51 %/trade on prices that match the
market 0.5–3.3 % of the time (see updates/2026-12-11-mega-mutation-stale-price-fix.md).

For every row it reports:

  within1%   share of entries within 1 % of the real 4h close at that timestamp
  mad        mean absolute deviation from that close
  best_off   median offset (in 4h bars before the signal bar) at which the
             recorded price best matches a real close — a systematic offset
             means a stale/reversed series rather than noise
  at_99      share of rows sitting exactly 99 bars back (the Bybit/KuCoin
             newest-first signature seen in closed_picks.json)

Read-only. Run:
    python3 tools/genome_ledger_price_integrity.py [--dir genome/data]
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

BAR_MS = 4 * 3600 * 1000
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


def bars_for(symbol: str, start: dt.datetime, end: dt.datetime, cache: dict) -> list[dict]:
    key = (symbol, start.date(), end.date())
    if key in cache:
        return cache[key]
    out: list[dict] = []
    cur, guard = int(start.timestamp() * 1000), 0
    while cur < int(end.timestamp() * 1000) and guard < 25:
        chunk = fetch_klines(symbol, "4h", cur, int(end.timestamp() * 1000), limit=1000)
        if not chunk:
            break
        out.extend(chunk)
        nxt = chunk[-1]["timestamp"] + BAR_MS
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


def analyse(path: Path, cache: dict) -> dict | None:
    try:
        rows = rows_of(json.load(open(path)))
    except Exception as exc:  # noqa: BLE001 — a broken ledger is a finding, not a crash
        return {"file": path.name, "error": str(exc)}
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

    within1, devs, offsets = [], [], []
    for r, t in fresh:
        bars = bars_for(str(r["symbol"]).upper(), t0, t1, cache)
        if not bars:
            continue
        bt = (int(t.timestamp()) // 14400) * 14400 * 1000
        i = next((j for j, b in enumerate(bars) if b["timestamp"] == bt), None)
        if i is None:
            continue
        price = float(r[pkey])
        if not price:
            continue
        devs.append((price / bars[i]["close"] - 1.0) * 100.0)
        within1.append(abs(devs[-1]) < 1.0)
        start = max(0, i - LOOKBACK_BARS)
        window = bars[start:i + 2]
        j = min(range(len(window)), key=lambda k: abs(window[k]["close"] / price - 1.0))
        offsets.append(i - (start + j))

    if not devs:
        return {"file": path.name, "n_rows": len(rows), "n_usable": 0}
    return {
        "file": path.name,
        "n_rows": len(rows),
        "n_checked": len(devs),
        "within_1pct": round(100.0 * sum(within1) / len(within1), 1),
        "mean_abs_dev_pct": round(st.mean(abs(d) for d in devs), 2),
        "median_best_offset_bars": st.median(offsets),
        "pct_at_offset_99": round(100.0 * Counter(offsets).get(OFFSET_SIGNATURE, 0) / len(offsets), 1),
        "verdict": _verdict(within1, offsets),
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
    args = ap.parse_args()

    cache: dict = {}
    results = []
    for path in sorted(Path(args.dir).glob("*.json")):
        r = analyse(path, cache)
        if r:
            results.append(r)

    if not results:
        print("no price-bearing ledgers found")
        return 0

    print(f"{'file':44s} {'rows':>5s} {'chk':>5s} {'<1%':>6s} {'mad%':>7s} {'off':>5s} {'@99':>6s}  verdict")
    for r in results:
        if "error" in r:
            print(f"{r['file']:44s} ERROR {r['error'][:60]}")
            continue
        if not r.get("n_checked"):
            print(f"{r['file']:44s} {r['n_rows']:5d} —     no usable rows")
            continue
        print(f"{r['file']:44s} {r['n_rows']:5d} {r['n_checked']:5d} "
              f"{r['within_1pct']:5.1f}% {r['mean_abs_dev_pct']:7.2f} "
              f"{r['median_best_offset_bars']:5.0f} {r['pct_at_offset_99']:5.1f}%  {r['verdict']}")

    bad = [r for r in results if r.get("verdict") in ("PRICES_NOT_MARKET", "STALE_99_BARS")]
    print(f"\n{len(bad)} ledger(s) hold prices that are not the market price at their timestamp.")
    for r in bad:
        print(f"  - {r['file']}: {r['within_1pct']}% within 1%, median offset "
              f"{r['median_best_offset_bars']:.0f} bars, mad {r['mean_abs_dev_pct']}%")
    small = [r['file'] for r in results if r.get('verdict') == 'TOO_FEW_ROWS']
    if small:
        print(f"  ({len(small)} ledger(s) below {MIN_ROWS_FOR_VERDICT} rows: not judged)")
    out = REPO_ROOT / "reports" / "genome_ledger_price_integrity.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    json.dump(results, open(out, "w"), indent=1)
    print(f"written {out.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
