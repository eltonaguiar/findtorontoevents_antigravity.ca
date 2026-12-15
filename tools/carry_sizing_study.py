#!/usr/bin/env python3
"""Carry sizing / turnover study on the deep Binance funding archive.

Question this answers (previously only half-answered):
  The baseline is EQUAL-WEIGHT 5 coins, always on, daily-marked funding:
      gross 1.9252 bp/day, ann 7.03%, Sharpe 3.42, 46% split-half decay.
  Net-of-cost numbers existed for 30/60/90/180d holds, but three obvious
  improvements were never tested:
      (a) rebalancing less often (cost amortisation vs funding decay)
      (b) concentrating on the coins that are actually paying (top-k)
      (c) inverse-vol sizing, so one blow-off funding episode cannot dominate
  and the "negative funding" result that WAS measured is an exit rule (pays a
  round trip every flip). A trailing-level FILTER rebalanced on a slow clock is
  a different, cheaper experiment.

Data hygiene (this is the part that matters)
  SOL funding has launch-era prints down to -1717 bp/day (2021, illiquid perp).
  A naive backtest that happens to hold SOL on those days collapses the
  standard deviation of the whole series and manufactures Sharpe 8-10 numbers
  that are calendar luck, not skill. So:
    * daily funding per coin is winsorised at +-WINSOR_BP (default 100 bp/day)
    * every scenario is evaluated over the SAME window (after one full year),
      so a 180d rebalance is not credited for sitting flat during warm-up
    * Sharpe is reported both raw and with the 1% largest |day| trimmed
    * the mean carries a block-bootstrap CI (block = 30 days), because daily
      funding is autocorrelated and an iid CI would be too narrow

Protocol
  funding is a cash flow, not a price: daily PnL = sum of that day's 8h prints
  (a long-spot/short-perp book RECEIVES positive funding).
  Selection signals are lagged by LAG days so a decision only uses data
  available before the rebalance day (no lookahead).
  Cost model matches funding_carry_maker_breakeven.json: 42.64 bp per round
  trip = 20 bp fees + 22.64 bp spread. A rebalance changing |dw| of notional is
  charged 0.5 * 42.64 * sum|dw| (half a round trip per unit opened/closed).

Usage: python3 tools/carry_sizing_study.py [--json out.json]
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
ARCHIVE = os.path.join(REPO, "data", "funding_rate_archive_ccxt")
COINS = ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT", "XRPUSDT"]

RT_COST_BP = 42.64          # fees 20 + spread 22.64 (market-maker path, measured)
LAG = 3                     # days of decision lag
MIN_HISTORY = 30            # days before a coin is eligible
WINSOR_BP = 100.0           # cap on one coin's one-day funding accrual
EVAL_START = 365            # all scenarios judged over the same window
BOOT_N = 2000
BOOT_BLOCK = 30


def load_daily(symbol: str) -> dict[str, float]:
    """UTC date -> summed funding rate for that day, in bp, winsorised."""
    path = os.path.join(ARCHIVE, symbol + ".jsonl")
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    per_day: dict[str, float] = {}
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            ts = rec["funding_time_ms"] / 1000.0
            day = dt.datetime.fromtimestamp(ts, dt.timezone.utc).strftime("%Y-%m-%d")
            per_day[day] = per_day.get(day, 0.0) + rec["funding_rate"] * 1e4
    for d, v in per_day.items():
        per_day[d] = max(-WINSOR_BP, min(WINSOR_BP, v))
    return per_day


def build_panel() -> tuple[list[str], dict[str, list[float]]]:
    series = {c: load_daily(c) for c in COINS}
    days = sorted(set().union(*[set(s) for s in series.values()]))
    # keep only days where every coin has a print, so weights stay comparable
    days = [d for d in days if all(d in series[c] for c in COINS)]
    panel = {c: [series[c][d] for d in days] for c in COINS}
    return days, panel


def trailing_mean(xs: list[float], i: int, n: int) -> float | None:
    if i - LAG - n + 1 < 0:
        return None
    w = xs[i - LAG - n + 1: i - LAG + 1]
    return sum(w) / len(w)


def trailing_vol(xs: list[float], i: int, n: int) -> float | None:
    if i - LAG - n + 1 < 0:
        return None
    w = xs[i - LAG - n + 1: i - LAG + 1]
    if len(w) < 5:
        return None
    v = st.pstdev(w)
    return v if v > 1e-9 else None


def target_weights(mode: str, panel: dict[str, list[float]], i: int) -> dict[str, float]:
    """Weights for day i, decided with data up to day i-LAG."""
    if i - LAG < MIN_HISTORY:
        return {}
    if mode == "baseline":
        return {c: 1.0 / len(COINS) for c in COINS}

    if mode == "topk_funding":
        scored = {}
        for c in COINS:
            m = trailing_mean(panel[c], i, 7)
            if m is not None:
                scored[c] = m
        if len(scored) < 3:
            return {c: 1.0 / len(COINS) for c in COINS}
        keep = sorted(scored, key=scored.get, reverse=True)[:3]
        return {c: 1.0 / len(keep) for c in keep}

    if mode == "sign_filter":
        keep = [c for c in COINS
                if (m := trailing_mean(panel[c], i, 30)) is not None and m > 0]
        if not keep:
            return {}
        return {c: 1.0 / len(keep) for c in keep}

    if mode == "invvol":
        raw = {}
        for c in COINS:
            v = trailing_vol(panel[c], i, 30)
            m = trailing_mean(panel[c], i, 30)
            if v is None or m is None or m <= 0:
                continue
            raw[c] = 1.0 / v
        if not raw:
            return {}
        tot = sum(raw.values())
        return {c: raw[c] / tot for c in raw}

    if mode == "topk_sign":
        scored = {}
        for c in COINS:
            m7 = trailing_mean(panel[c], i, 7)
            m30 = trailing_mean(panel[c], i, 30)
            if m7 is None or m30 is None or m30 <= 0:
                continue
            scored[c] = m7
        if len(scored) < 2:
            return {}
        keep = sorted(scored, key=scored.get, reverse=True)[:3]
        return {c: 1.0 / len(keep) for c in keep}

    raise ValueError(mode)


def run(mode: str, rebal_every: int, panel: dict[str, list[float]], n_days: int):
    w = {c: 0.0 for c in COINS}
    gross, net, turns, exposure = [], [], [], []
    for i in range(n_days):
        if i % rebal_every == 0:
            new = target_weights(mode, panel, i)
        else:
            new = w
        dw = {c: new.get(c, 0.0) - w.get(c, 0.0) for c in COINS}
        traded = sum(abs(v) for v in dw.values())
        cost_bp = 0.5 * RT_COST_BP * traded
        w = {c: new.get(c, 0.0) for c in COINS}
        g = sum(w[c] * panel[c][i] for c in COINS)          # bp/day
        gross.append(g)
        net.append(g - cost_bp)
        turns.append(cost_bp)
        exposure.append(sum(w.values()))
    return gross, net, turns, exposure


def stats(xs: list[float]) -> dict:
    n = len(xs)
    mu = sum(xs) / n
    sd = st.pstdev(xs) if n > 2 else 0.0
    sharpe = (mu / sd * math.sqrt(365)) if sd > 0 else 0.0
    neg = sum(1 for x in xs if x < 0) / n
    eq, peak, mdd = 0.0, 0.0, 0.0
    for x in xs:
        eq += x
        peak = max(peak, eq)
        mdd = min(mdd, eq - peak)
    return {"n_days": n, "mean_bp_day": round(mu, 4),
            "ann_pct": round(mu * 365 / 100, 3), "sharpe": round(sharpe, 2),
            "neg_day_share": round(neg, 3), "mdd_bp": round(mdd, 1)}


def sharpe_trimmed(xs: list[float], trim_frac: float = 0.01) -> float:
    """Sharpe after dropping the largest |daily| observations."""
    n = len(xs)
    k = max(1, int(n * trim_frac))
    order = sorted(range(n), key=lambda i: abs(xs[i]))
    kept = [xs[i] for i in order[: n - k]]
    mu = sum(kept) / len(kept)
    sd = st.pstdev(kept)
    return round(mu / sd * math.sqrt(365), 2) if sd > 0 else 0.0


def block_bootstrap_ci(xs: list[float], n_boot: int = BOOT_N,
                       block: int = BOOT_BLOCK, seed: int = 20261215) -> list[float]:
    rng = random.Random(seed)
    n = len(xs)
    nblocks = n // block
    if nblocks < 2:
        return [round(sum(xs) / n, 4)] * 2
    means = []
    for _ in range(n_boot):
        tot = 0.0
        for _b in range(nblocks):
            s = rng.randrange(0, n - block)
            tot += sum(xs[s:s + block])
        means.append(tot / (nblocks * block))
    means.sort()
    lo = means[int(0.025 * len(means))]
    hi = means[int(0.975 * len(means))]
    return [round(lo, 4), round(hi, 4)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default="")
    args = ap.parse_args()

    days, panel = build_panel()
    n = len(days)
    print(f"panel: {n} days {days[0]} -> {days[-1]}, {len(COINS)} coins, "
          f"winsor +-{WINSOR_BP:g}bp/day, eval window starts at day {EVAL_START}")

    modes = ["baseline", "topk_funding", "sign_filter", "invvol", "topk_sign"]
    rebal = [1, 7, 30, 90, 180]
    out = {"panel_days": n, "start": days[0], "end": days[-1],
           "eval_start_index": EVAL_START, "winsor_bp": WINSOR_BP,
           "rt_cost_bp": RT_COST_BP, "lag_days": LAG, "results": []}

    hdr = (f"{'mode':<14}{'rebal':>6}{'gross':>8}{'net':>8}{'net ann%':>10}"
           f"{'Sh raw':>8}{'Sh trim':>9}{'CI95 net':>18}{'cost/yr':>9}{'MDD':>9}")
    print(hdr)
    print("-" * len(hdr))
    for mode in modes:
        for r in rebal:
            g, nt, turns, expo = run(mode, r, panel, n)
            g_ev, n_ev = g[EVAL_START:], nt[EVAL_START:]
            gs, ns = stats(g_ev), stats(n_ev)
            ci = block_bootstrap_ci(n_ev)
            cost_yr = sum(turns[EVAL_START:]) / len(n_ev) * 365
            row = {"mode": mode, "rebal_days": r, "gross": gs, "net": ns,
                   "net_sharpe_trimmed": sharpe_trimmed(n_ev),
                   "net_ci95_bp_day": ci,
                   "cost_bp_per_year": round(cost_yr, 1),
                   "avg_exposure": round(sum(expo[EVAL_START:]) / len(n_ev), 3),
                   "in_market_days": sum(1 for e in expo[EVAL_START:] if e > 1e-9)}
            out["results"].append(row)
            print(f"{mode:<14}{r:>6}{gs['mean_bp_day']:>8.3f}{ns['mean_bp_day']:>8.3f}"
                  f"{ns['ann_pct']:>10.3f}{ns['sharpe']:>8.2f}"
                  f"{row['net_sharpe_trimmed']:>9.2f}"
                  f"{str(ci):>18}{cost_yr:>9.1f}{ns['mdd_bp']:>9.1f}")

    valid = [x for x in out["results"] if x["net_ci95_bp_day"][0] > 0]
    best = max(valid, key=lambda x: x["net"]["ann_pct"]) if valid else None
    out["best_positive_ci"] = ({k: best[k] for k in ("mode", "rebal_days")}
                               if best else None)
    print("\nscenarios whose NET mean has a bootstrap CI entirely above 0:")
    if not valid:
        print("  none")
    else:
        for x in valid:
            print(f"  {x['mode']} @ {x['rebal_days']}d: net {x['net']['mean_bp_day']:.3f} "
                  f"bp/day = {x['net']['ann_pct']:.2f}%/yr, CI {x['net_ci95_bp_day']}, "
                  f"Sh(trim) {x['net_sharpe_trimmed']}")
        print(f"\nbest of those: {best['mode']} @ {best['rebal_days']}d "
              f"-> {best['net']['ann_pct']}%/yr net")

    if args.json:
        with open(args.json, "w") as f:
            json.dump(out, f, indent=1)
        print("wrote", args.json)


if __name__ == "__main__":
    main()
