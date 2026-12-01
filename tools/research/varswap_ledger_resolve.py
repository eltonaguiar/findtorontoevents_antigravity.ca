#!/usr/bin/env python3
"""Resolve the pending variance-swap and put-spread ledger rows at their expiry.

Both rows were written 2026-11-30 with `expiry: 2026-12-31`. Until that close prints, they cannot be
settled and this script says so rather than inventing a mark. What it does now is make the settlement
a one-command job that cannot silently go wrong:

  * refuses to settle a row whose expiry is in the future;
  * **asserts the price series actually covers the expiry date** — `vrp_forward.fetch` returns the
    cached CSV without any freshness check, so on 2026-12-31 a naive run would settle against prices
    that stop at 2026-10-30 and produce a wrong window with no error;
  * `--refresh` re-downloads and rewrites the cache, bypassing the stale file;
  * `--selftest` replays elapsed months through the settlement maths and checks it reproduces the
    sealed engine's own `var_swap_trades` output exactly, so the arithmetic is verified before it is
    ever applied to a live row.

Settlement rules
  variance swap : RV = rv_close(px, as_of, expiry)  (the engine's own function, not a reimplementation)
                  pi = (K_eff^2 - RV) / (2*K_eff)     per unit vega, decimal vol
                  pnl_usd = pi * vega_notional ;  ret = pi / (1.5*K_eff) per posted capital
  put spread    : intrinsic = max(0, K_short - S) - max(0, K_long - S)
                  pnl_usd_per_spread = net_credit_usd_per_spread - 100*intrinsic
                  ret = pnl / capital_usd_per_spread

Usage
  python3 tools/research/varswap_ledger_resolve.py --selftest
  python3 tools/research/varswap_ledger_resolve.py --dry-run
  python3 tools/research/varswap_ledger_resolve.py --refresh        # on/after 2026-12-31
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools" / "research"))
from var_swap_forward import CAPITAL_MULT, SPREAD_BASE, rv_close, var_swap_trades  # noqa: E402
from vrp_forward import fetch  # noqa: E402

VAR_LEDGER = REPO / "research" / "var_swap_ledger.jsonl"
VRP_LEDGER = REPO / "research" / "vrp_forward_ledger.jsonl"
STATUS_OUT = REPO / "research" / "VAR_SWAP_LEDGER_STATUS.json"


def load_rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


def write_rows(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def prices(ticker: str, refresh: bool = False) -> pd.Series | None:
    """Cached series, or a forced re-download when the cache would be stale."""
    if not refresh:
        return fetch(ticker)
    import yfinance as yf
    base = "SPY" if ticker == "SPY_TR" else ticker
    try:
        raw = yf.download(base, start="2004-01-01", progress=False, auto_adjust=False)
    except Exception as e:                                        # pragma: no cover - network
        print(f"  ! refresh {ticker}: {type(e).__name__}: {e}")
        return None
    if raw is None or len(raw) == 0:
        return None
    col = raw["Close"]
    if isinstance(col, pd.DataFrame):
        col = col.iloc[:, 0]
    s = pd.Series(np.asarray(col, dtype=float).ravel(), index=pd.DatetimeIndex(raw.index))
    s = s.dropna().sort_index()
    s.index = s.index.tz_convert(None).normalize() if s.index.tz is not None else s.index.normalize()
    s = s[~s.index.duplicated(keep="last")]
    tag = ticker.replace("^", "").replace("=", "").replace("-", "").replace("_", "")
    out = REPO / "data" / "cache" / "vol" / f"{tag}_close_1d.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"date": s.index.strftime("%Y-%m-%d"), "close": s.to_numpy()}).to_csv(out, index=False)
    print(f"  refreshed {ticker} -> {out.name} ({len(s)} rows, last {s.index.max().date()})")
    return s


def settle_var_swap(row: dict, px: pd.Series) -> dict:
    t0 = pd.Timestamp(row["as_of"])
    t1 = pd.Timestamp(row["expiry"])
    if px.index.max() < t1:
        raise ValueError(f"price series ends {px.index.max().date()}, expiry is {t1.date()} - "
                         f"refusing to settle on incomplete data (use --refresh)")
    rv = rv_close(px, t0, t1)
    if not np.isfinite(rv):
        raise ValueError("realised variance not computable over the stated window")
    K_eff = math.sqrt(float(row["effective_variance_strike"]))
    pi = (K_eff ** 2 - rv) / (2.0 * K_eff)
    vega = float(row["vega_notional_usd"])
    return {
        "status": "resolved", "settled_on": str(date.today()),
        "rv_close": round(rv, 8), "rv_vol_pct": round(math.sqrt(rv) * 100, 3),
        "effective_strike_vol_pct": round(K_eff * 100, 3),
        "realised_minus_strike_vol_pts": round((math.sqrt(rv) - K_eff) * 100, 3),
        "pi_per_unit_vega": round(pi, 8),
        "pnl_usd": round(pi * vega, 2),
        "ret_on_capital_pct": round(pi / (CAPITAL_MULT * K_eff) * 100, 3),
        "n_trading_days": int(len(px[(px.index > t0) & (px.index <= t1)])),
    }


def settle_put_spread(row: dict, spy: pd.Series) -> dict:
    t1 = pd.Timestamp(row["expiry"])
    if spy.index.max() < t1:
        raise ValueError(f"SPY series ends {spy.index.max().date()}, expiry is {t1.date()}")
    s = float(spy.asof(t1))
    k1, k2 = float(row["short_put_strike"]), float(row["long_put_strike"])
    intrinsic = max(0.0, k1 - s) - max(0.0, k2 - s)
    net = float(row["net_credit_usd_per_spread"])
    pnl = net - 100.0 * intrinsic
    return {
        "status": "resolved", "settled_on": str(date.today()), "spy_close": round(s, 2),
        "intrinsic_usd_per_spread": round(100.0 * intrinsic, 2),
        "pnl_usd_per_spread": round(pnl, 2),
        "ret_on_capital_pct": round(pnl / float(row["capital_usd_per_spread"]) * 100, 3),
        "outcome": "max loss" if intrinsic >= (k1 - k2) else
                   ("expired worthless" if intrinsic <= 0 else "partial"),
    }


def ladder_var_swap(row: dict) -> list[dict]:
    """What this row pays at each possible realised vol — the settlement table, minus the outcome."""
    K_eff = math.sqrt(float(row["effective_variance_strike"]))
    vega = float(row["vega_notional_usd"])
    vols = sorted({15.0, 18.0, round(K_eff * 100, 2), 22.0, 25.0, 30.0, 40.0, 50.0})
    out = []
    for vol in vols:
        rv = (vol / 100.0) ** 2
        pi = (K_eff ** 2 - rv) / (2.0 * K_eff)
        out.append({"realised_vol_pct": vol, "pi_per_unit_vega": round(pi, 6),
                    "pnl_usd": round(pi * vega, 2),
                    "ret_on_capital_pct": round(pi / (CAPITAL_MULT * K_eff) * 100, 2)})
    return out


def ladder_put_spread(row: dict) -> list[dict]:
    k1, k2 = float(row["short_put_strike"]), float(row["long_put_strike"])
    net = float(row["net_credit_usd_per_spread"])
    cap = float(row["capital_usd_per_spread"])
    closes = sorted({760.0, float(row["spot"]), 720.0, 700.0, round(k1 - net / 100.0, 2),
                     k1, 680.0, 660.0, k2, 620.0})
    out = []
    for s in closes:
        intr = max(0.0, k1 - s) - max(0.0, k2 - s)
        pnl = net - 100.0 * intr
        out.append({"spy_close": s, "intrinsic_usd_per_spread": round(100.0 * intr, 2),
                    "pnl_usd_per_spread": round(pnl, 2),
                    "ret_on_capital_pct": round(pnl / cap * 100, 2)})
    return out


def selftest() -> int:
    """Replay elapsed months through the settlement maths and compare with the sealed engine."""
    px = fetch("^GSPC")
    vix = fetch("^VIX")
    if px is None or vix is None:
        print("FATAL: no SPX/VIX data"); return 2
    tr = var_swap_trades(px, vix, None, spread_vol_pts=SPREAD_BASE)
    done = tr[tr.expiry <= px.index.max()].tail(36)
    if not len(done):
        print("FATAL: no elapsed months to test"); return 2

    worst_pi = worst_rv = 0.0
    for _, r in done.iterrows():
        rv = rv_close(px, r.entry, r.expiry)
        K_eff = float(r.K_eff)
        pi = (K_eff ** 2 - rv) / (2.0 * K_eff)
        worst_rv = max(worst_rv, abs(rv - float(r.rv_close)))
        worst_pi = max(worst_pi, abs(pi - float(r.pi)))

    # Put-spread payoff at the boundaries, checked against hand arithmetic.
    k1, k2, width = 696.78, 642.93, 696.78 - 642.93
    cases = {k1: 0.0, k2: width, (k1 + k2) / 2.0: width / 2.0, k1 + 50: 0.0}
    payoff_err = max(abs((max(0.0, k1 - s) - max(0.0, k2 - s)) - want) for s, want in cases.items())

    print(f"self-test over {len(done)} elapsed months "
          f"({done.entry.min().date()} -> {done.expiry.max().date()}):")
    print(f"  max |resolver RV - engine RV| = {worst_rv:.3e}")
    print(f"  max |resolver pi - engine pi| = {worst_pi:.3e}")
    print(f"  put-spread payoff boundary error = {payoff_err:.3e}")
    ok = worst_rv < 1e-12 and worst_pi < 1e-12 and payoff_err < 1e-12
    print("  RESULT:", "PASS - settlement reproduces the sealed engine exactly" if ok else "FAIL")
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--asof", default=str(date.today()), help="pretend today is this date")
    a = ap.parse_args()
    if a.selftest:
        return selftest()

    today = pd.Timestamp(a.asof).date()
    status = {"as_of": str(today), "rows": []}
    changed_any = False

    for path, settler, ticker in ((VAR_LEDGER, settle_var_swap, "^GSPC"),
                                  (VRP_LEDGER, settle_put_spread, "SPY")):
        rows = load_rows(path)
        if not rows:
            continue
        px = None
        settled = 0
        for row in rows:
            if row.get("status") != "pending":
                settled += 1          # summarised below; the backfilled history is long
                continue
            exp = pd.Timestamp(row["expiry"]).date()
            if exp > today:
                lad = (ladder_var_swap(row) if path == VAR_LEDGER else ladder_put_spread(row))
                # How much of the settlement window has actually elapsed? A row struck at the entry
                # close needs 21 trading days; counting them makes "pending" a measurable quantity
                # rather than a status word.
                if px is None:
                    px = prices(ticker, refresh=a.refresh)
                t0 = pd.Timestamp(row["as_of"])
                elapsed = (int(len(px[(px.index > t0) & (px.index <= pd.Timestamp(today))]))
                           if px is not None else None)
                status["rows"].append({
                    "ledger": path.name, "as_of": row.get("as_of"), "expiry": str(exp),
                    "status": "pending", "days_remaining": (exp - today).days,
                    "trading_days_elapsed": elapsed, "trading_days_required": 21,
                    "latest_price_date": (str(px.index.max().date()) if px is not None else None),
                    "note": "expiry has not passed; no mark invented",
                    "settlement_ladder": lad})
                continue
            if px is None:
                px = prices(ticker, refresh=a.refresh)
                if px is None:
                    status["rows"].append({"ledger": path.name, "status": "error",
                                           "note": f"no price data for {ticker}"})
                    continue
            try:
                res = settler(row, px)
            except ValueError as e:
                status["rows"].append({"ledger": path.name, "status": "blocked", "note": str(e)})
                continue
            row.update(res)
            changed_any = True
            status["rows"].append({"ledger": path.name, **res})
        if settled:
            status["rows"].append({"ledger": path.name, "status": "resolved_backlog",
                                   "n": settled, "note": "already settled; never re-marked"})
        if changed_any and not a.dry_run:
            write_rows(path, rows)

    STATUS_OUT.write_text(json.dumps(status, indent=1, default=str))
    for r in status["rows"]:
        print(json.dumps(r, default=str))
    if not changed_any:
        blocked = [r for r in status["rows"] if r.get("status") in ("blocked", "error")]
        if blocked:
            print(f"\nno rows settled: {len(blocked)} blocked (see statuses above). "
                  f"Status written to {STATUS_OUT.relative_to(REPO)}")
        else:
            print(f"\nnothing settled: every pending row expires after {today}. "
                  f"Status written to {STATUS_OUT.relative_to(REPO)}")
    elif a.dry_run:
        print("\nDRY RUN: rows computed but not written.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
