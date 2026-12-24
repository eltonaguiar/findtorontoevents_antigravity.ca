#!/usr/bin/env python3
"""
Auto-shutdown monitor: checks rolling Sharpe + drawdown per source system.
Demotes to paper-only or raises alert when thresholds breach.

Gates (from Grok + Lopez de Prado standards):
  - Rolling Sharpe < 0.5 over last 30 trades → DEMOTE_TO_PAPER
  - Rolling drawdown > 20% → HARD_STOP
  - Win rate collapse: last-10 WR < 30% AND historical WR > 45% → ALERT

Run: python3 tools/auto_shutdown_monitor.py [--source mega_mutation] [--dry-run]
"""
from __future__ import annotations
import os, sys, json, argparse
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

import pymysql


def connect():
    from tools.db_env import get_stocks_creds
    creds = get_stocks_creds()
    creds.setdefault("cursorclass", pymysql.cursors.DictCursor)
    return pymysql.connect(**creds)


def rolling_sharpe(returns: list[float], window: int = 30) -> float:
    if len(returns) < window:
        return float("inf")  # not enough data
    recent = returns[-window:]
    import math
    n = len(recent)
    mean = sum(recent) / n
    if n < 2:
        return 0.0
    std = math.sqrt(sum((x - mean) ** 2 for x in recent) / (n - 1))
    if std == 0:
        return float("inf") if mean > 0 else 0.0
    return (mean / std) * math.sqrt(252)


# 2026-12-24: HARD_STOP fired on 28 of 47 sources (60%) because the drawdown
# ratio had a peak-cumulative-profit denominator, which goes to zero whenever a
# source's best cumulative PnL is small. Run 51543867993 printed
# "drawdown=50338% of cumulative profits" for alpha_engine_fast and 23 of 28
# flagged values exceeded 100% - a quantity with no upper bound cannot rank
# risk or support a 20% threshold. It was also backwards: alpha_engine scored
# 0.00 (no drawdown at all) while its compounded equity had fallen 81% from its
# peak, because a cumulative *sum* of returns can sit below its starting point
# for the whole sample without ever registering a peak-to-trough.
# The metric is now the standard peak-to-trough drawdown on the compounded
# equity curve: bounded to [0, 1], directly comparable across sources of any
# volatility, and what "drawdown > 20%" is normally taken to mean.
MIN_TRADES_FOR_HARD_STOP = 10


def max_drawdown_pct_of_equity(returns: list[float]) -> float:
    """Peak-to-trough drawdown of the compounded equity curve, as a fraction.

    E.g. 0.20 = equity fell 20% from its highest point. Bounded to [0, 1]:
    a total wipeout returns 1.0, never more. A trade returning <= -100% ends
    the curve (equity cannot go negative) and is treated as a full drawdown.
    """
    if not returns:
        return 0.0
    equity = 1.0
    peak = 1.0
    max_dd = 0.0
    for r in returns:
        equity *= (1.0 + r)
        if equity <= 0.0:
            return 1.0
        if equity > peak:
            peak = equity
        dd = (peak - equity) / peak
        if dd > max_dd:
            max_dd = dd
    return min(max_dd, 1.0)


# Deprecated alias kept for callers importing the old name. It now returns the
# bounded equity-curve drawdown, so the old name is a misnomer - use
# max_drawdown_pct_of_equity.
max_drawdown_pct_of_profits = max_drawdown_pct_of_equity


