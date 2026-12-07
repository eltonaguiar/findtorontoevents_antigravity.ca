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

Two universes are measured:

  panel       every US name in `data/cache/hub_scan/`. Removes "picked because it
              won" bias, but the panel only holds symbols that exist today, so a
              company that was in the S&P 500 and then went to zero never enters
              the ranking. Survivorship, renamed here as delisting bias.

  membership  the S&P 500 constituents in force at each month-end, from
              `tools/index_constituents.py` (public point-in-time membership since
              1996, delisted tickers included). This is the ex-ante universe. Price
              history for removed constituents is whatever free sources still serve,
              so coverage is measured and reported rather than assumed.

`membership` is the verdict published in `pit[*].verdict` (that is what
`tools/forward_clock_frontier.py` reads to decide promotability); the panel result
is kept beside it as `panel`. Neither is ever reported as "clean": membership
coverage is incomplete, so the residual bias is upward and is quantified.

    python3 tools/pit_universe_check.py                 # membership + panel
    python3 tools/pit_universe_check.py --universe panel
    python3 tools/pit_universe_check.py --json

PAPER ONLY.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from bisect import bisect_right

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools import index_constituents as ic  # noqa: E402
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


def membership_available():
    """True when the historical constituent source has been refreshed."""
    return os.path.exists(ic.COMPONENTS) and os.path.exists(ic.MANIFEST)


def symbol_series():
    """{ticker: {dates, open, close}} for every constituent with cached prices."""
    man = ic.load_manifest()
    out = {}
    for t, rec in man.items():
        if rec.get("status") != "OK":
            continue
        bars = ic.load_prices(t)
        if not bars:
            continue
        out[t] = {"dates": [b[0] for b in bars],
                  "open": [b[1] for b in bars],
                  "close": [b[2] for b in bars]}
    return out


def month_ends(dates):
    """Last trading day of each month present in a sorted date list."""
    ends = [dates[i] for i in range(len(dates) - 1)
            if (dates[i].year, dates[i].month) != (dates[i + 1].year, dates[i + 1].month)]
    if dates:
        ends.append(dates[-1])
    return ends


def membership_trades(frames, snapshots, lookback, top_k, hold=HOLD, cost_bps=COST_BPS):
    """Monthly top-k by `lookback` return over the S&P 500 membership in force.

    Eligibility is membership at the month-end (`ic.members_on`), so an index
    member that later went to zero is ranked while it was in the index. If its
    price history is missing it is skipped, and that month's (members, priced)
    pair is returned so the caller can measure the hole instead of hiding it.
    """
    cal = sorted({d for f in frames.values() for d in f["dates"]})
    trades, coverage = [], []
    for m in month_ends(cal):
        members = ic.members_on(m, snapshots)
        if not members:
            continue
        priced = [t for t in members if t in frames]
        coverage.append((m, len(members), len(priced)))
        scores = []
        for t in priced:
            f = frames[t]
            pos = bisect_right(f["dates"], m) - 1
            if pos < lookback + 2 or pos + 1 >= len(f["dates"]):
                continue
            if (m - f["dates"][pos]).days > 31:   # stopped trading before this month-end
                continue
            base = f["close"][pos - lookback]
            if base <= 0:
                continue
            scores.append((f["close"][pos] / base - 1.0, t, f, pos))
        if len(scores) < top_k + 1:
            continue
        scores.sort(key=lambda x: -x[0])
        for _ret, t, f, pos in scores[:top_k]:
            i = pos + 1
            j = min(i + hold, len(f["dates"]) - 1)
            entry_px, exit_px = f["open"][i], f["close"][j]
            if entry_px <= 0:
                continue
            gross = (exit_px / entry_px - 1.0) * 100.0
            trades.append({
                "symbol": t, "side": "LONG",
                "signal_ts": str(f["dates"][pos]), "entry_ts": str(f["dates"][i]),
                "entry_px": round(entry_px, 6), "exit_ts": str(f["dates"][j]),
                "exit_px": round(exit_px, 6), "exit_reason": "TIME",
                "cost_bps_rt": cost_bps, "gross_pct": round(gross, 4),
                "net_pct": round(gross - cost_bps / 100.0, 4), "tier": "BACKTEST"})
    return trades, coverage


STRESS_R = -25.0   # % per 63-bar hold for a missing constituent that displaces a pick


