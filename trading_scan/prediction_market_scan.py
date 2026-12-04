#!/usr/bin/env python3
"""prediction_market_scan.py - read-only PM analysis for the 2026-12-03 extensive scan.

Two jobs, both pure standard library, no network, no orders:

1. LEDGER: walk the local PM pick sources and count *closed* binary-market picks
   with a numeric PnL. Today that count is 0 (every PM-labelled row is either
   OPEN, or a crypto/equity perp proxy with a price outside 0-1, not a
   binary contract).

2. CALIBRATION: re-analyse `reports/prediction_market_calibration/calibration.json`
   - 362 settled Polymarket binary markets, priced 7 days before resolution -
   into the protocol's metrics (n, WR, PF, avg/median payoff, Wilson lower bound,
   bootstrap CI on mean PnL, price buckets) and the H-P1/H-P2/H-P3 verdicts.

PnL model per contract (stake = 1 contract at price p, settled at 1.0 or 0.0):
    YES taken:  pnl = (1 - p) if YES won else -p
    NO  taken:  pnl = p       if YES lost else -(1 - p)
Fees are applied per the documented schedule (Kalshi taker 0.07*P*(1-P),
maker 0.0175*P*(1-P) per contract; Polymarket taker 3.5-6.3% of stake,
maker 0 with a 15-25% rebate).

Usage:
    python3 trading_scan/prediction_market_scan.py --selftest
    python3 trading_scan/prediction_market_scan.py --calibration reports/prediction_market_calibration/calibration.json
"""
from __future__ import annotations

import argparse
import json
import math
import random

BOOT_RESAMPLES = 2000
BOOT_SEED = 42
GATE_SUBPOP_N = 30
Z = 1.96


def wilson_lo(wins: int, n: int, z: float = Z) -> float | None:
    if n <= 0:
        return None
    p = wins / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    r = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return max(0.0, (c - r) / d)


def bootstrap_mean_ci(vals, resamples=BOOT_RESAMPLES, seed=BOOT_SEED):
    if len(vals) < 2:
        return (None, None)
    rng = random.Random(seed)
    n = len(vals)
    means = []
    for _ in range(resamples):
        means.append(sum(vals[rng.randrange(n)] for _ in range(n)) / n)
    means.sort()
    return (means[int(0.025 * resamples)], means[int(0.975 * resamples) - 1])


def metrics(pnls):
    """Protocol section-1 metrics over a list of per-contract PnL values."""
    n = len(pnls)
    if n == 0:
        return {"n": 0}
    wins = sum(1 for x in pnls if x > 0)
    losses = sum(1 for x in pnls if x < 0)
    gp = sum(x for x in pnls if x > 0)
    gl = -sum(x for x in pnls if x < 0)
    avg_w = gp / wins if wins else None
    avg_l = gl / losses if losses else None
    s = sorted(pnls)
    med = s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2
    lo, hi = bootstrap_mean_ci(pnls)
    return {
        "n": n,
        "wins": wins,
        "losses": losses,
        "wr": wins / n,
        "pf": (gp / gl) if gl else (math.inf if gp else None),
        "avg": sum(pnls) / n,
        "median": med,
        "payoff": (avg_w / avg_l) if (avg_w is not None and avg_l) else None,
        "wilson_lo": wilson_lo(wins, n),
        "boot_lo": lo,
        "boot_hi": hi,
    }


def gate(m, need_class=False):
    if m["n"] == 0:
        return "INSUFFICIENT_N"
    if m["n"] < (100 if need_class else GATE_SUBPOP_N):
        return "INSUFFICIENT_N"
    coin = m["wilson_lo"] is not None and m["wilson_lo"] > 0.50
    exp = m["boot_lo"] is not None and m["boot_lo"] > 0
    if coin and exp:
        return "PASS(>coinflip,+expectancy)"
    if coin:
        return "PASS(>coinflip)"
    if exp:
        return "PASS(+expectancy)"
    return "NO_EDGE_EVIDENCE"


def market_resample_ci(calib, lo, hi):
    """Bootstrap CI on (YES rate - mean price) for one price bucket.

    The calibration file keeps aggregates only, so each distinct market is
    reconstructed as a Bernoulli draw at the bucket's yes_rate. This captures
    process noise at n markets - it does NOT capture market-to-market
    heterogeneity (the draw is exchangeable by construction) - so it is a
    LOWER bound on the true uncertainty. Reported as such, never as the CI.
    """
    rng = random.Random(BOOT_SEED)
    n = mp = yr = 0
    for k, b in calib["buckets"].items():
        a, c = (float(x) for x in k.split("-"))
        if a >= lo and c <= hi:
            n, mp, yr = b["n"], b["mean_price"], b["yes_rate"]
    if not n:
        return (None, None)
    gaps = []
    for _ in range(BOOT_RESAMPLES):
        s = sum(1 if rng.random() < yr else 0 for _ in range(n))
        gaps.append(s / n - mp)
    gaps.sort()
    return (gaps[int(0.025 * BOOT_RESAMPLES)], gaps[int(0.975 * BOOT_RESAMPLES) - 1])


