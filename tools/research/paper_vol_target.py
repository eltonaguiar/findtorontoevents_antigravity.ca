#!/usr/bin/env python3
"""Replay the paper book under flat sizing vs vol-target sizing.

Same trades, same entries, same exits, same costs — only the notional each trade
carries changes. That makes the comparison an isolated test of the sizing rule:

    flat  : every trade carries NOTIONAL
    vt    : every trade carries NOTIONAL * clip(median_forecast / forecast, 0.5, 1.5)
    vt_eq : vt rescaled so mean notional equals NOTIONAL (isolates the *shaping*
            of risk from the change in average exposure)

The multiplier comes from `paper_trading.vol_sizing`, i.e. exactly the rule now
wired into `portfolio_manager._try_open_position`. Row t's weight uses daily data
through t-1, so a trade opened on day t never sees day t's close.

Capital base is the peak concurrent flat notional of the book, so the equity curve
is an unlevered book (100 % invested at its busiest) rather than an arbitrary
number. Both books share the same base.

Two books are replayed:
  * paper_book     — paper_trading/data/closed_picks.json (the book itself)
  * forward_ledger — reports/forward_observations.jsonl (the forward test record)

Coverage is reported explicitly: symbols with no cached daily history keep a 1.0x
multiplier in both books, which biases the comparison toward the null, not toward
a flattering result.

Writes research/PAPER_VOL_TARGET_2026-11-30.json
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "tools" / "research"))

from risk_metrics import compare, fmt, perf  # noqa: E402
from paper_trading.vol_sizing import har_weights, weight_at  # noqa: E402

NOTIONAL = 1000.0
PPY = 365
BLOCK = 5
N_BOOT = 2000
SEED = 20261130


def _day(ts) -> pd.Timestamp:
    t = pd.Timestamp(ts)
    return t.tz_convert("UTC").normalize() if t.tzinfo else t.normalize()


def load_paper_book(path: Path) -> list[dict]:
    rows = []
    for p in json.loads(path.read_text()):
        try:
            ret = float(p["pnl_pct"])
        except (KeyError, TypeError, ValueError):
            continue
        if not (p.get("entry_date") and p.get("exit_date")):
            continue
        rows.append({
            "symbol": p["symbol"],
            "side": p.get("direction"),
            "opened_at": p["entry_date"],
            "closed_at": p["exit_date"],
            "ret_pct": ret,
            "strategy": p.get("strategy_name") or p.get("strategy"),
        })
    return rows


def load_forward_ledger(path: Path) -> list[dict]:
    rows = []
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        sym = r.get("symbol")
        if not sym or not (r.get("opened_at") and r.get("closed_at")):
            continue
        ret = r.get("realised_return_pct")
        if ret is None:
            entry_px, exit_px = r.get("entry_px"), r.get("exit_px")
            if not (entry_px and exit_px):
                continue
            raw = (float(exit_px) / float(entry_px) - 1.0) * 100.0
            ret = raw if str(r.get("side", "")).upper() == "LONG" else -raw
        try:
            ret = float(ret)
        except (TypeError, ValueError):
            continue
        if not np.isfinite(ret):
            continue
        rows.append({
            "symbol": sym,
            "side": r.get("side"),
            "opened_at": r["opened_at"],
            "closed_at": r["closed_at"],
            "ret_pct": ret,
            "strategy": r.get("hypothesis_id"),
        })
    return rows


def attach_multipliers(trades: list[dict]) -> list[dict]:
    """One HAR fit per symbol, then a look-ahead-free lookup per trade date."""
    frames: dict[str, pd.DataFrame | None] = {}
    out = []
    for t in trades:
        sym = t["symbol"]
        if sym not in frames:
            frames[sym] = har_weights(sym)
        hit = weight_at(frames[sym], t["opened_at"])
        row = dict(t)
        row["mult"] = float(hit["multiplier"]) if hit else 1.0
        row["applied"] = hit is not None
        row["pred_bps"] = hit.get("predicted_abs_ret_bps") if hit else None
        out.append(row)
    return out


def peak_concurrent_notional(trades: list[dict]) -> float:
    """Largest sum of open notional on any day (flat sizing)."""
    starts = [_day(t["opened_at"]) for t in trades]
    ends = [_day(t["closed_at"]) for t in trades]
    if not starts:
        return NOTIONAL
    grid = pd.date_range(min(starts), max(ends), freq="D")
    delta = np.zeros(len(grid) + 1)
    for s, e in zip(starts, ends):
        i = int(grid.searchsorted(s, side="left"))
        j = int(grid.searchsorted(e, side="left")) + 1
        delta[i] += NOTIONAL
        delta[min(j, len(grid))] -= NOTIONAL
    return float(np.max(np.cumsum(delta[: len(grid)])) or NOTIONAL)


def daily_returns(trades: list[dict], grid: pd.DatetimeIndex, capital: float,
                  scale: float = 1.0) -> pd.Series:
    pnl = pd.Series(0.0, index=grid)
    for t in trades:
        day = _day(t["closed_at"])
        if day in pnl.index:
            pnl.loc[day] += NOTIONAL * scale * t["mult"] * t["ret_pct"] / 100.0
    return pnl / capital


def _block_sample(rng: np.random.Generator, n: int) -> np.ndarray:
    n_blocks = int(np.ceil(n / BLOCK))
    starts = rng.integers(0, max(1, n - BLOCK + 1), size=n_blocks)
    idx = np.concatenate([np.arange(s, s + BLOCK) for s in starts])[:n]
    return np.clip(idx, 0, n - 1)


def bootstrap_delta(cand: pd.Series, base: pd.Series) -> dict | None:
    """Day-level block bootstrap CI for the Sharpe / MDD difference."""
    if len(base) < 30:
        return None
    rng = np.random.default_rng(SEED)
    c_arr, b_arr = cand.to_numpy(), base.to_numpy()
    ds, dm = [], []
    for _ in range(N_BOOT):
        pick = _block_sample(rng, len(b_arr))
        c = perf(c_arr[pick], ppy=PPY)
        b = perf(b_arr[pick], ppy=PPY)
        if "sharpe" in c and "sharpe" in b:
            ds.append(c["sharpe"] - b["sharpe"])
            dm.append(c["max_drawdown_pct"] - b["max_drawdown_pct"])
    if not ds:
        return None
    ds, dm = np.array(ds), np.array(dm)
    return {
        "sharpe_delta_ci95": [float(np.percentile(ds, 2.5)), float(np.percentile(ds, 97.5))],
        "sharpe_delta_mean": float(ds.mean()),
        "p_sharpe_improves": float((ds > 0).mean()),
        "mdd_delta_pp_ci95": [float(np.percentile(dm, 2.5)), float(np.percentile(dm, 97.5))],
        "p_mdd_shallower": float((dm > 0).mean()),
        "n_days": int(len(base)),
        "block": BLOCK,
        "draws": N_BOOT,
    }


def placebo_delta(trades: list[dict], grid: pd.DatetimeIndex, capital: float,
                  observed: float, n: int = 500) -> dict | None:
    """Shuffle the multipliers across trades and see how often chance matches the gain.

    If the +dSharpe is real, the observed value should sit far in the right tail of
    the placebo distribution. If it sits inside it, the sizing rule is not doing the
    work — the sample is.
    """
    base = perf(daily_returns([dict(t, mult=1.0) for t in trades], grid, capital), ppy=PPY)
    if "sharpe" not in base or not np.isfinite(observed):
        return None
    rng = np.random.default_rng(SEED + 1)
    mults = np.array([t["mult"] for t in trades])
    deltas, mdd = [], []
    for _ in range(n):
        perm = rng.permutation(mults)
        c = perf(daily_returns([dict(t, mult=m) for t, m in zip(trades, perm)],
                               grid, capital), ppy=PPY)
        if "sharpe" in c:
            deltas.append(c["sharpe"] - base["sharpe"])
            mdd.append(c["max_drawdown_pct"] - base["max_drawdown_pct"])
    if not deltas:
        return None
    d, m = np.array(deltas), np.array(mdd)
    return {
        "draws": int(len(d)),
        "mean": round(float(d.mean()), 4),
        "sd": round(float(d.std(ddof=1)), 4),
        "p50": round(float(np.percentile(d, 50)), 4),
        "p95": round(float(np.percentile(d, 95)), 4),
        "p_value": round(float((d >= observed).mean()), 4),
        "observed_delta": round(float(observed), 4),
        "mdd_p95_pp": round(float(np.percentile(m, 95)), 4),
        "mdd_p50_pp": round(float(np.percentile(m, 50)), 4),
        "mdd_p95_abs_pp": round(float(np.max(np.abs(m))), 4),
    }


def attribution(trades: list[dict]) -> dict:
    """Where the sizing change puts or removes money, by forecast-vol tercile."""
    covered = [t for t in trades if t["applied"] and t["pred_bps"]]
    if len(covered) < 6:
        return {"n_covered": len(covered), "note": "too few covered trades for terciles"}
    preds = np.array([t["pred_bps"] for t in covered])
    q1, q2 = np.quantile(preds, [1 / 3, 2 / 3])
    buckets: dict[str, list[dict]] = {"calm": [], "mid": [], "volatile": []}
    for t in covered:
        key = "calm" if t["pred_bps"] <= q1 else ("mid" if t["pred_bps"] <= q2 else "volatile")
        buckets[key].append(t)
    out = {"n_covered": len(covered), "tercile_cuts_bps": [round(float(q1), 1),
                                                           round(float(q2), 1)]}
    for name, group in buckets.items():
        flat = sum(NOTIONAL * t["ret_pct"] / 100 for t in group)
        vt = sum(NOTIONAL * t["mult"] * t["ret_pct"] / 100 for t in group)
        out[name] = {
            "n": len(group),
            "mean_mult": round(float(np.mean([t["mult"] for t in group])), 3),
            "mean_ret_pct": round(float(np.mean([t["ret_pct"] for t in group])), 4),
            "flat_pnl_usd": round(flat, 2),
            "vt_pnl_usd": round(vt, 2),
            "delta_usd": round(vt - flat, 2),
            "hit_rate": round(float(np.mean([t["ret_pct"] > 0 for t in group])), 3),
        }
    return out


def _clean(obj):
    if isinstance(obj, dict):
        return {k: _clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean(v) for v in obj]
    if isinstance(obj, (np.floating, float)):
        v = float(obj)
        return None if not math.isfinite(v) else v
    if isinstance(obj, np.integer):
        return int(obj)
    return obj


def replay(name: str, trades: list[dict], inferential: bool) -> dict:
    trades = sorted(trades, key=lambda t: t["closed_at"])
    flat_mult = [dict(t, mult=1.0, applied=False, pred_bps=None) for t in trades]
    mean_mult = float(np.mean([t["mult"] for t in trades])) or 1.0

    capital = peak_concurrent_notional(trades)
    grid = pd.date_range(_day(trades[0]["opened_at"]), _day(trades[-1]["closed_at"]), freq="D")

    flat = daily_returns(flat_mult, grid, capital)
    vt = daily_returns(trades, grid, capital)
    vt_eq = daily_returns(trades, grid, capital, scale=1.0 / mean_mult)

    covered = [t for t in trades if t["applied"]]
    weighted_ret = float(np.sum([t["mult"] * t["ret_pct"] for t in trades])
                         / np.sum([t["mult"] for t in trades]))
    res = {
        "book": name,
        "n_trades": len(trades),
        "n_symbols": len({t["symbol"] for t in trades}),
        "n_with_forecast": len(covered),
        "coverage_pct_of_trades": round(100.0 * len(covered) / len(trades), 1) if trades else 0.0,
        "window": [str(_day(trades[0]["opened_at"]).date()),
                   str(_day(trades[-1]["closed_at"]).date())],
        "n_active_days": int(len(grid)),
        "n_days_with_close": int((flat != 0).sum()),
        "capital_base_usd": round(capital, 2),
        "inferential": inferential,
        "multipliers": {
            "min": round(float(np.min([t["mult"] for t in trades])), 3),
            "mean": round(mean_mult, 3),
            "max": round(float(np.max([t["mult"] for t in trades])), 3),
            "n_shrunk": sum(1 for t in trades if t["mult"] < 0.999),
            "n_grown": sum(1 for t in trades if t["mult"] > 1.001),
        },
        "mean_trade_ret_pct": {"flat": round(float(np.mean([t["ret_pct"] for t in trades])), 4),
                               "vol_target": round(weighted_ret, 4)},
        "flat": dict(perf(flat, ppy=PPY), total_pnl_usd=round(float(flat.sum() * capital), 2)),
        "vol_target": dict(perf(vt, ppy=PPY), total_pnl_usd=round(float(vt.sum() * capital), 2)),
        "vol_target_exposure_matched": dict(
            perf(vt_eq, ppy=PPY), total_pnl_usd=round(float(vt_eq.sum() * capital), 2)),
        "delta_raw": compare(vt, flat, ppy=PPY)["delta"],
        "delta_exposure_matched": compare(vt_eq, flat, ppy=PPY)["delta"],
        "bootstrap": bootstrap_delta(vt, flat),
        "attribution": attribution(trades),
    }
    observed = None
    if "sharpe" in res["vol_target"] and "sharpe" in res["flat"]:
        observed = res["vol_target"]["sharpe"] - res["flat"]["sharpe"]
    res["placebo"] = (placebo_delta(trades, grid, capital, observed)
                       if inferential and observed is not None else None)
    return res


def _p(m: dict) -> str:
    return fmt(m) if "sharpe" in m else f"n={m.get('n')} (too few days for Sharpe/MDD)"


def print_block(res: dict) -> None:
    d, de = res["delta_raw"], res["delta_exposure_matched"]
    print(f"\n=== {res['book']} — {res['n_trades']} trades, {res['n_active_days']} calendar days, "
          f"{res['n_days_with_close']} with a close, {res['window'][0]}..{res['window'][1]}")
    print(f"    coverage {res['n_with_forecast']}/{res['n_trades']} trades "
          f"({res['coverage_pct_of_trades']}%)  mult "
          f"{res['multipliers']['min']}..{res['multipliers']['max']} "
          f"(mean {res['multipliers']['mean']}), shrunk {res['multipliers']['n_shrunk']}, "
          f"grown {res['multipliers']['n_grown']}  capital ${res['capital_base_usd']:,.0f}")
    print(f"    flat     {_p(res['flat'])}  pnl ${res['flat']['total_pnl_usd']:,.2f}")
    print(f"    vol-tgt  {_p(res['vol_target'])}  pnl ${res['vol_target']['total_pnl_usd']:,.2f}")
    print(f"    vt(eq-w) {_p(res['vol_target_exposure_matched'])}  "
          f"pnl ${res['vol_target_exposure_matched']['total_pnl_usd']:,.2f}")
    if "sharpe" in res["flat"]:
        print(f"    dSharpe raw {d['sharpe']:+.3f} | dMDD raw {d['max_drawdown_pct']:+.2f}pp"
              f" || dSharpe eq-w {de['sharpe']:+.3f} | dMDD eq-w {de['max_drawdown_pct']:+.2f}pp")
    print(f"    mean trade ret: flat {res['mean_trade_ret_pct']['flat']:+.4f}% -> "
          f"vt {res['mean_trade_ret_pct']['vol_target']:+.4f}%")
    b = res["bootstrap"]
    if b:
        print(f"    bootstrap dSharpe 95%CI [{b['sharpe_delta_ci95'][0]:+.3f}, "
              f"{b['sharpe_delta_ci95'][1]:+.3f}]  P(improves)={b['p_sharpe_improves']:.2f}")
        print(f"    bootstrap dMDD    95%CI [{b['mdd_delta_pp_ci95'][0]:+.2f}, "
              f"{b['mdd_delta_pp_ci95'][1]:+.2f}]pp  P(shallower)={b['p_mdd_shallower']:.2f}")
    else:
        print("    bootstrap: skipped (fewer than 30 calendar days)")
    pl = res.get("placebo")
    if pl:
        print(f"    placebo (multipliers shuffled, {pl['draws']} draws): Sharpe mean {pl['mean']:+.3f} "
              f"p95 {pl['p95']:+.3f} | observed {pl['observed_delta']:+.3f} -> "
              f"p={pl['p_value']:.3f}")
        print(f"    placebo MDD: chance alone moves MDD by up to {pl['mdd_p95_abs_pp']:.2f}pp "
              f"(p95 {pl['mdd_p95_pp']:+.2f}pp)")
    if "calm" in res["attribution"]:
        for k in ("calm", "mid", "volatile"):
            v = res["attribution"][k]
            print(f"    {k:9s} n={v['n']:3d} mult={v['mean_mult']:.2f} "
                  f"flat ${v['flat_pnl_usd']:9.2f} vt ${v['vt_pnl_usd']:9.2f} "
                  f"delta ${v['delta_usd']:9.2f} hit {v['hit_rate']:.0%}")


def main() -> int:
    books = {}
    paper_path = REPO_ROOT / "paper_trading" / "data" / "closed_picks.json"
    if paper_path.exists():
        books["paper_book"] = replay("paper_book", attach_multipliers(load_paper_book(paper_path)),
                                     inferential=False)
    fwd_path = REPO_ROOT / "reports" / "forward_observations.jsonl"
    if fwd_path.exists():
        books["forward_ledger"] = replay("forward_ledger",
                                         attach_multipliers(load_forward_ledger(fwd_path)),
                                         inferential=True)

    doc = {
        "protocol": ("same trades, same costs; only notional changes. multiplier = "
                     "clip(expanding_median_HAR_forecast / forecast, 0.5, 1.5) decided from "
                     "daily data through the prior close via paper_trading.vol_sizing"),
        "config": {"notional_usd": NOTIONAL, "ppy": PPY, "capital_base": "peak concurrent "
                   "flat notional", "bootstrap_block_days": BLOCK, "bootstrap_draws": N_BOOT},
        "books": books,
    }
    out = REPO_ROOT / "research" / "PAPER_VOL_TARGET_2026-11-30.json"
    out.write_text(json.dumps(_clean(doc), indent=1))
    for res in books.values():
        print_block(res)
    print(f"\nwrote {out.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
