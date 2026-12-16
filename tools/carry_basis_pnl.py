#!/usr/bin/env python3
"""Honest delta-neutral carry P&L: funding leg PLUS the basis leg.

Why this exists
  Every previous carry number in this repo measured ONLY the funding cash flow
  (sum of 8h prints). That treats a long-spot/short-perp book as if the two
  legs could never diverge. They diverge constantly: the basis (perp/spot - 1)
  moves with leverage demand, and a 1 % basis move is ~70 days of funding. So a
  funding-only Sharpe of 3-6 is a mirage until the basis is marked.

  This tool marks both legs from real Binance closes:

      r_day(coin) = 1e4*(S_t/S_{t-1} - 1)      long spot
                  - 1e4*(P_t/P_{t-1} - 1)      short perp
                  + funding_bp                 cash flow on the perp leg

  (a positive funding rate is paid BY longs TO shorts, and we are short, so it
  is a positive contribution.)

  Portfolio = equal weight across coins, daily marked, net of the measured
  market-maker round trip (42.64 bp) amortised over the holding period plus a
  0.072 bp/day re-hedge cost, as in funding_carry_maker_breakeven.json.

Data
  PANEL_DIR (spot 1d klines)  default /tmp/opencode/panel
  PERP_DIR  (perp 1d klines)  default /tmp/opencode/perp
  Populate with tools/fetch_klines_daily.py.

Usage: python3 tools/carry_basis_pnl.py [--json out.json]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import random
import statistics as st

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FUNDING = os.path.join(REPO, "data", "funding_rate_archive_ccxt")
PANEL_DIR = os.environ.get("PANEL_DIR", "/tmp/opencode/panel")
PERP_DIR = os.environ.get("PERP_DIR", "/tmp/opencode/perp")

COINS = ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT", "XRPUSDT"]
RT_COST_BP = 42.64
REHEDGE_BP_DAY = 0.072
WINSOR_BP = 100.0
HOLD_DAYS = 90          # amortisation horizon actually assumed by the live picks
BOOT_BLOCK = 30
BOOT_N = 2000


def day(ms: float) -> str:
    return dt.datetime.fromtimestamp(ms / 1000.0, dt.timezone.utc).strftime("%Y-%m-%d")


def load_klines(path: str) -> dict[str, float]:
    out: dict[str, float] = {}
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            if r.get("c"):
                out[day(r["t"])] = float(r["c"])
    return out


def load_funding(symbol: str) -> dict[str, float]:
    per: dict[str, float] = {}
    with open(os.path.join(FUNDING, symbol + ".jsonl")) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            d = day(r["funding_time_ms"])
            per[d] = per.get(d, 0.0) + r["funding_rate"] * 1e4
    return {d: max(-WINSOR_BP, min(WINSOR_BP, v)) for d, v in per.items()}


def stats(xs: list[float]) -> dict:
    n = len(xs)
    mu = sum(xs) / n
    sd = st.pstdev(xs)
    eq = peak = mdd = 0.0
    for x in xs:
        eq += x
        peak = max(peak, eq)
        mdd = min(mdd, eq - peak)
    return {"n": n, "mean_bp_day": round(mu, 4), "ann_pct": round(mu * 365 / 100, 3),
            "sd_bp_day": round(sd, 2),
            "sharpe": round(mu / sd * math.sqrt(365), 2) if sd > 0 else 0.0,
            "neg_day_share": round(sum(1 for x in xs if x < 0) / n, 3),
            "mdd_bp": round(mdd, 1), "worst_day_bp": round(min(xs), 1),
            "best_day_bp": round(max(xs), 1)}


def block_ci(xs: list[float], seed: int = 7) -> list[float]:
    rng = random.Random(seed)
    n, blk = len(xs), BOOT_BLOCK
    nb = n // blk
    means = []
    for _ in range(BOOT_N):
        tot = 0.0
        for _b in range(nb):
            s = rng.randrange(0, n - blk)
            tot += sum(xs[s:s + blk])
        means.append(tot / (nb * blk))
    means.sort()
    return [round(means[int(0.025 * len(means))], 4),
            round(means[int(0.975 * len(means))], 4)]


def split_half(xs: list[float]) -> list[float]:
    h = len(xs) // 2
    return [round(sum(xs[:h]) / h, 4), round(sum(xs[h:]) / (len(xs) - h), 4)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default="")
    ap.add_argument("--hold", type=int, default=HOLD_DAYS)
    args = ap.parse_args()

    spot = {c: load_klines(os.path.join(PANEL_DIR, c + ".jsonl")) for c in COINS}
    perp = {c: load_klines(os.path.join(PERP_DIR, c + ".jsonl")) for c in COINS}
    fund = {c: load_funding(c) for c in COINS}

    # common days where all three inputs exist
    common = set.intersection(*[set(spot[c]) for c in COINS],
                              *[set(perp[c]) for c in COINS],
                              *[set(fund[c]) for c in COINS])
    days = sorted(common)
    print(f"aligned days: {len(days)}  {days[0]} -> {days[-1]}")

    per_coin = {}
    series = {}
    for c in COINS:
        r, f_only, basis_only = [], [], []
        for i in range(1, len(days)):
            d0, d1 = days[i - 1], days[i]
            s_ret = 1e4 * (spot[c][d1] / spot[c][d0] - 1.0)
            p_ret = 1e4 * (perp[c][d1] / perp[c][d0] - 1.0)
            fb = fund[c][d1]
            basis_part = s_ret - p_ret
            r.append(basis_part + fb)
            f_only.append(fb)
            basis_only.append(basis_part)
        per_coin[c] = {"funding_only": stats(f_only), "basis_only": stats(basis_only),
                       "combined": stats(r)}
        series[c] = r

    # portfolio: equal weight across the coins present on each day
    nport = min(len(series[c]) for c in COINS)
    port = [sum(series[c][i] for c in COINS) / len(COINS) for i in range(nport)]
    gross = stats(port)

    amort = RT_COST_BP / args.hold            # bp/day over the holding period
    net = [x - amort - REHEDGE_BP_DAY for x in port]
    netst = stats(net)

    # basis level at each day end, for entry-quality context
    basis_now = {}
    for c in COINS:
        d = days[-1]
        basis_now[c] = round(100 * (perp[c][d] / spot[c][d] - 1.0), 4)

    out = {"days": len(days), "start": days[0], "end": days[-1],
           "hold_days_for_amortisation": args.hold,
           "rt_cost_bp": RT_COST_BP, "rehedge_bp_day": REHEDGE_BP_DAY,
           "amortised_cost_bp_day": round(amort, 4),
           "portfolio_gross": gross, "portfolio_net": netst,
           "portfolio_net_ci95": block_ci(net),
           "portfolio_net_split_half": split_half(net),
           "per_coin": per_coin, "basis_pct_on_last_day": basis_now}

    print("\nper coin (bp/day):")
    print(f"{'coin':<10}{'funding':>10}{'basis':>10}{'combined':>11}{'Sharpe':>9}{'worst':>9}")
    for c in COINS:
        pc = per_coin[c]
        print(f"{c:<10}{pc['funding_only']['mean_bp_day']:>10.3f}"
              f"{pc['basis_only']['mean_bp_day']:>10.3f}"
              f"{pc['combined']['mean_bp_day']:>11.3f}"
              f"{pc['combined']['sharpe']:>9.2f}"
              f"{pc['combined']['worst_day_bp']:>9.0f}")

    print("\nportfolio equal-weight 5 coins:")
    for label, s in (("gross", gross), ("net", netst)):
        print(f"  {label:<6} {s['mean_bp_day']:>8.3f} bp/day = {s['ann_pct']:>6.2f}%/yr  "
              f"sd {s['sd_bp_day']:>6.2f}  Sharpe {s['sharpe']:>5.2f}  "
              f"MDD {s['mdd_bp']:>8.0f} bp  worst day {s['worst_day_bp']:>7.0f} bp")
    print(f"  net CI95 {out['portfolio_net_ci95']} bp/day, "
          f"split-half {out['portfolio_net_split_half']}")
    print(f"  entry basis today: " +
          ", ".join(f"{c[:-4]} {basis_now[c]:+.3f}%" for c in COINS))

    if args.json:
        with open(args.json, "w") as f:
            json.dump(out, f, indent=1)
        print("wrote", args.json)


if __name__ == "__main__":
    main()
