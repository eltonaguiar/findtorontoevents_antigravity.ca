#!/usr/bin/env python3
"""Costed, intrabar-honest re-resolution of the mega-mutation closed-picks ledger.

`genome/data/closed_picks.json` reports +2.51 %/trade, but every TP exit equals
`take_profit` to the cent and every SL exit equals `stop_loss` to the cent, with
no costs. This tool ignores those fills and re-walks real 4h bars:

  1. price integrity — is each recorded `entry_price` even the market price at
     its timestamp?
  2. costed re-run — entry at the next bar open + slippage, exit on the first
     intrabar TP/SL touch (same-bar ambiguity takes the loss, a gap through a
     level fills at the bar open), fees + slippage per side, 30-day timeout.

Both steps are read-only over the repo. Run:
    python3 tools/mega_mutation_costed_rerun.py
"""
from __future__ import annotations

import datetime as dt
import json
import math
import statistics as st
import sys
from collections import Counter, defaultdict
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.crypto_bars import fetch_klines  # noqa: E402

LEDGER = REPO_ROOT / "genome" / "data" / "closed_picks.json"
INTERVAL = "4h"
BAR_MS = 4 * 3600 * 1000
FEE_BPS = 5.0        # taker fee per side
SLIP_BPS = 5.0       # slippage per side
ROUND_COST = 2 * (FEE_BPS + SLIP_BPS) / 10000.0
MAX_HOLD_DAYS = 30


def ms(d: dt.datetime) -> int:
    return int(d.timestamp() * 1000)


def load_bars(symbol: str, start: dt.datetime, end: dt.datetime) -> list[dict]:
    """All bars in [start, end], paged 1000 at a time and de-duplicated."""
    out: list[dict] = []
    cur, guard = ms(start), 0
    while cur < ms(end) and guard < 25:
        chunk = fetch_klines(symbol, INTERVAL, cur, ms(end), limit=1000)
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
    return dedup


