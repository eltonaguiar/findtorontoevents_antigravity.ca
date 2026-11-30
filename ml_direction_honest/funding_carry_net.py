#!/usr/bin/env python3
"""Funding-carry, netted for real execution costs.

The gross carry claim ("short perp + long spot collects funding") is a funding-
rate statement, not a return. This script charges what actually leaves the
account: four taker legs (spot entry/exit, perp entry/exit), the spot-perp
transfer/loan drag, and slippage, then reports net APR and the break-even
holding period.

Conventions: positive funding rate => longs pay shorts, so the carry trade is
SHORT perp / LONG spot and receives +rate every settlement (8h).

Run: /usr/bin/python3 ml_direction_honest/funding_carry_net.py
Writes ml_direction_honest/artifacts/funding_carry_net.{json,md}
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s | %(levelname)s | %(message)s",
                    datefmt="%H:%M:%S")
logger = logging.getLogger("funding_carry_net")

SETTLEMENTS_PER_YEAR = 3 * 365          # 8h funding
# Taker fees per leg. Binance spot 10bp, USDT-M futures 5bp (taker).
SPOT_FEE_BPS = 10.0
PERP_FEE_BPS = 5.0
# Slippage per leg, bps of notional — spot and perp are both ~2bp on majors.
SLIPPAGE_BPS = 2.0
# Moving collateral between spot and futures wallets: withdrawal + deposit.
# Not a per-trade cost if wallets are pre-funded; charge it once on entry only.
TRANSFER_BPS = 15.0
# Legs: spot in, perp in, spot out, perp out.
N_LEGS = 4


def round_trip_cost_bps() -> float:
    """One complete carry-trade cycle, all four legs, in bps of notional."""
    entry = SPOT_FEE_BPS + PERP_FEE_BPS + 2 * SLIPPAGE_BPS + TRANSFER_BPS
    exit_ = SPOT_FEE_BPS + PERP_FEE_BPS + 2 * SLIPPAGE_BPS
    return entry + exit_


def load_funding(path: Path) -> pd.Series:
    df = pd.read_csv(path)
    col = next(c for c in df.columns if c.lower() == "fundingrate")
    ts = next((c for c in df.columns if c.lower() == "datetime"), None)
    if ts:
        idx = pd.to_datetime(df[ts], utc=True)
    else:
        idx = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
    return pd.Series(df[col].astype(float).to_numpy(), index=idx).sort_index()


def analyze_symbol(sym: str, r: pd.Series, lookback_days: int) -> dict:
    cutoff = r.index.max() - pd.Timedelta(days=lookback_days)
    win = r[r.index >= cutoff]
    per_settlement = float(win.mean())
    gross_apr = per_settlement * SETTLEMENTS_PER_YEAR * 100.0
    cost = round_trip_cost_bps()
    # Daily carry in bps (3 settlements)
    daily_bps = per_settlement * 3 * 1e4
    breakeven_days = cost / daily_bps if daily_bps > 0 else float("inf")
    # Cost amortised over a 30-day hold, expressed in APR terms
    hold_days = 30.0
    amortised_bps_per_year = cost * (365.0 / hold_days)
    net_apr_30d = gross_apr - amortised_bps_per_year / 100.0 * 100.0
    # gross_apr is percent; amortised is bps/year -> convert to percent
    net_apr_30d = gross_apr - (amortised_bps_per_year / 100.0)
    return {
        "symbol": sym,
        "n_settlements": int(len(win)),
        "mean_funding_bps_per_settlement": round(per_settlement * 1e4, 4),
        "median_funding_bps_per_settlement": round(float(win.median()) * 1e4, 4),
        "share_positive": round(float((win > 0).mean()), 4),
        "gross_carry_apr_pct": round(gross_apr, 3),
        "round_trip_cost_bps": cost,
        "breakeven_hold_days": (None if not np.isfinite(breakeven_days)
                                else round(float(breakeven_days), 2)),
        "net_carry_apr_pct_30d_hold": round(net_apr_30d, 3),
        "net_carry_apr_pct_90d_hold": round(gross_apr - (cost * (365.0 / 90.0) / 100.0), 3),
        "net_carry_apr_pct_365d_hold": round(gross_apr - (cost / 100.0), 3),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--funding-dir", default="data/cache/funding")
    ap.add_argument("--lookback-days", type=int, default=365)
    ap.add_argument("--out", default="ml_direction_honest/artifacts")
    args = ap.parse_args()

    fdir = REPO_ROOT / args.funding_dir
    files = sorted(fdir.glob("*_funding.csv"))
    if not files:
        logger.error("no funding csv under %s", fdir)
        return 1

    rows = []
    for f in files:
        sym = f.name[: -len("_funding.csv")]
        try:
            r = load_funding(f)
        except Exception as exc:  # noqa: BLE001 - one bad file must not kill the run
            logger.warning("%s: %s", sym, exc)
            continue
        if r.empty:
            continue
        rows.append(analyze_symbol(sym, r, args.lookback_days))

    rows.sort(key=lambda d: d["net_carry_apr_pct_30d_hold"], reverse=True)
    cost = round_trip_cost_bps()
    n_positive = sum(1 for d in rows if d["net_carry_apr_pct_30d_hold"] > 0)
    n_positive_daily = sum(1 for d in rows if (d["mean_funding_bps_per_settlement"] or 0) > 0)

    result = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "schema_version": "1.0",
        "purpose": "funding carry netted for four-leg execution + transfer cost",
        "assumptions": {
            "spot_fee_bps_per_leg": SPOT_FEE_BPS,
            "perp_fee_bps_per_leg": PERP_FEE_BPS,
            "slippage_bps_per_leg": SLIPPAGE_BPS,
            "transfer_bps_once": TRANSFER_BPS,
            "legs": N_LEGS,
            "round_trip_cost_bps": cost,
            "lookback_days": args.lookback_days,
            "settlements_per_year": SETTLEMENTS_PER_YEAR,
        },
        "summary": {
            "n_symbols": len(rows),
            "n_gross_positive": n_positive_daily,
            "n_net_positive_30d_hold": n_positive,
            "best_symbol": rows[0]["symbol"] if rows else None,
            "best_net_apr_30d_hold": rows[0]["net_carry_apr_pct_30d_hold"] if rows else None,
        },
        "per_symbol": rows,
    }

    out_dir = REPO_ROOT / args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    for name in (f"funding_carry_net_{ts}.json", "funding_carry_net.json"):
        (out_dir / name).write_text(json.dumps(result, indent=2))

    md = [f"# Funding carry, net of four-leg costs — {ts}", "",
          f"Round-trip cost charged: **{cost:.1f}bp** "
          f"(spot {SPOT_FEE_BPS:.0f} + perp {PERP_FEE_BPS:.0f} + "
          f"{2 * SLIPPAGE_BPS:.0f} slippage per round turn, + {TRANSFER_BPS:.0f} transfer once).",
          "",
          f"- Symbols analysed: {len(rows)}",
          f"- Positive mean funding: {n_positive_daily}/{len(rows)}",
          f"- Net positive at a 30-day hold: **{n_positive}/{len(rows)}**",
          "",
          "| Symbol | Mean bp/settle | Gross APR% | Net APR% (30d) | Net APR% (365d) | Break-even days |",
          "|---|---|---|---|---|---|"]
    for d in rows:
        be = "never" if d["breakeven_hold_days"] is None else f"{d['breakeven_hold_days']:.1f}"
        md.append(f"| {d['symbol']} | {d['mean_funding_bps_per_settlement']:.3f} | "
                  f"{d['gross_carry_apr_pct']:.2f} | {d['net_carry_apr_pct_30d_hold']:.2f} | "
                  f"{d['net_carry_apr_pct_365d_hold']:.2f} | {be} |")
    md += ["", "Carry is a financing return, not alpha. It also carries basis risk: "
           "the spot and perp legs can diverge before convergence."]
    for name in (f"funding_carry_net_{ts}.md", "funding_carry_net.md"):
        (out_dir / name).write_text("\n".join(md) + "\n")

    logger.info("%d symbols, %d net-positive at 30d hold, cost %.1fbp",
                len(rows), n_positive, cost)
    return 0


if __name__ == "__main__":
    sys.exit(main())
