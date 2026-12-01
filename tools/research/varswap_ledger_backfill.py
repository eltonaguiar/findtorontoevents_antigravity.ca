#!/usr/bin/env python3
"""Backfill both forward ledgers with RESOLVED historical months.

Before this, each ledger held exactly one line - the live 2026-11-30 ticket with status=pending - so
neither contained a single settled row. This writes every month the sealed engine has already carried
through to its expiry close.

Each backfilled row is tagged `"source": "backfill"`, `"prospective": false`, and `"regime"`
(in_sample for entries <= 2019-12-31, oos after). Those tags are load-bearing: these are the same
months the strategy was selected on, so they are context, never forward evidence. The live ticket stays
`"prospective": true` and its line is preserved byte-for-byte.

Idempotent: re-running replaces the backfilled rows and leaves prospective lines untouched.

Usage
  python3 tools/research/varswap_ledger_backfill.py --dry-run
  python3 tools/research/varswap_ledger_backfill.py
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools" / "research"))
from var_swap_forward import CAPITAL_MULT, SPREAD_BASE, var_swap_trades  # noqa: E402
from vrp_forward import SKEW, fetch, put_spread_trades  # noqa: E402

VAR_LEDGER = REPO / "research" / "var_swap_ledger.jsonl"
VRP_LEDGER = REPO / "research" / "vrp_forward_ledger.jsonl"
VEGA = 100_000.0
IS_END = pd.Timestamp("2019-12-31")


def regime(t0: pd.Timestamp) -> str:
    return "in_sample" if t0 <= IS_END else "oos"


def split_lines(path: Path) -> tuple[list[str], int]:
    """(prospective/unknown raw lines, number of old backfill lines dropped)."""
    keep: list[str] = []
    dropped = 0
    if not path.exists():
        return keep, dropped
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            keep.append(line)
            continue
        if r.get("source") == "backfill":
            dropped += 1
        else:
            keep.append(line)          # preserved verbatim, not re-serialised
    return keep, dropped


def var_rows(px: pd.Series, vix: pd.Series) -> list[dict]:
    tr = var_swap_trades(px, vix, None, spread_vol_pts=SPREAD_BASE)
    last = px.index.max()
    out = []
    for _, r in tr.iterrows():
        t0, t1 = pd.Timestamp(r.entry), pd.Timestamp(r.expiry)
        if t1 > last or not math.isfinite(float(r.rv_close)):
            continue
        out.append({
            "as_of": str(t0.date()), "structure": "short 1-month SPX variance swap (V1)",
            "index": "SPX", "entry": str(t0.date()), "expiry": str(t1.date()),
            "vix": round(float(r.K) * 100, 2),
            "variance_strike": round(float(r.variance_strike), 6),
            "dealer_spread_vol_pts": SPREAD_BASE,
            "effective_variance_strike": round(float(r.variance_strike_eff), 6),
            "effective_strike_vol_pct": round(float(r.K_eff) * 100, 2),
            "vega_notional_usd": VEGA,
            "capital_usd": round(CAPITAL_MULT * float(r.K_eff) * VEGA, 2),
            "rv_close": round(float(r.rv_close), 8),
            "rv_vol_pct": round(float(r.rv_close_vol_pts), 3),
            "realised_minus_strike_vol_pts": round(float(r.rv_close_vol_pts) - float(r.K_eff) * 100, 3),
            "pi_per_unit_vega": round(float(r.pi), 8),
            "pnl_usd": round(float(r.pi) * VEGA, 2),
            "ret_on_capital_pct": round(float(r.ret_cap) * 100, 3),
            "regime": regime(t0), "status": "resolved", "settled_on": str(t1.date()),
            "source": "backfill", "prospective": False,
        })
    return out


def put_rows(spy: pd.Series, vix: pd.Series) -> list[dict]:
    tr = put_spread_trades(spy, vix, None, skew=SKEW["base"])
    last = spy.index.max()
    out = []
    for _, r in tr.iterrows():
        t0, t1 = pd.Timestamp(r.entry), pd.Timestamp(r.expiry)
        if t1 > last or not int(r.traded):
            continue
        width = float(r.K1) - float(r.K2)
        cap = width * 100.0
        out.append({
            "as_of": str(t0.date()), "structure": "SPY 1-month put spread (C5, modelled base skew)",
            "entry": str(t0.date()), "expiry": str(t1.date()),
            "spot": round(float(r.spot), 2), "vix": round(float(r.iv), 2),
            "short_put_strike": round(float(r.K1), 2), "long_put_strike": round(float(r.K2), 2),
            "gross_credit_usd_per_spread": round(float(r.credit_pct_width) * width, 2),
            "net_credit_usd_per_spread": round(
                (float(r.credit_pct_width) - float(r.cost_pct_width)) * width, 2),
            "capital_usd_per_spread": round(cap, 2),
            "max_loss_usd_per_spread": round(width * 100.0 - float(r.credit_pct_width) * width, 2),
            "spy_close": round(float(spy.asof(t1)), 2),
            "pnl_usd_per_spread": round(float(r.ret) * cap, 2),
            "ret_on_capital_pct": round(float(r.ret) * 100, 3),
            "regime": regime(t0), "status": "resolved", "settled_on": str(t1.date()),
            "source": "backfill", "prospective": False,
            "note": "modelled base skew; the live row uses the measured chain and is not comparable "
                    "to these on credit size",
        })
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    px, vix, spy = fetch("^GSPC"), fetch("^VIX"), fetch("SPY")
    if px is None or vix is None or spy is None:
        print("FATAL: missing ^GSPC/^VIX/SPY data")
        return 2

    jobs = ((VAR_LEDGER, var_rows(px, vix)), (VRP_LEDGER, put_rows(spy, vix)))
    for path, rows in jobs:
        keep, dropped = split_lines(path)
        rows.sort(key=lambda r: r["expiry"])
        payload = [json.dumps(r) for r in rows] + keep
        oos = sum(1 for r in rows if r["regime"] == "oos")
        print(f"{path.name}: {len(rows)} resolved backfilled rows "
              f"({len(rows) - oos} in_sample, {oos} oos), {len(keep)} prospective line(s) preserved, "
              f"{dropped} old backfill line(s) replaced")
        if not a.dry_run:
            path.write_text("\n".join(payload) + "\n")
    if a.dry_run:
        print("DRY RUN: ledgers not written.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