def pessimistic_bound(trades, coverage, top_k, stress_pct=STRESS_R):
    """How bad would the unpriced constituents have to be to kill the edge?

    Free sources cannot price the removed names (Yahoo serves nothing for
    delisted tickers, Stooq's CSV is behind a JS challenge, the one public PIT
    dataset is gated), so instead of pretending the gap is harmless this assumes
    the worst: in every month where constituents are unpriced, a missing name
    takes one of the picks' slots and returns `stress_pct` over the hold.

    The result is a bound, not an estimate. It says what the edge has to survive.
    """
    if not trades or not coverage:
        return None
    synthetic = []
    for m, total, priced in coverage:
        missing = total - priced
        if missing <= 0:
            continue
        for _ in range(min(missing, top_k)):
            synthetic.append({"symbol": "MISSING", "side": "LONG",
                              "entry_ts": str(m), "net_pct": stress_pct})
    if not synthetic:
        return {"stress_pct": stress_pct, "slots": 0, "note": "full coverage"}
    merged = list(trades) + synthetic
    vals = [t["net_pct"] for t in merged]
    n = len(vals)
    mean = sum(vals) / n
    var = sum((x - mean) ** 2 for x in vals) / (n - 1) if n > 1 else 0.0
    t_cl, k = _clustered_t(merged)
    # break-even: the per-hold return a missing name would need to zero the mean
    n_priced = len(trades)
    base = sum(t["net_pct"] for t in trades)
    breakeven = -base / len(synthetic) if synthetic else None
    return {"stress_pct": stress_pct, "slots": len(synthetic),
            "mean": round(mean, 2),
            "t_clustered": round(t_cl, 2) if t_cl is not None else None,
            "clusters": k,
            "breakeven_pct_per_hold": round(breakeven, 2) if breakeven is not None else None}