def price_integrity(picks: list[dict], bars: list[dict]) -> dict:
    """How far each recorded entry_price is from the real close at its timestamp."""
    idx = {b["timestamp"]: b["close"] for b in bars}
    devs = []
    for p in picks:
        t = dt.datetime.fromisoformat(p["timestamp"])
        close = idx.get((int(t.timestamp()) // 14400) * 14400 * 1000)
        if close:
            devs.append((p["entry_price"] / close - 1.0) * 100.0)
    if not devs:
        return {"n": 0}
    return {
        "n": len(devs),
        "mean_abs_dev_pct": round(st.mean(abs(d) for d in devs), 2),
        "within_1pct": round(100.0 * sum(1 for d in devs if abs(d) < 1.0) / len(devs), 1),
        "min_ratio": round(min(1 + d / 100 for d in devs), 3),
        "max_ratio": round(max(1 + d / 100 for d in devs), 3),
    }


def simulate(pick: dict, bars: list[dict]):
    """(net, gross, exit_reason, ambiguous) as fractions of notional, or None."""
    long_side = str(pick.get("direction", "LONG")).upper() != "SHORT"
    entry_ts = dt.datetime.fromisoformat(pick["timestamp"])
    tp, sl = float(pick["take_profit"]), float(pick["stop_loss"])
    horizon = ms(entry_ts + dt.timedelta(days=MAX_HOLD_DAYS))

    i0 = next((i for i, b in enumerate(bars) if b["timestamp"] > ms(entry_ts)), None)
    if i0 is None:
        return None
    entry_px = bars[i0]["open"] * (1 + (SLIP_BPS if long_side else -SLIP_BPS) / 10000.0)

    def retr(px: float) -> float:
        return (px / entry_px - 1.0) * (1.0 if long_side else -1.0)

    last_close = None
    for b in bars[i0:]:
        if b["timestamp"] > horizon:
            break
        last_close = b["close"]
        hi, lo = b["high"], b["low"]
        hit_sl = lo <= sl if long_side else hi >= sl
        hit_tp = hi >= tp if long_side else lo <= tp
        if hit_sl and hit_tp:
            gapped = b["open"] <= sl if long_side else b["open"] >= sl
            fill = b["open"] if gapped else sl
            return retr(fill) - ROUND_COST, retr(fill), "AMBIG_SL_FIRST", True
        if hit_sl:
            gapped = b["open"] <= sl if long_side else b["open"] >= sl
            return retr(b["open"] if gapped else sl) - ROUND_COST, \
                retr(b["open"] if gapped else sl), "SL", False
        if hit_tp:
            gapped = b["open"] >= tp if long_side else b["open"] <= tp
            return retr(b["open"] if gapped else tp) - ROUND_COST, \
                retr(b["open"] if gapped else tp), "TP", False
    if last_close is None:
        return None
    return retr(last_close) - ROUND_COST, retr(last_close), "TIMEOUT", False


def agg(rets: list[float]) -> dict:
    n = len(rets)
    if not n:
        return {}
    wins = [r for r in rets if r > 0]
    losses = [r for r in rets if r <= 0]
    gp = sum(wins)
    gl = abs(sum(losses))
    mean = sum(rets) / n
    sd = math.sqrt(sum((r - mean) ** 2 for r in rets) / (n - 1)) if n > 1 else 0.0
    return {
        "n": n,
        "win_rate": round(100.0 * len(wins) / n, 1),
        "avg_win_pct": round(100.0 * (sum(wins) / len(wins) if wins else 0.0), 3),
        "avg_loss_pct": round(100.0 * (sum(losses) / len(losses) if losses else 0.0), 3),
        "profit_factor": round(gp / gl, 2) if gl > 0 else None,
        "expectancy_pct": round(100.0 * mean, 3),
        "t_stat": round(mean / (sd / math.sqrt(n)), 1) if sd > 0 and n > 1 else None,
        "total_pct": round(100.0 * sum(rets), 1),
    }


def main() -> int:
    picks = json.load(open(LEDGER))
    print(f"ledger rows: {len(picks)}")

    t0 = min(dt.datetime.fromisoformat(p["timestamp"]) for p in picks) - dt.timedelta(days=2)
    t1 = max(dt.datetime.fromisoformat(p["timestamp"]) for p in picks) + dt.timedelta(
        days=MAX_HOLD_DAYS + 5)

    by_sym = defaultdict(list)
    for p in picks:
        by_sym[p["symbol"]].append(p)

    print("\n=== price integrity (recorded entry_price vs real 4h close) ===")
    results, missing = [], {}
    for sym, rows in sorted(by_sym.items()):
        bars = load_bars(sym, t0, t1)
        print(f"{sym:12s} bars={len(bars):5d} ", end="")
        print(json.dumps(price_integrity(rows, bars)))
        if not bars:
            missing[sym] = len(rows)
            continue
        for p in rows:
            r = simulate(p, bars)
            if r is None:
                missing[sym] = missing.get(sym, 0) + 1
                continue
            net, gross, reason, ambig = r
            results.append({"symbol": sym, "mutation": p.get("mutation_name"),
                            "net": net, "gross": gross, "exit": reason,
                            "ambiguous": ambig,
                            "ledger_pct": p.get("pnl_pct")})

    print(f"\n=== costed intrabar re-run (fee+slippage {ROUND_COST * 10000:.0f} bp round trip, "
          f"{MAX_HOLD_DAYS}d cap) ===")
    print("net     :", json.dumps(agg([r["net"] for r in results])))
    print("gross   :", json.dumps(agg([r["gross"] for r in results])))
    print("ledger  :", json.dumps(agg([r["ledger_pct"] / 100.0 for r in results
                                       if r["ledger_pct"] is not None])))
    print("exits   :", dict(Counter(r["exit"] for r in results)))
    if missing:
        print("unresolved:", missing)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