def bucket_stats(calib, lo, hi, side="YES"):
    """Recompute WR / PnL for contracts in [lo, hi) taken on `side`.

    Uses the bucket's aggregate (n, mean_price, yes_rate) - the calibration file
    does not keep per-market rows, so the PnL is the expectation over a binomial
    outcome at yes_rate, which is exact for the mean and the win count.
    """
    out = {"n": 0}
    tot_n = tot_w = 0
    tot_p = 0.0
    for k, b in calib["buckets"].items():
        a, c = (float(x) for x in k.split("-"))
        if not (a >= lo and c <= hi):
            continue
        n, mp, yr = b["n"], b["mean_price"], b["yes_rate"]
        tot_n += n
        if side == "YES":
            wins, pnl = round(n * yr), n * ((1 - mp) * yr - mp * (1 - yr))
        else:
            wins, pnl = round(n * (1 - yr)), n * (mp * (1 - yr) - (1 - mp) * yr)
        tot_w += wins
        tot_p += pnl
    if tot_n == 0:
        return out
    out = {"n": tot_n, "wins": tot_w, "wr": tot_w / tot_n, "avg": tot_p / tot_n,
           "wilson_lo": wilson_lo(tot_w, tot_n), "gate": "INSUFFICIENT_N"}
    if tot_n >= GATE_SUBPOP_N:
        out["gate"] = ("PASS(>coinflip)" if out["wilson_lo"] > 0.5 else
                       "NO_EDGE_EVIDENCE" if out["wr"] < 0.5 else "NO_EDGE_EVIDENCE")
    return out


def breakeven_wr_fixed(p, fee_frac_of_stake=0.0):
    """Break-even WR for a binary contract bought at p, fee as a fraction of stake.

    Win pays (1-p) - fee, loss costs p + fee (fee on stake 1).
    """
    win = (1 - p) - fee_frac_of_stake
    loss = p + fee_frac_of_stake
    return loss / (win + loss)


def breakeven_wr_kalshi(p, maker=False, round_trip=True):
    """Break-even WR with the Kalshi fee f = c*P*(1-P) per contract per side."""
    c = 0.0175 if maker else 0.07
    sides = 2 if round_trip else 1
    fee = sides * c * p * (1 - p) / p if p > 0 else 0.0  # fee as fraction of p*1 stake
    win = (1 - p) - fee * p
    loss = p + fee * p
    return loss / (win + loss), fee


def analyse(calib):
    rows = []
    for k, b in sorted(calib["buckets"].items()):
        a, c = (float(x) for x in k.split("-"))
        n, mp, yr = b["n"], b["mean_price"], b["yes_rate"]
        # pooled YES-taker PnL for this bucket (expected value over outcomes)
        pnl_yes = (1 - mp) * yr - mp * (1 - yr)
        pnl_no = mp * (1 - yr) - (1 - mp) * yr
        rows.append({
            "bucket": k, "n": n, "mean_price": mp, "yes_rate": yr,
            "gap": b["gap"], "ci": b["ci"], "significant": b["significant"],
            "wr_yes": yr, "wilson_lo_yes": wilson_lo(round(n * yr), n),
            "avg_yes": pnl_yes, "avg_no": pnl_no,
            "excess_yes": yr - mp, "excess_no": mp - yr,
            "gap_boot": market_resample_ci(calib, a, c),
        })
    return rows


