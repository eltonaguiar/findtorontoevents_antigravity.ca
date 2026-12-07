#!/usr/bin/env python3
"""Point-in-time universe check for the equity momentum frontier entries.

The registered xs_momentum specs rank a FIXED three-name universe (AAPL, MSFT,
NVDA) that was chosen in 2026 -- a current-winner set. Their backtest evidence is
therefore survivorship-selected upward, and the registry entries say so. This tool
measures how much of the effect is the universe by re-running the identical rule
against every US-listed symbol in the cached panel that was ELIGIBLE at each entry
date, instead of the three names that won later.

Eligibility is decided from data availability only: the symbol must have at least
`lookback + 2` bars before the month-end and must have traded within the last 21
bars (still listed). No 2026 knowledge enters the ranking.

Honest scope: the cached panel itself contains names that exist today, so delisted
symbols are absent. This check removes "picked because it won" bias, NOT delisting
bias -- the report says which is which and never treats a HOLDS as a clean result.

    python3 tools/pit_universe_check.py            # measure + write report
    python3 tools/pit_universe_check.py --json

PAPER ONLY.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.registry_measure import COST, frame, mk  # noqa: E402
from tools.strategy_frontier_loop import _clustered_t  # noqa: E402

PANEL = os.path.join(ROOT, "data", "cache", "hub_scan")
OUT_JSON = os.path.join(ROOT, "reports", "forward", "pit_universe_check.json")
OUT_MD = os.path.join(ROOT, "reports", "forward", "pit_universe_check.md")

# US-listed price series only. Crypto (…-USD), FX (…=X), futures (…_F) and index
# levels (VIX/VIX3M/TNX/SPX) are different asset classes and are excluded so the
# comparison stays an EQUITY comparison.
EXCLUDE_SUFFIX = ("-USD", "=X", "_F", "_X")
EXCLUDE_NAMES = {"VIX", "VIX3M", "TNX", "SPX", "ACQUISITION_MANIFEST.json"}

GATE_T = 2.69          # same frozen forward gate as the registry entries
LOOKBACKS = (21, 63, 126)
TOP_KS = (1, 2)
HOLD = 63
COST_BPS = COST["EQUITY"]


def panel_symbols():
    out = []
    for name in sorted(os.listdir(PANEL)):
        if not name.endswith("_1d.csv"):
            continue
        sym = name[: -len("_1d.csv")]
        if sym.endswith(EXCLUDE_SUFFIX) or sym in EXCLUDE_NAMES:
            continue
        out.append(sym)
    return out


def load_frames(symbols):
    frames = {}
    for s in symbols:
        d = frame(s)
        if d is None or len(d) < 300:
            continue
        frames[s] = d
    return frames


def eligible_symbols(frames, month_end, lookback):
    """Symbols tradeable at `month_end` with enough history to rank."""
    out = {}
    for s, df in frames.items():
        pos = df.index.get_indexer([month_end], method="ffill")[0]
        if pos < lookback + 2:
            continue
        # still listed: traded within the last 21 bars
        if pos < 21:
            continue
        out[s] = pos
    return out


def spec_trades(frames, lookback, top_k):
    """Monthly top-k by lookback return over the PIT-eligible panel."""
    if not frames:
        return [], 0
    cal = max(frames.values(), key=len)
    ends = list(cal.groupby(cal.index.to_period("M")).tail(1).index)
    trades, eligible_counts = [], []
    for m in ends:
        scores = []
        for s, pos in eligible_symbols(frames, m, lookback).items():
            df = frames[s]
            ret = float(df["close"].iloc[pos] / df["close"].iloc[pos - lookback] - 1.0)
            scores.append((ret, s, pos, df))
        eligible_counts.append(len(scores))
        if len(scores) < top_k + 1:
            continue
        scores.sort(reverse=True)
        for _, s, pos, df in scores[:top_k]:
            i = pos + 1
            if i >= len(df) - 1:
                continue
            j = min(i + HOLD, len(df) - 1)
            trades.append(mk(s, "LONG", i, float(df["open"].iloc[i]), j,
                             float(df["close"].iloc[j]), "TIME", df, COST_BPS))
    med = sorted(eligible_counts)[len(eligible_counts) // 2] if eligible_counts else 0
    return trades, med


def _score(trades):
    if not trades:
        return {"n": 0, "mean_net_pct": None, "t_raw": None,
                "t_clustered": None, "clusters": 0}
    vals = [t["net_pct"] for t in trades]
    n = len(vals)
    mean = sum(vals) / n
    var = sum((x - mean) ** 2 for x in vals) / (n - 1) if n > 1 else 0.0
    t_raw = mean / ((var / n) ** 0.5) if n > 1 and var > 0 else None
    t_cl, k = _clustered_t(trades)
    return {"n": n, "mean_net_pct": round(mean, 2),
            "t_raw": round(t_raw, 2) if t_raw is not None else None,
            "t_clustered": round(t_cl, 2) if t_cl is not None else None,
            "clusters": k}


def _symbols_used(trades):
    seen = {}
    for t in trades:
        seen[t["symbol"]] = seen.get(t["symbol"], 0) + 1
    return dict(sorted(seen.items(), key=lambda kv: -kv[1])[:6])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    syms = panel_symbols()
    frames = load_frames(syms)
    pit, fixed3 = {}, {}
    for look in LOOKBACKS:
        for k in TOP_KS:
            trades, med = spec_trades(frames, look, k)
            rec = _score(trades)
            rec["median_eligible_symbols"] = med
            rec["top_symbols"] = _symbols_used(trades)
            if not trades or rec["mean_net_pct"] is None:
                rec["verdict"] = "CANNOT_MEASURE"
            elif rec["mean_net_pct"] > 0 and rec["t_clustered"] is not None \
                    and rec["t_clustered"] >= GATE_T:
                rec["verdict"] = "HOLDS_ON_PIT_UNIVERSE"
            else:
                rec["verdict"] = "UNIVERSE_DEPENDENT"
            pit["lb%d_top%d" % (look, k)] = rec

    # The fixed three-name set, measured the same way, for the comparison.
    eq = {s: frames[s] for s in ("AAPL", "MSFT", "NVDA") if s in frames}
    for look in LOOKBACKS:
        for k in TOP_KS:
            trades, _ = spec_trades(eq, look, k)
            fixed3["lb%d_top%d" % (look, k)] = _score(trades)

    doc = {"generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
           "panel_symbols": len(syms), "frames_loaded": len(frames),
           "symbols": sorted(frames),
           "cost_bps_rt": COST_BPS, "hold_bars": HOLD, "gate_t": GATE_T,
           "pit": pit, "fixed_three": fixed3,
           "scope_note": ("PIT eligibility moves the universe from 3 winners to every "
                          "listed name eligible at each entry date. It removes "
                          "selection-by-hindsight; it cannot remove delisting bias, "
                          "because the panel only holds symbols that still exist.")}

    lines = ["# Point-in-time universe check — equity momentum frontier entries", "",
             "Generated %s UTC · %d panel symbols, %d usable US listings · "
             "cost %d bps · hold %d bars · gate clustered t ≥ %.2f"
             % (doc["generated_at"], len(syms), len(frames), COST_BPS, HOLD, GATE_T), "",
             "The registered specs rank a fixed AAPL/MSFT/NVDA set chosen in 2026. This "
             "re-runs the same rule on every US name that was eligible at each entry "
             "date, so the ranking cannot use hindsight.", "",
             "| spec | fixed-3 n | fixed-3 clustered t | PIT n | PIT mean | PIT clustered t | clusters | median eligible | verdict |",
             "|---|---|---|---|---|---|---|---|---|"]
    for key in pit:
        p, f3 = pit[key], fixed3.get(key, {})
        lines.append("| `%s` | %s | %s | %s | %s | %s | %s | %s | **%s** |" % (
            key, f3.get("n"), f3.get("t_clustered"), p["n"], p["mean_net_pct"],
            p["t_clustered"], p["clusters"], p["median_eligible_symbols"],
            p["verdict"]))
    lines += ["", "| spec | most-used PIT symbols |", "|---|---|"]
    for key, p in pit.items():
        lines.append("| `%s` | %s |" % (key, ", ".join(
            "%s×%d" % (s, c) for s, c in p["top_symbols"].items())))
    lines += ["",
              "## What this does and does not fix", "",
              "* Removes **selection by hindsight**: the universe is rebuilt from names "
              "eligible at each month-end, not the three that won by 2026.",
              "* Does **not** remove **delisting bias**: `data/cache/hub_scan` only holds "
              "symbols that still exist, so a delisted name never appears. A HOLDS here "
              "is weaker than a clean PIT test and still cannot promote a rule.",
              "* A spec whose edge disappears on the PIT universe is "
              "`UNIVERSE_DEPENDENT` and its forward PASS (if any) is not promotable.",
              "", "PAPER ONLY."]
    os.makedirs(os.path.dirname(OUT_MD), exist_ok=True)
    with open(OUT_JSON, "w") as fh:
        json.dump(doc, fh, indent=1)
    with open(OUT_MD, "w") as fh:
        fh.write("\n".join(lines) + "\n")
    if a.json:
        print(json.dumps(doc, indent=1))
    else:
        print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