def check_source(cursor, source: str, last_n: int = 100) -> dict:
    cursor.execute(
        """SELECT pnl_pct, closed_at FROM trading_picks
           WHERE source_system=%s AND pnl_pct IS NOT NULL
           AND status IN ('LOST','SL_HIT','TP_HIT','WON','WIN','EXPIRED','LOSS')
           ORDER BY closed_at DESC LIMIT %s""",
        (source, last_n),
    )
    rows = cursor.fetchall()
    if not rows:
        return {"source": source, "status": "NO_DATA", "n": 0,
                "wr": 0.0, "last10_wr": 0.0, "rolling_sharpe": 0.0, "reasons": []}

    # pnl_pct is stored as percentage (11.13 = 11.13%), convert to fraction
    returns = [float(r["pnl_pct"]) / 100.0 for r in reversed(rows)]
    n = len(returns)
    wr = sum(1 for r in returns if r > 0) / n

    sharpe = rolling_sharpe(returns)

    last10 = returns[-10:] if len(returns) >= 10 else returns
    last10_wr = sum(1 for r in last10 if r > 0) / len(last10)

    mdd = max_drawdown_pct_of_equity(returns)

    verdict = "OK"
    reasons = []
    # 2026-12-12: HARD_STOP was unreachable. max_drawdown_pct_of_profits() was
    # defined but never called and mdd_pct_of_profits was hardcoded None, so
    # check_source() could only return OK / DEMOTE_TO_PAPER / ALERT / NO_DATA.
    # The workflow's "Fail CI if any HARD_STOP sources detected" grep therefore
    # could never fire - the strongest gate in this file was dead code.
    # 2026-12-24: also require MIN_TRADES_FOR_HARD_STOP closes. A 3-5 trade
    # sample can drop 20% from peak on noise alone (leveraged_etf_decay, n=3,
    # academic_tsmom_volscaled, n=5); failing CI on that is a false alarm, not
    # a risk signal.
    if mdd > 0.20 and n >= MIN_TRADES_FOR_HARD_STOP:
        verdict = "HARD_STOP"
        reasons.append(f"drawdown={mdd:.0%} of peak equity>20% (n={n})")
    if sharpe < 0.5 and n >= 30 and verdict != "HARD_STOP":
        verdict = "DEMOTE_TO_PAPER"
        reasons.append(f"rolling_sharpe={sharpe:.2f}<0.5")
    if last10_wr < 0.30 and wr > 0.45 and len(last10) >= 10:
        if verdict == "OK":
            verdict = "ALERT"
        reasons.append(f"wr_collapse last10={last10_wr:.0%} vs hist={wr:.0%}")

    return {
        "source": source,
        "status": verdict,
        "n": n,
        "wr": round(wr, 3),
        "last10_wr": round(last10_wr, 3),
        "rolling_sharpe": round(sharpe, 3),
        "max_drawdown_pct": round(mdd, 3),
        # Deprecated key, retained so existing JSON consumers keep working. It
        # carries the same bounded equity-curve drawdown as max_drawdown_pct.
        "mdd_pct_of_profits": round(mdd, 3),
        "reasons": reasons,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default=None, help="Single source to check (default: all >=50 trades)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    conn = connect()
    cur = conn.cursor()

    if args.source:
        sources = [args.source]
    else:
        cur.execute(
            """SELECT DISTINCT source_system FROM trading_picks
               WHERE pnl_pct IS NOT NULL AND status NOT IN ('OPEN','ABANDONED','ACTIVE')
               GROUP BY source_system HAVING COUNT(*)>=50"""
        )
        sources = [r["source_system"] for r in cur.fetchall()]

    results = [check_source(cur, s) for s in sources]
    results.sort(key=lambda x: {"HARD_STOP": 0, "DEMOTE_TO_PAPER": 1, "ALERT": 2, "OK": 3, "NO_DATA": 4}.get(x["status"], 5))

    if args.json:
        print(json.dumps(results, indent=2, default=str))
    else:
        problems = [r for r in results if r["status"] != "OK"]
        print(f"\nAuto-Shutdown Monitor — {len(sources)} sources checked")
        print(f"Problems: {len(problems)}\n")
        for r in results:
            icon = {"HARD_STOP": "🔴", "DEMOTE_TO_PAPER": "🟡", "ALERT": "🟠", "OK": "✅", "NO_DATA": "⚪"}.get(r["status"], "?")
            reasons_str = "; ".join(r.get("reasons", []))
            print(f"  {icon} {r['source']:<35} n={r['n']:>4} WR={r['wr']:.0%} last10_WR={r['last10_wr']:.0%} Sharpe={r['rolling_sharpe']:.2f} [{r['status']}]{' | '+reasons_str if reasons_str else ''}")

    conn.close()
    return results


if __name__ == "__main__":
    main()
