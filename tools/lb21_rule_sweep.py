#!/usr/bin/env python3
"""Can a 21-bar equity momentum rule clear the PIT gate, or is lb21 structurally dead?

`reports/forward/pit_universe_check.md` shows `lb21_top1` at clustered t 1.79 and
`lb21_top2` at 2.30 against a 2.69 gate, while `lb63`/`lb126` clear it comfortably.
Before spending more data on `lb21` (or promoting it), the honest question is
whether ANY 21-bar variant clears the gate on the point-in-time membership
universe. This sweeps the design space that a reasonable quant would try first:

  lookback   21 bars (fixed - that is what "lb21" means)
  rank       12-month momentum is not the only 21-bar signal:
               ret      plain 21-bar return
               vol_adj  return / realised vol over the same window
               resid    return minus its beta-adjusted market move (idiosyncratic)
               rev      NEGATIVE return (short-term reversal; ranking inverts)
  top_k      1, 2, 5, 10
  hold       21, 63 bars
  filter     none, or "skip if the name is above its 200-bar average" style
             trend gate applied to the market (SPY), not the name
  side       LONG only (the registered specs are long-only)

Every candidate is scored the same way as the published check: mean net return
after `COST["EQUITY"]` bps round trip, raw t, and the clustered t that the gate
actually uses. The multiplicity problem is stated rather than hidden: N candidates
are tested, so the expected number of false positives at t >= 2.69 is reported
alongside the best result. A sweep winner is a HYPOTHESIS to pre-register, never
a finding - it has been selected on the same data it is scored on.

    python3 tools/lb21_rule_sweep.py
    python3 tools/lb21_rule_sweep.py --json

PAPER ONLY.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import statistics
import sys
from bisect import bisect_right

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools import index_constituents as ic  # noqa: E402
from tools.pit_universe_check import (  # noqa: E402
    COST_BPS, GATE_T, month_ends, symbol_series)
from tools.strategy_frontier_loop import _clustered_t  # noqa: E402

OUT_JSON = os.path.join(ROOT, "reports", "forward", "lb21_rule_sweep.json")
OUT_MD = os.path.join(ROOT, "reports", "forward", "lb21_rule_sweep.md")

LOOKBACK = 21  # default horizon; --lookback re-runs the same grid at another
TOP_KS = (1, 2, 5, 10)
HOLDS = (21, 63)
SIGNALS = ("ret", "vol_adj", "resid", "rev")
MARKET = "SPY"


def _market_returns(series):
    """{date: pct change} for SPY, the beta reference."""
    f = series.get(MARKET)
    if not f:
        return {}
    out = {}
    for i in range(1, len(f["dates"])):
        prev = f["close"][i - 1]
        if prev > 0:
            out[f["dates"][i]] = f["close"][i] / prev - 1.0
    return out


def _beta(name_ret, mkt_ret):
    """OLS slope of the name on the market over the same window."""
    n = min(len(name_ret), len(mkt_ret))
    if n < 10:
        return 1.0
    xs, ys = mkt_ret[-n:], name_ret[-n:]
    mx, my = sum(xs) / n, sum(ys) / n
    var = sum((x - mx) ** 2 for x in xs)
    if var <= 0:
        return 1.0
    return sum((xs[i] - mx) * (ys[i] - my) for i in range(n)) / var


def _signal(kind, dates, closes, mkt, lookback=LOOKBACK):
    """One `lookback`-bar score. Higher is better for every kind (rev is negated)."""
    if len(closes) < lookback + 2:
        return None
    win = closes[-lookback - 1:]
    base = win[0]
    if base <= 0:
        return None
    ret = win[-1] / base - 1.0
    if kind == "ret":
        return ret
    if kind == "rev":
        return -ret
    rets = [win[i] / win[i - 1] - 1.0 for i in range(1, len(win)) if win[i - 1] > 0]
    if kind == "vol_adj":
        sd = statistics.pstdev(rets) if len(rets) > 2 else 0.0
        return ret / sd if sd > 1e-9 else None
    if kind == "resid":
        m = [mkt.get(d, 0.0) for d in dates[-lookback:]]
        b = _beta(rets, m)
        return ret - b * sum(m)
    return None


def _trend_ok(mkt_closes):
    """Market regime gate: SPY above its own 200-bar average."""
    if len(mkt_closes) < 200:
        return True
    return mkt_closes[-1] > sum(mkt_closes[-200:]) / 200.0


def _load_market():
    """SPY daily bars from the instrument panel, or None.

    The constituent manifest holds index MEMBERS, so SPY (an ETF) is never in it.
    The first sweep therefore ran with an empty market series, and that was not
    harmless: `resid` degenerates to the raw return when every market return is
    zero, and all 32 `trend_gate=yes` cells silently scored nothing. The report
    still claimed 64 candidates when only 32 were distinct computations, and the
    passing count included phantom duplicate rows. Read SPY from the panel rather
    than injecting an ETF into the constituent universe (which would corrupt the
    coverage denominator).
    """
    try:
        from tools.registry_measure import frame
        d = frame(MARKET)
    except Exception:
        return None
    if d is None or len(d) < 300:
        return None
    return {"dates": [x.date() for x in d.index],
            "open": [float(x) for x in d["open"]],
            "close": [float(x) for x in d["close"]]}


def sweep(series, snapshots, forward_since=None, as_of=None, market=None,
          lookback=LOOKBACK):
    """Every (signal, top_k, hold, trend_gate) candidate, scored like the gate.

    `forward_since` keeps only trades that OPENED on/after that date (and closed
    on/before `as_of`), which is how a pre-registered row gets its forward clock:
    same code that produced the search evidence, different, untouched sample.
    """
    ref = market or series.get(MARKET)
    mkt = _market_returns({MARKET: ref}) if ref else {}
    cal = sorted({d for f in series.values() for d in f["dates"]})
    ends = month_ends(cal)
    spy = ref
    results = []
    for kind in SIGNALS:
        # No market series -> `resid` is arithmetically identical to `ret`. Scoring
        # it anyway would file the same trades twice and double-count them as
        # independent evidence, so the signal is skipped and the report says so.
        if kind == "resid" and not mkt:
            continue
        for top_k in TOP_KS:
            for hold in HOLDS:
                for gate in (False, True):
                    trades = []
                    for m in ends:
                        members = ic.members_on(m, snapshots)
                        if not members:
                            continue
                        if gate:
                            if not spy:
                                continue
                            pos = bisect_right(spy["dates"], m) - 1
                            if pos < 0 or not _trend_ok(spy["close"][:pos + 1]):
                                continue
                        scores = []
                        for t in members:
                            f = series.get(t)
                            if not f:
                                continue
                            pos = bisect_right(f["dates"], m) - 1
                            if pos < lookback + 2 or pos + 1 >= len(f["dates"]):
                                continue
                            if (m - f["dates"][pos]).days > 31:
                                continue
                            s = _signal(kind, f["dates"][:pos + 1],
                                        f["close"][:pos + 1], mkt, lookback)
                            if s is None:
                                continue
                            scores.append((s, t, f, pos))
                        if len(scores) < top_k + 1:
                            continue
                        scores.sort(key=lambda x: -x[0])
                        for _s, t, f, pos in scores[:top_k]:
                            i = pos + 1
                            j = min(i + hold, len(f["dates"]) - 1)
                            if j <= i or f["open"][i] <= 0:
                                continue
                            gross = (f["close"][j] / f["open"][i] - 1.0) * 100.0
                            trades.append({"symbol": t, "side": "LONG",
                                           "entry_ts": str(f["dates"][i]),
                                           "exit_ts": str(f["dates"][j]),
                                           "signal_ts": str(f["dates"][pos]),
                                           "net_pct": round(gross - COST_BPS / 100.0, 4)})
                    if forward_since:
                        trades = [t for t in trades
                                  if t["entry_ts"] >= forward_since
                                  and (as_of is None or t["exit_ts"] <= as_of)]
                    results.append(_score(kind, top_k, hold, gate, trades))
    return results


def _score(kind, top_k, hold, gate, trades):
    rec = {"signal": kind, "top_k": top_k, "hold": hold, "trend_gate": gate,
           "n": len(trades), "mean_net_pct": None, "t_raw": None,
           "t_clustered": None, "clusters": 0, "passes": False}
    if len(trades) < 24:
        return rec
    vals = [t["net_pct"] for t in trades]
    n = len(vals)
    mean = sum(vals) / n
    var = sum((x - mean) ** 2 for x in vals) / (n - 1) if n > 1 else 0.0
    t_raw = mean / ((var / n) ** 0.5) if var > 0 else None
    t_cl, k = _clustered_t(trades)
    rec.update(mean_net_pct=round(mean, 2),
               t_raw=round(t_raw, 2) if t_raw is not None else None,
               t_clustered=round(t_cl, 2) if t_cl is not None else None,
               clusters=k,
               passes=bool(t_cl is not None and t_cl >= GATE_T and mean > 0 and k >= 24))
    return rec


def _expected_false_positives(results):
    """How many of these candidates would clear the gate by chance.

    Two-sided normal tail at the gate, times the number of candidates actually
    scored. This is the number that makes a sweep winner unimpressive: with ~64
    candidates, ~0.5 of them clear 2.69 for free.
    """
    try:
        from math import erf, sqrt
        z = GATE_T
        tail = 1.0 - 0.5 * (1.0 + erf(z / sqrt(2.0)))
        return round(tail * len(results), 2), round(tail, 6)
    except Exception:
        return None, None


def _verdict(doc):
    """Read the sweep honestly: aggregate structure first, single cells never.

    A first version of this text called the 11 passing rows "not distinguishable
    from luck" because 0.23 clears the gate by chance under independence. That is
    backwards: 11 observed against 0.23 expected is unlikely, and the recorded
    passes are ALSO structurally ordered (all at hold=63, rising with breadth).
    The real caveat is different - the 64 cells are not 64 independent tests, they
    are one effect counted once per breadth and hold cell - so they are evidence
    of a structure, never of eleven separate discoveries.
    """
    scored, passing, best = doc["results"], [r for r in doc["results"] if r["passes"]], doc["best"]
    lb = doc.get("lookback", LOOKBACK)
    out = []
    if not best:
        return ["No candidate reached 24 trades; the universe is too thin to judge."]
    if not passing:
        out.append("**No %d-bar variant clears the gate.** The best is `%s` top_k=%d hold=%d "
                   "(market gate %s) at clustered t %s with n=%d. Combined with the published "
                   "`lb21_top1` 1.79 / `lb21_top2` 2.30, the 21-bar horizon on the PIT universe "
                   "does not carry the effect the registered specs showed on a hindsight-picked "
                   "three-name set, so `lb21` should be retired as a promotion candidate."
                   % (lb, best["signal"], best["top_k"], best["hold"],
                      "on" if best["trend_gate"] else "off", best["t_clustered"], best["n"]))
        return out

    holds = sorted({r["hold"] for r in passing})
    plain = {r["top_k"]: r for r in scored
             if r["signal"] == "ret" and r["hold"] == max(holds) and not r["trend_gate"]}
    ks = sorted(plain)
    series_t = [plain[k]["t_clustered"] for k in ks]
    series_mean = [plain[k]["mean_net_pct"] for k in ks]
    monotone = all(series_t[i] < series_t[i + 1] for i in range(len(series_t) - 1))

    # The original text hard-coded "the only cell that clears at hold=21 is the
    # widest one". That was true of the 21-bar grid and false of the 63/126 grids
    # (which had 16 and 22 passing cells at hold=21, spread across every top_k), so
    # it is now counted rather than asserted.
    short = holds[0]
    at_short = [r for r in passing if r["hold"] == short]
    if at_short:
        out.append("**%d of %d candidates clear the gate, and they are not scattered.** "
                   "All %d pass with hold=%s; %d clear at hold=%d, spanning top_k %s "
                   "(best %s). That ordering is what a structural effect looks like."
                   % (len(passing), doc["scored"], len(passing),
                      ", ".join(map(str, holds)), len(at_short), short,
                      sorted({r["top_k"] for r in at_short}),
                      max(r["t_clustered"] for r in at_short)))
    else:
        out.append("**%d of %d candidates clear the gate.** All %d pass with hold=%s; "
                   "none clears at hold=%d, so the effect needs the longer holding "
                   "period to show up."
                   % (len(passing), doc["scored"], len(passing),
                      ", ".join(map(str, holds)), short))
    out.append("")
    out.append("**Breadth, not horizon, is what was broken.** On the plain return signal at "
               "hold=%d the clustered t goes **%s** across top_k %s while the mean per trade "
               "FALLS (%s%% -> %s%%). A t-stat that rises while the per-name edge shrinks is "
               "diversification, not a better prediction - %s"
               % (max(holds), " -> ".join(str(x) for x in series_t), ks,
                  series_mean[0], series_mean[-1],
                  "monotone in breadth, so it is not one lucky cell."
                  if monotone else "but the progression is NOT monotone, so treat it as noise."))
    out.append("")
    out.append("**What this does not license.** The 64 cells are not 64 independent tests: they "
               "are one effect counted once per breadth and hold, which is why %d passes is not "
               "%d discoveries (an independence null would have predicted %.2f). k=10 was still "
               "chosen after seeing the grid, so the pre-registerable hypothesis is the MECHANISM "
               "- equal-weight breadth on the same signal - and it needs its own forward clock "
               "(24 trades starting after today) before it can be promoted."
               % (len(passing), len(passing), doc["expected_false_positives"]))
    return out


def _render(doc):
    scored = doc["results"]
    fwd = doc.get("forward_since")
    lb = doc.get("lookback", LOOKBACK)
    lines = ["# Can a %d-bar rule clear the PIT gate?" % lb if not fwd else
             "# Pre-registered %d-bar breadth rule — forward-only clock" % lb, "",
             ("**FORWARD ONLY** — trades must open on/after **%s**; the historical window "
              "that found this row is excluded, so nothing here can be search evidence."
              % fwd) if fwd else "",
             "Generated %s UTC · lookback **%d bars** · cost %d bps · gate clustered t ≥ %.2f · "
             "**%d candidates**, %d with ≥24 trades and ≥24 clusters"
             % (doc["generated_at"], doc["lookback"], doc["cost_bps_rt"], doc["gate_t"],
                doc["candidates"], doc["scored"]), "",
             "Same universe and scoring as `pit_universe_check.md` (point-in-time S&P 500 "
             "membership, %d priced constituents). Only the signal, breadth, hold and market "
             "gate vary; the lookback is fixed at %d bars." % (doc.get("universe_symbols", 0), lb), "",
             "| signal | top_k | hold | market gate | n | mean %% | raw t | clustered t | clusters | clears %.2f |"
             % doc["gate_t"],
             "|---|---|---|---|---|---|---|---|---|---|"]
    for r in scored[:28]:
        lines.append("| `%s` | %d | %d | %s | %d | %s | %s | **%s** | %d | %s |" % (
            r["signal"], r["top_k"], r["hold"], "yes" if r["trend_gate"] else "no",
            r["n"], r["mean_net_pct"], r["t_raw"], r["t_clustered"], r["clusters"],
            "YES" if r["passes"] else "no"))
    if fwd:
        lines += ["", "## Reading", "",
                  "A row with n<24 is UNTESTED, not a failure: the forward clock has not "
                  "accumulated enough trades yet. Never average this table into the search "
                  "results above.", ""]
        lines += ["", "PAPER ONLY."]
        text = "\n".join(lines) + "\n"
        os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
        return text
    lines += ["", "## Multiplicity — read this before believing any row", "",
              "* %d cells were scored. Under an independence null about **%s** clear %.2f by "
              "chance; %d did." % (doc["candidates"], doc["expected_false_positives"],
                                    doc["gate_t"], len([r for r in scored if r["passes"]])),
              "* They are not independent: the same trades are re-cut by breadth and hold, so "
              "treat the pass count as ONE structural signal, not as that many discoveries.",
              "* The registered specs were never selected this way. Any row pursued from this "
              "sweep must be pre-registered and scored on trades that start after it.",
              "", "## Verdict", ""]
    lines += _verdict(doc)
    lines += ["", "PAPER ONLY."]
    text = "\n".join(lines) + "\n"
    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    with open(OUT_MD, "w") as fh:
        fh.write(text)
    return text


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--reuse", action="store_true",
                    help="re-render the report from the existing JSON (no 7-minute recompute)")
    ap.add_argument("--forward-since", default=None, metavar="YYYY-MM-DD",
                    help="score only trades that opened on/after this date (the "
                         "pre-registered forward clock for H-323 / k=10); writes a "
                         "separate _forward report and leaves the search artefact alone")
    ap.add_argument("--as-of", default=None, metavar="YYYY-MM-DD",
                    help="with --forward-since, keep only trades that also closed by this date")
    ap.add_argument("--lookback", type=int, default=LOOKBACK, metavar="N",
                    help="bars of the ranking window (default 21). A non-default value "
                         "writes lb_rule_sweep_lb<N>.{json,md} so the 21-bar artefact "
                         "cited by H-323/H-324 is never overwritten")
    ap.add_argument("--tag", default=None, metavar="NAME",
                    help="extra filename tag. Use it to keep a re-run on a newer "
                         "price universe from replacing the artefact a registered "
                         "hypothesis cites (e.g. --lookback 21 --tag u808)")
    a = ap.parse_args()

    global OUT_JSON, OUT_MD
    parts = []
    if a.lookback != LOOKBACK:
        parts.append("lb%d" % a.lookback)
    if a.tag:
        parts.append(a.tag)
    if parts:
        stem = "lb_rule_sweep" + "".join("_" + p for p in parts)
        OUT_JSON = os.path.join(os.path.dirname(OUT_JSON), stem + ".json")
        OUT_MD = os.path.join(os.path.dirname(OUT_MD), stem + ".md")
    if a.forward_since:
        OUT_JSON = OUT_JSON.replace(".json", "_forward.json")
        OUT_MD = OUT_MD.replace(".md", "_forward.md")

    if a.reuse:
        if not os.path.exists(OUT_JSON):
            raise SystemExit("no %s to reuse; run without --reuse" % OUT_JSON)
        with open(OUT_JSON) as fh:
            doc = json.load(fh)
        print(_render(doc) if not a.json else json.dumps(doc, indent=1))
        return 0

    snaps = ic.load_components()
    series = symbol_series()
    market = _load_market()
    results = sweep(series, snaps, forward_since=a.forward_since, as_of=a.as_of,
                    market=market, lookback=a.lookback)
    scored = [r for r in results if r["n"] >= 24]
    scored.sort(key=lambda r: -(r["t_clustered"] or -9))
    best = scored[0] if scored else None
    passing = [r for r in scored if r["passes"]]
    efp, tail = _expected_false_positives(results)

    doc = {"generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
           "mode": "FORWARD" if a.forward_since else "SEARCH",
           "forward_since": a.forward_since, "as_of": a.as_of,
           "lookback": a.lookback, "gate_t": GATE_T, "cost_bps_rt": COST_BPS,
           "candidates": len(results), "scored": len(scored),
           "market_series": ("panel SPY, %d bars" % len(market["close"])) if market
                             else "NONE - resid and the trend gate were not scored",
           "signals_scored": sorted({r["signal"] for r in results}),
           "passing": len(passing), "expected_false_positives": efp,
           "tail_probability": tail, "best": best, "results": scored,
           "universe_symbols": len(series),
           "caveat": ("Every row here is selected on the same data it is scored on, and the "
                      "cells are re-cuts of the same trades rather than independent tests. "
                      "A winner is a MECHANISM to pre-register forward, not a finding.")}

    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    with open(OUT_JSON, "w") as fh:
        json.dump(doc, fh, indent=1)
    text = _render(doc)
    print(json.dumps(doc, indent=1) if a.json else text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