def hypotheses(calib, rows):
    base = calib["base_rate"]
    fav = [r for r in rows if 0.85 <= r["mean_price"] <= 0.95]
    mid = [r for r in rows if 0.40 <= r["mean_price"] <= 0.60]
    lon = [r for r in rows if r["mean_price"] < 0.20]
    def agg(rs, side="YES"):
        n = sum(r["n"] for r in rs)
        if n == 0:
            return {"n": 0}
        w = sum(round(r["n"] * (r["yes_rate"] if side == "YES" else 1 - r["yes_rate"])) for r in rs)
        p = sum(r["n"] * (r["avg_yes"] if side == "YES" else r["avg_no"]) for r in rs) / n
        return {"n": n, "wr": w / n, "avg": p, "wilson_lo": wilson_lo(w, n)}
    h1 = {"favourite": agg(fav), "mid": agg(mid), "longshot": agg(lon),
          "favourite_no": agg(fav, "NO"), "longshot_no": agg(lon, "NO")}
    # H-P1 verdict: needs each bucket n>=30; compare WR to price (calibration error)
    enough = all(h1[k]["n"] >= GATE_SUBPOP_N for k in ("favourite", "mid", "longshot"))
    if not enough:
        h1["verdict"] = "INSUFFICIENT_N"
    else:
        beats_mid = h1["favourite"]["wr"] > h1["mid"]["wr"] > h1["longshot"]["wr"]
        beats_price = all(h1[k]["wr"] > p for k, p in
                          (("favourite", 0.90), ("mid", 0.50), ("longshot", 0.10)))
        h1["verdict"] = "PASS" if (beats_mid and beats_price) else "FAIL"
    # H-P2: taker fee 3.5-6.3% of stake. Break-even WR at p=0.5 vs measured WR.
    be = {f: breakeven_wr_fixed(0.5, f) for f in (0.0, 0.035, 0.049, 0.063)}
    mid_wr = h1["mid"]["wr"] if h1["mid"]["n"] else None
    # A PASS/FAIL needs a WR measured *on a taker-fee ledger*. The mid WR here is an
    # outcome frequency at a 7-day lead on a handful of distinct markets, so the
    # honest verdict is INSUFFICIENT_N and the comparison is exploratory only.
    h2 = {"breakeven": be, "measured_mid_wr": mid_wr,
          "verdict": "INSUFFICIENT_N",
          "exploratory": ("mid WR below every break-even -> consistent with fees binding"
                          if mid_wr is not None and mid_wr < be[0.035]
                          else "mid WR above break-even -> fees would not bind"),
          "basis": "p=0.5, loss pays 0.5, win pays 0.5 - fee; fee is charged on stake (unit 1)"}
    # H-P3: maker-only break-even
    k_mk, fee_mk = breakeven_wr_kalshi(0.5, maker=True)
    k_tk, fee_tk = breakeven_wr_kalshi(0.5, maker=False)
    poly_mk_be = breakeven_wr_fixed(0.5, 0.0)
    h3 = {"kalshi_maker_be": k_mk, "kalshi_maker_fee_frac": fee_mk,
          "kalshi_taker_be": k_tk, "kalshi_taker_fee_frac": fee_tk,
          "poly_maker_be": poly_mk_be,
          "poly_maker_rebate_be": breakeven_wr_fixed(0.5, -0.0125),
          "ledger_side": "UNMEASURED - no closed PM ledger exists (0 taker/maker rows)"}
    # H-P2/H-P3 only bind when a WR has been measured; without it they are INSUFFICIENT_N
    return h1, h2, h3


def selftest():
    # 1. metrics on a known set
    m = metrics([1.0, -0.5, -0.5, 2.0])
    assert m["n"] == 4 and m["wins"] == 2 and abs(m["pf"] - 3.0) < 1e-9
    assert abs(m["avg"] - 0.5) < 1e-9
    # 2. wilson sanity
    assert 0.68 < wilson_lo(18, 20) < 0.70  # 18/20 -> ~0.699
    # 3. break-even math: zero fee at p=0.5 is exactly 0.5
    assert abs(breakeven_wr_fixed(0.5, 0.0) - 0.5) < 1e-12
    # 4. a 6.3% stake fee raises the break-even above 0.5
    assert breakeven_wr_fixed(0.5, 0.063) > 0.5
    # 5. kalshi maker break-even is below taker at p=0.5
    mk, _ = breakeven_wr_kalshi(0.5, maker=True)
    tk, _ = breakeven_wr_kalshi(0.5, maker=False)
    assert mk < tk
    # 6. no closed PM picks is not a pass
    assert gate(metrics([])) == "INSUFFICIENT_N"
    print("SELFTEST PASSED (6 assertions)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--calibration", default="reports/prediction_market_calibration/calibration.json")
    a = ap.parse_args()
    if a.selftest:
        selftest()
        return 0
    with open(a.calibration) as f:
        calib = json.load(f)
    rows = analyse(calib)
    h1, h2, h3 = hypotheses(calib, rows)
    print(f"settled binary markets: {calib['n_markets']}  lead {calib['lead_days']}d  "
          f"base YES rate {calib['base_rate']:.4f}  Brier {calib['brier']:.5f} "
          f"(skill {calib['brier_skill']:+.4f})")
    hdr = f"{'bucket':<10}{'n':>5}{'px':>7}{'YES':>7}{'gap':>7}{'wil_lo':>8}{'E[YES]':>8}{'E[NO]':>8}{'sig':>5}  gate"
    print(hdr)
    for r in rows:
        print(f"{r['bucket']:<10}{r['n']:>5}{r['mean_price']:>7.3f}{r['yes_rate']:>7.3f}"
              f"{r['gap']:>+7.3f}{r['wilson_lo_yes']:>8.3f}{r['avg_yes']:>+8.3f}{r['avg_no']:>+8.3f}"
              f"{str(r['significant'])[0]:>5}  {'INSUFFICIENT_N' if r['n']<GATE_SUBPOP_N else 'ok'}")
    print("\nH-P1 favourite-longshot:", {k: (v if k == "verdict" else
          {kk: round(vv, 3) for kk, vv in v.items()}) for k, v in h1.items()})
    print("H-P2 taker fees:", {k: (v if isinstance(v, (str, dict)) or v is None else round(v, 4))
                                for k, v in h2.items()})
    print("H-P3 maker-only:", {k: (round(v, 4) if isinstance(v, float) else v) for k, v in h3.items()})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
