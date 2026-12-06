#!/usr/bin/env python3
"""
CRYPTO-CARRY-SPREAD-01 — Cross-sectional funding-rate carry (MARKET_NEUTRAL)
============================================================================
Spec source : research/hermes_edge_lab/new_strategy_directions_2026-12-05.md (CRYPTO dir 1)
Prereg      : research/hermes_edge_lab/prereg_nextgen_2026-12-05.json (CRYPTO-CARRY-SPREAD-01)
Data        : data/cache/ooshunt/CRYPTO/{funding_*,*}USDT.csv (Binance, cached 2026-12-04)

Universe    : BTC / ETH / SOL / BNB  (the 4 majors of the prereg spec.
              DOGE is excluded: no funding_*.csv cached for it.)

Signal      : each signal day (weekly grid, or spread-inversion day), rank the 4
              majors by trailing 14-print (7-day) mean 8h funding rate.
              Long  = bottom-1 (cheapest funding)
              Short = top-1    (most expensive funding)
Entry       : open of the day after the signal day (no lookahead: signal uses
              funding prints up to 16:00 of the signal day, latest cached print).
Exit        : first of (a) spread inversion — the long leg's trailing funding
              turns above the short leg's — or (b) weekly time stop (7 days
              after signal); both executed at the next day's open.
              Final open position is closed at the last available close.
Cost        : 40 bps RT per leg (hub CRYPTO floor), i.e. 80 bps RT per pair.
IS/OOS      : hub split at 2019-01-01. Funding data starts 2019-09 (BTC),
              2019-11 (ETH), 2020-02 (BNB), 2020-09 (SOL) -> common window
              starts 2020-09; IS sample is empty, ALL trades are OOS.
Portfolio   : 50/50 of the two legs, marked daily; 24/7 market -> Sharpe
              annualized with sqrt(365).
Benchmark   : B&H long BTC only over the identical window (open of first entry
              date -> close of last exit date), reported gross and net of one
              40 bps RT.

Deterministic: single run, no randomness, fixed seeds N/A (pure sort/filter).
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(r"C:/Users/zerou/fte_repo")
CACHE = REPO / "data" / "cache" / "ooshunt" / "CRYPTO"
OUT = REPO / "research" / "hermes_edge_lab" / "submissions" / "funding_carry_crypto_2026-12-05.json"

RULE_ID = "CRYPTO-CARRY-SPREAD-01"
UNIVERSE = ["BTC", "ETH", "SOL", "BNB"]
COST_BPS_RT = 40.0            # per leg round trip (hub CRYPTO floor)
OOS_SPLIT = pd.Timestamp("2019-01-01")
TRAILING_PRINTS = 14          # 7 days of 8h funding
WEEK_HOLD_DAYS = 7
SIG_CUTOFF_H = 16             # last intraday funding print usable on signal day

RULE_TEXT = (
    "Weekly (or on funding-spread inversion) rank the 4 majors by 7d-mean 8h "
    "funding rate; long bottom-1, short top-1; exit at next open when spread "
    "inverts or after 7 days; 40 bps RT per leg."
)


# ---------------------------------------------------------------- data load
def load_funding(symbol: str):
    df = pd.read_csv(CACHE / f"funding_{symbol}USDT.csv")
    df["ts"] = pd.to_datetime(df["Date"])
    df = df.sort_values("ts").reset_index(drop=True)
    return df["ts"].to_numpy(), df["funding_8h_pct"].to_numpy(dtype=float)


def funding_daily_means(symbol: str, dates: pd.DatetimeIndex):
    """Trailing 14-print mean 8h funding (as %) per day; NaN until 14 prints seen.
    Uses only prints with ts <= 16:00 of the day (no lookahead into day close)."""
    ts, vals = load_funding(symbol)
    cutoff = (dates.to_numpy() + np.timedelta64(SIG_CUTOFF_H, "h"))
    j = np.searchsorted(ts, cutoff, side="right") - 1
    csum = np.concatenate([[0.0], np.cumsum(vals)])
    out = np.full(len(dates), np.nan)
    ok = j >= (TRAILING_PRINTS - 1)
    jj = np.where(ok, j, 0)
    out[ok] = (csum[jj[ok] + 1] - csum[jj[ok] + 1 - TRAILING_PRINTS]) / TRAILING_PRINTS
    return out


def load_price(symbol: str) -> pd.DataFrame:
    df = pd.read_csv(CACHE / f"{symbol}USDT.csv")
    df["date"] = pd.to_datetime(df["Date"]).dt.normalize()
    return df.sort_values("date").set_index("date")


# ------------------------------------------------------------------ stats
def t_stat(x):
    x = np.asarray(x, dtype=float)
    n = len(x)
    if n < 2 or x.std(ddof=1) == 0:
        return float("nan")
    return float(x.mean() / (x.std(ddof=1) / math.sqrt(n)))


def pf_ratio(x):
    x = np.asarray(x, dtype=float)
    pos = float(x[x > 0].sum())
    neg = float(-x[x < 0].sum())
    if neg == 0:
        return float("inf") if pos > 0 else float("nan")
    return pos / neg


def summarize(trades: list[dict]) -> dict:
    nets = np.array([t["net_pct"] for t in trades])
    n = len(nets)
    return {
        "n": int(n),
        "win_rate_pct": round(float((nets > 0).mean() * 100), 2) if n else None,
        "mean_net_pct": round(float(nets.mean()), 4) if n else None,
        "t": round(t_stat(nets), 4) if n else None,
        "pf": round(pf_ratio(nets), 4) if n else None,
    }


# ------------------------------------------------------------------- main
def main() -> None:
    prices = {s: load_price(s) for s in UNIVERSE}
    price_dates = sorted(set.intersection(*(set(p.index) for p in prices.values())))
    price_dates = pd.DatetimeIndex(price_dates)

    fmeans = {s: funding_daily_means(s, price_dates) for s in UNIVERSE}
    valid = np.ones(len(price_dates), dtype=bool)
    for s in UNIVERSE:
        valid &= ~np.isnan(fmeans[s])
    dates = list(price_dates[valid])
    n_dates = len(dates)

    open_px = {s: prices[s]["Open"] for s in UNIVERSE}
    close_px = {s: prices[s]["Close"] for s in UNIVERSE}

    # ------------------------------------------------- state machine
    trades: list[dict] = []
    legs_curve: list[dict] = []      # per-leg: entry_i, exit_i (idx), sym, side, entry/exit px
    i, pos = 0, None
    while i < n_dates:
        d = dates[i]
        if pos is None:
            if i + 1 >= n_dates:
                break
            order = sorted(UNIVERSE, key=lambda s: (float(fmeans[s][i]), s))
            long_sym, short_sym = order[0], order[-1]
            entry_i = i + 1
            ed = dates[entry_i]
            pos = {
                "signal_i": i, "long": long_sym, "short": short_sym, "entry_i": entry_i,
                "entry_px_l": float(open_px[long_sym].loc[ed]),
                "entry_px_s": float(open_px[short_sym].loc[ed]),
            }
            i = entry_i
            continue
        held_days = (d - dates[pos["signal_i"]]).days
        fl, fs = fmeans[pos["long"]][i], fmeans[pos["short"]][i]
        inverted = bool(fl > fs)
        if inverted or held_days >= WEEK_HOLD_DAYS:
            reason = "SPREAD_INVERSION" if inverted else "WEEKLY_REBALANCE"
            if i + 1 < n_dates:
                x = dates[i + 1]
                exit_px_l = float(open_px[pos["long"]].loc[x])
                exit_px_s = float(open_px[pos["short"]].loc[x])
            else:
                x, reason = d, "END_OF_DATA"
                exit_px_l = float(close_px[pos["long"]].loc[x])
                exit_px_s = float(close_px[pos["short"]].loc[x])
            sig_ts = dates[pos["signal_i"]].strftime("%Y-%m-%d")
            ent_ts = dates[pos["entry_i"]].strftime("%Y-%m-%d")
            exi_ts = x.strftime("%Y-%m-%d")
            hold_days = (x - dates[pos["entry_i"]]).days
            for side, sym, ep, xp in (
                ("LONG", pos["long"], pos["entry_px_l"], exit_px_l),
                ("SHORT", pos["short"], pos["entry_px_s"], exit_px_s),
            ):
                gross = (xp / ep - 1.0) * 100.0 if side == "LONG" else (ep / xp - 1.0) * 100.0
                trades.append({
                    "symbol": f"{sym}USDT",
                    "side": side,
                    "signal_ts": sig_ts,
                    "entry_ts": ent_ts,
                    "entry_px": round(ep, 8),
                    "exit_ts": exi_ts,
                    "exit_px": round(xp, 8),
                    "exit_reason": reason,
                    "cost_bps_rt": COST_BPS_RT,
                    "gross_pct": round(gross, 4),
                    "net_pct": round(gross - COST_BPS_RT / 100.0, 4),
                    "hold_days": int(hold_days),
                    "rule": RULE_ID,
                    "tier": "BACKTEST",
                })
            legs_curve.append({
                "entry_i": pos["entry_i"], "exit_i": i,
                "long": (pos["long"], pos["entry_px_l"], exit_px_l),
                "short": (pos["short"], pos["entry_px_s"], exit_px_s),
            })
            pos = None
            continue  # re-signal at the same day's close
        i += 1

    if not trades:
        raise SystemExit("no trades generated — check data overlap")

    # ------------------------------------------- daily portfolio curve
    first_entry = min(l["entry_i"] for l in legs_curve)
    last_exit = max(l["exit_i"] for l in legs_curve)
    day_gross = np.zeros(n_dates)
    day_events = np.zeros(n_dates, dtype=int)   # leg entry/exit events (cost driver)

    for leg in legs_curve:
        ei, xi = leg["entry_i"], leg["exit_i"]
        for side, (sym, ep, xp) in (("long", leg["long"]), ("short", leg["short"])):
            day_events[ei] += 1
            day_events[xi] += 1
            op = open_px[sym].loc[dates[ei]]
            cp = close_px[sym].loc[dates[ei]]
            day_gross[ei] += 0.5 * ((cp / op - 1.0) if side == "long" else (op / cp - 1.0))
            for t in range(ei + 1, xi):
                c1, c0 = close_px[sym].loc[dates[t]], close_px[sym].loc[dates[t - 1]]
                day_gross[t] += 0.5 * ((c1 / c0 - 1.0) if side == "long" else (c0 / c1 - 1.0))
            c_prev = close_px[sym].loc[dates[xi - 1]]
            o_x = open_px[sym].loc[dates[xi]]
            day_gross[xi] += 0.5 * ((o_x / c_prev - 1.0) if side == "long" else (c_prev / o_x - 1.0))

    # cost: 40 bps RT per leg = 20 bps at entry + 20 bps at exit, each leg = 50% of book
    cost_per_event = 0.5 * (COST_BPS_RT / 2.0) / 10000.0   # 0.5 * 0.002 = 0.001
    day_net = day_gross - cost_per_event * day_events
    window = slice(first_entry, last_exit + 1)
    r = day_net[window]
    equity = np.cumprod(1.0 + r)
    strat_total_pct = (equity[-1] - 1.0) * 100.0
    sharpe = float(r.mean() / r.std(ddof=1) * math.sqrt(365)) if r.std(ddof=1) > 0 else float("nan")
    peak = np.maximum.accumulate(equity)
    max_dd_pct = float((1.0 - equity / peak).max() * 100.0)

    # ------------------------------------------------- B&H benchmark (long BTC)
    be = dates[first_entry]
    bx = dates[last_exit]
    btc_entry = float(open_px["BTC"].loc[be])
    btc_exit = float(close_px["BTC"].loc[bx])
    bh_pct = (btc_exit / btc_entry - 1.0) * 100.0
    bh_net_pct = bh_pct - COST_BPS_RT / 100.0  # one 40 bps RT
    excess_pct = strat_total_pct - bh_pct

    # --------------------------------------------------- OOS / IS split
    oos = [t for t in trades if t["entry_ts"] >= OOS_SPLIT.strftime("%Y-%m-%d")]
    is_ = [t for t in trades if t["entry_ts"] < OOS_SPLIT.strftime("%Y-%m-%d")]

    # pair-level (rebalance) net = mean of the two legs' nets
    pairs = {}
    for t in oos:
        pairs.setdefault((t["signal_ts"], t["entry_ts"]), []).append(t["net_pct"])
    pair_nets = np.array([np.mean(v) for v in pairs.values()])

    # falsifier check: does the funding spread predict the next-7d return gap?
    spreads, gaps = [], []
    for leg in legs_curve:
        si = leg["entry_i"] - 1
        if si < 0:
            continue
        long_sym, ep_l, _ = leg["long"]
        short_sym, ep_s, _ = leg["short"]
        spread = float(fmeans[short_sym][si] - fmeans[long_sym][si])
        k = min(leg["entry_i"] + 7, n_dates - 1)
        ret_l = float(close_px[long_sym].loc[dates[k]] / ep_l - 1.0)
        ret_s = float(close_px[short_sym].loc[dates[k]] / ep_s - 1.0)
        spreads.append(spread)
        gaps.append((ret_l - ret_s) * 100.0)
    spreads, gaps = np.array(spreads), np.array(gaps)
    corr_r = float(np.corrcoef(spreads, gaps)[0, 1]) if len(spreads) > 2 else float("nan")

    # ------------------------------------------------------------- output
    stats_oos = summarize(oos)
    exit_counts: dict[str, int] = {}
    for t in oos:
        exit_counts[t["exit_reason"]] = exit_counts.get(t["exit_reason"], 0) + 1
    long_legs = [t for t in oos if t["side"] == "LONG"]
    short_legs = [t for t in oos if t["side"] == "SHORT"]

    verdict = {
        "n_pass": bool(stats_oos["n"] >= 100),
        "mean_net_pass": bool((stats_oos["mean_net_pct"] or -1) > 0),
        "spread_predicts_7d_gap": bool(corr_r > 0) if not math.isnan(corr_r) else None,
        "bh_excess_pass": bool(excess_pct > 0),
        "all_pass": bool(
            stats_oos["n"] >= 100 and (stats_oos["mean_net_pct"] or -1) > 0
            and excess_pct > 0
        ),
        "note": (
            "Backtest tier caps verdict at CANDIDATE. Pipeline: 3-model FreeLLMAPI "
            "review -> deterministic engine -> verdict -> forward tracker. "
            "DOGE excluded (no funding cache); universe follows prereg BTC/ETH/SOL/BNB."
        ),
    }

    out = {
        "protocol": "strategy-submission/v1",
        "generated_at": "2026-12-05",
        "agent": "hermes",
        "id": RULE_ID,
        "name": "Cross-sectional funding-rate carry (long cheapest / short most-expensive funding)",
        "asset_class": "CRYPTO",
        "side": "MARKET_NEUTRAL",
        "status": "SUBMITTED",
        "prereg_id": "CRYPTO-CARRY-SPREAD-01",
        "prereg_file": "research/hermes_edge_lab/prereg_nextgen_2026-12-05.json",
        "spec_source": "research/hermes_edge_lab/new_strategy_directions_2026-12-05.md#CRYPTO",
        "rule": RULE_TEXT,
        "data_source": "binance (cached data/cache/ooshunt/CRYPTO/)",
        "data_window": {
            "funding_start": {
                "BTCUSDT": "2019-09-10", "ETHUSDT": "2019-11-27",
                "BNBUSDT": "2020-02-10", "SOLUSDT": "2020-09-13",
            },
            "funding_end": "2026-12-04 16:00 UTC (all 4)",
            "common_window_start": dates[0].strftime("%Y-%m-%d"),
            "common_window_end": dates[-1].strftime("%Y-%m-%d"),
            "note": "DOGE excluded: no funding_DOGEUSDT.csv cached. 4 majors = prereg universe.",
        },
        "universe": [f"{s}USDT" for s in UNIVERSE],
        "cost_bps_rt": COST_BPS_RT,
        "hold": "1 week (or spread inversion)",
        "required_n": 100,
        "falsifier": (
            "Mean net <= 0 at n>=100, OR the spread between long and short leg's "
            "funding doesn't predict the next 7d return gap."
        ),
        "engine": {
            "funding_metric": "trailing 14-print (7d) mean of 8h funding_rate_pct, prints <= 16:00 of signal day",
            "rank": "ascending by metric; long=bottom-1, short=top-1 (4-symbol cross-section)",
            "entry": "open of day after signal day",
            "exit": "min(weekly 7d time stop, spread inversion long_funding>short_funding), executed at next open; END_OF_DATA close at last close",
            "is_oos_split": "2019-01-01 (hub convention); IS empty by data availability, all trades OOS",
            "portfolio": "50/50 legs, daily mark, 24/7, Sharpe x sqrt(365)",
            "cost": "40 bps RT per leg charged half at entry / half at exit",
            "deterministic": True,
        },
        "evidence": {
            "tier": "BACKTEST",
            "window": f"{oos[0]['entry_ts']} to {oos[-1]['exit_ts']}",
            "universe": [f"{s}USDT" for s in UNIVERSE],
            "is": {
                "n": len(is_),
                "note": "No IS sample: 4-major funding overlap starts 2020-09 (SOL); BTC/ETH alone from 2019-09/11 but a 2-symbol cross-section does not satisfy the 4-major spec.",
            },
            "oos": {
                **stats_oos,
                "n_pairs": int(len(pair_nets)),
                "t_pair": round(t_stat(pair_nets), 4),
                "sharpe_daily_ann": round(sharpe, 4),
                "max_dd_pct": round(max_dd_pct, 4),
                "total_net_pct": round(strat_total_pct, 4),
                "exit_reasons": exit_counts,
                "mean_hold_days": round(float(np.mean([t["hold_days"] for t in oos])), 2),
            },
            "legs": {
                "long": summarize(long_legs),
                "short": summarize(short_legs),
            },
            "falsifier_check": {
                "spread_vs_next7d_gap_pearson_r": round(corr_r, 4),
                "n_pairs": int(len(spreads)),
                "mean_funding_spread_pct": round(float(spreads.mean()), 5),
                "mean_next7d_return_gap_pct": round(float(gaps.mean()), 4),
            },
            "trades": oos,
        },
        "benchmark": {
            "name": "B&H long BTCUSDT only (identical window)",
            "entry": {"ts": be.strftime("%Y-%m-%d"), "px": round(btc_entry, 2)},
            "exit": {"ts": bx.strftime("%Y-%m-%d"), "px": round(btc_exit, 2)},
            "btc_hold_pct_gross": round(bh_pct, 4),
            "btc_hold_pct_net_one_rt": round(bh_net_pct, 4),
            "strategy_total_net_pct": round(strat_total_pct, 4),
            "excess_vs_bh_pct": round(excess_pct, 4),
            "excess_vs_bh_net_one_rt_pct": round(excess_pct - COST_BPS_RT / 100.0, 4),
            "passes_bh_excess_bar": bool(excess_pct > 0),
        },
        "verdict_input": verdict,
    }

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")

    # ------------------------------------------------- console summary
    print(json.dumps({
        "trades_total": len(trades),
        "oos": {k: v for k, v in stats_oos.items()},
        "n_pairs": int(len(pair_nets)),
        "t_pair": round(t_stat(pair_nets), 4),
        "sharpe": round(sharpe, 4),
        "max_dd_pct": round(max_dd_pct, 4),
        "strategy_total_net_pct": round(strat_total_pct, 4),
        "btc_bh_pct": round(bh_pct, 4),
        "excess_pct": round(excess_pct, 4),
        "bh_bar_pass": bool(excess_pct > 0),
        "legs": {"long": summarize(long_legs), "short": summarize(short_legs)},
        "exit_reasons": exit_counts,
        "spread_corr": round(corr_r, 4),
        "window": [oos[0]["entry_ts"], oos[-1]["exit_ts"]],
        "out_file": str(OUT),
    }, indent=1))


if __name__ == "__main__":
    main()