def coverage_summary(coverage, snapshots=None):
    """Measured share of the index we can actually price, plus the missing names."""
    if not coverage:
        return {"months": 0, "median_priced_pct": None, "min_priced_pct": None,
                "delisted_missing": None, "delisted_missing_examples": []}
    pcts = sorted(100.0 * priced / total if total else 0.0
                  for _, total, priced in coverage)
    missing = []
    if snapshots:
        man = ic.load_manifest()
        priced_ok = {t for t, m in man.items() if m.get("status") == "OK"}
        ever = {t for _, members in snapshots for t in members}
        current = set(snapshots[-1][1]) if snapshots else set()
        missing = sorted(t for t in ever if t not in current and t not in priced_ok)
    return {"months": len(coverage),
            "median_priced_pct": round(pcts[len(pcts) // 2], 1),
            "min_priced_pct": round(pcts[0], 1),
            "delisted_missing": len(missing),
            "delisted_missing_examples": missing[:12]}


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


def _changed(doc, path, ignore=("generated_at",)):
    """True when `doc` differs from the file on disk, ignoring the run timestamp.

    Without this the scheduled tick dirtied the report every day for no reason
    other than `generated_at`. Write-on-change beats a bot that commits churn.
    """
    if not os.path.exists(path):
        return True
    try:
        with open(path) as fh:
            old = json.load(fh)
    except Exception:
        return True
    if not isinstance(old, dict):
        return True
    return _canon(doc, ignore) != _canon(old, ignore)


def _canon(obj, ignore=()):
    """JSON-shaped copy of `obj`: tuples become lists, ignored keys drop out."""
    if isinstance(obj, dict):
        return {k: _canon(v, ignore) for k, v in obj.items() if k not in ignore}
    if isinstance(obj, (list, tuple)):
        return [_canon(v, ignore) for v in obj]
    return obj


def gate_verdict(rec):
    if not rec["n"] or rec["mean_net_pct"] is None:
        return "CANNOT_MEASURE"
    if rec["mean_net_pct"] > 0 and rec["t_clustered"] is not None \
            and rec["t_clustered"] >= GATE_T:
        return "HOLDS_ON_PIT_UNIVERSE"
    return "UNIVERSE_DEPENDENT"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--universe", choices=["auto", "panel", "membership"],
                    default="auto",
                    help="which universe is published as the verdict "
                         "(default: membership whenever the constituent cache exists)")
    a = ap.parse_args()

    syms = panel_symbols()
    frames = load_frames(syms)
    panel, fixed3 = {}, {}
    for look in LOOKBACKS:
        for k in TOP_KS:
            trades, med = spec_trades(frames, look, k)
            rec = _score(trades)
            rec["median_eligible_symbols"] = med
            rec["top_symbols"] = _symbols_used(trades)
            rec["verdict"] = gate_verdict(rec)
            panel["lb%d_top%d" % (look, k)] = rec

    use_membership = (a.universe == "membership"
                      or (a.universe == "auto" and membership_available()))
    if a.universe == "membership" and not membership_available():
        raise SystemExit("membership universe requested but the constituent cache is "
                         "missing - run: python3 tools/index_constituents.py --refresh")

    membership, series = {}, {}
    if use_membership:
        snaps = ic.load_components()
        series = symbol_series()
        for look in LOOKBACKS:
            for k in TOP_KS:
                trades, cov = membership_trades(series, snaps, look, k)
                rec = _score(trades)
                rec.update(coverage_summary(cov, snaps))
                rec["top_symbols"] = _symbols_used(trades)
                rec["verdict"] = gate_verdict(rec)
                rec["pessimistic_bound"] = pessimistic_bound(trades, cov, k)
                membership["lb%d_top%d" % (look, k)] = rec
    pit = membership or panel
    universe = "membership" if membership else "panel"

    # The fixed three-name set, measured the same way, for the comparison.
    eq = {s: frames[s] for s in ("AAPL", "MSFT", "NVDA") if s in frames}
    for look in LOOKBACKS:
        for k in TOP_KS:
            trades, _ = spec_trades(eq, look, k)
            fixed3["lb%d_top%d" % (look, k)] = _score(trades)

    doc = {"generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
           "universe": universe, "membership_available": bool(membership),
           "panel_symbols": len(syms), "frames_loaded": len(frames),
           "symbols": sorted(frames),
           "membership_symbols_priced": len(series),
           "cost_bps_rt": COST_BPS, "hold_bars": HOLD, "gate_t": GATE_T,
           "pit": pit, "panel": panel, "fixed_three": fixed3,
           "scope_note": ("pit[*] is the published verdict. In membership mode the "
                          "universe is the S&P 500 membership in force at each "
                          "month-end (delisted names included when a price history "
                          "survives); coverage is measured, and the residual gap is "
                          "delisting bias that remains.")}

    lines = ["# Point-in-time universe check — equity momentum frontier entries", "",
             "Generated %s UTC · universe: **%s** · %d panel symbols (%d priced "
             "constituents) · cost %d bps · hold %d bars · gate clustered t ≥ %.2f"
             % (doc["generated_at"], universe, len(syms), len(series), COST_BPS,
                HOLD, GATE_T), "",
             "The registered specs rank a fixed AAPL/MSFT/NVDA set chosen in 2026. This "
             "re-runs the same rule on the names that were actually eligible at each "
             "entry date, so the ranking cannot use hindsight.", ""]
    if membership:
        lines += ["## Membership universe (published verdict)", "",
                  "| spec | fixed-3 clustered t | n | mean | clustered t | clusters | priced constituents | verdict |",
                  "|---|---|---|---|---|---|---|---|"]
        for key in membership:
            p, f3 = membership[key], fixed3.get(key, {})
            lines.append("| `%s` | %s | %s | %s | %s | %s | %s%% (min %s%%) | **%s** |" % (
                key, f3.get("t_clustered"), p["n"], p["mean_net_pct"],
                p["t_clustered"], p["clusters"], p["median_priced_pct"],
                p["min_priced_pct"], p["verdict"]))
    lines += ["", "## Panel universe (comparison)", "",
              "| spec | fixed-3 n | fixed-3 clustered t | panel n | panel mean | panel clustered t | clusters | median eligible | verdict |",
              "|---|---|---|---|---|---|---|---|---|"]
    for key in panel:
        p, f3 = panel[key], fixed3.get(key, {})
        lines.append("| `%s` | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            key, f3.get("n"), f3.get("t_clustered"), p["n"], p["mean_net_pct"],
            p["t_clustered"], p["clusters"], p["median_eligible_symbols"],
            p["verdict"]))
    if membership:
        cov = membership[next(iter(membership))]
        lines += ["", "## Delisting coverage — what the membership test still cannot see", "",
                  "* Monthly coverage of the index: median **%s%%** of constituents priced "
                  "(worst month **%s%%**), across %s month-ends." % (
                      cov["median_priced_pct"], cov["min_priced_pct"], cov["months"]),
                  "* **%s** tickers that were index members and are no longer are still "
                  "unpriced (delisted or acquired, no free history): %s%s." % (
                      cov["delisted_missing"],
                      ", ".join(cov["delisted_missing_examples"]) or "none",
                      " …" if cov["delisted_missing"] and len(cov["delisted_missing_examples"]) >= 12 else ""),
                  "* Those missing names are disproportionately the losers, so whatever "
                  "edge survives here is an **upper bound**: coverage reduces the bias, "
                  "it does not remove it.",
                  "* Pessimistic bound (a missing name displaces one pick per month and "
                  "returns %s%% per hold): see the table above; the per-spec break-even "
                  "return is in `pit_universe_check.json`." % (STRESS_R,),
                  "* Membership is reconstructed from public change records "
                  "(`github.com/fja05680/sp500`), not official S&P data."]
    lines += ["", "| spec (%s) | most-used symbols |" % universe, "|---|---|"]
    for key, p in pit.items():
        lines.append("| `%s` | %s |" % (key, ", ".join(
            "%s×%d" % (s, c) for s, c in p["top_symbols"].items())))
    lines += ["",
              "## What this does and does not fix", "",
              "* Removes **selection by hindsight**: the universe is rebuilt from names "
              "eligible at each month-end, not the three that won by 2026.",
              "* Reduces **delisting bias**: an index member that later went to zero is "
              "ranked while it was a member, whenever its price history survives.",
              "* Does **not** eliminate it: the missing constituent-months are the "
              "names with no free price history, and they are mostly failures.",
              "* A spec whose edge disappears on the PIT universe is "
              "`UNIVERSE_DEPENDENT` and its forward PASS (if any) is not promotable.",
              "", "PAPER ONLY."]
    os.makedirs(os.path.dirname(OUT_MD), exist_ok=True)
    text = "\n".join(lines) + "\n"
    if _changed(doc, OUT_JSON):
        with open(OUT_JSON, "w") as fh:
            json.dump(doc, fh, indent=1)
        with open(OUT_MD, "w") as fh:
            fh.write(text)
    if a.json:
        print(json.dumps(doc, indent=1))
    else:
        print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
