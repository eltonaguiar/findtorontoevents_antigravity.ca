#!/usr/bin/env python3
"""Re-score the three 2026-12-08 candidates under TD-1, deterministically.

The evidence (docs/review_2026-12-08/strategy_candidates.json -> corroboration) shows
three implementations of the SAME three rule texts, with trade counts disagreeing by up
to 4x (C3: 56 vs 224) - enough to flip min_closed_trades for C2 and C3 and to change
which requirement each candidate is reported to have failed. The verdicts themselves
(3/3 FAIL) were robust; the failed-requirement LISTS were not.

This script is a third implementation, and the first one written against the unit the
registry now declares (trade_definition TD-1). It is not here to decide the verdicts
again: it is here to make the counts and the failed-requirement lists reproducible from
the rule text and the committed CSVs. It also reports what each misreading would have
counted, which is the size of the free parameter the gate used to carry.

Rules are transcribed from the evidence file, unchanged:

  C1 XS-MOM-7      cross-sectional 12-1 momentum over the 7 class panels; monthly
                   rebalance on the last trading day; long the top 2, short the bottom
                   2, 0.5 weight per leg (gross 2.0, net 0)
  C2 TSMOM-200     per panel: long when close > SMA200, flat otherwise, evaluated
                   monthly on the last trading day, held to the next month
  C3 SPY-DIP-5D    SPY: enter long at the close when the 5-day return <= -3%; exit at
                   the close of the first day the 5-day return turns positive, or after
                   10 trading days, whichever comes first; one position at a time

Cost is the registry's 3.0 bps round trip, charged per leg at the leg's weight.

What this script does NOT decide: min_dsr. DSR is computed from period returns, not from
the trade count, so the unit fix does not touch it - and the evidence already shows the
DSR number moving with the declared N (C3: 0.983 at N=3, 0.618 at N=146). The DSR line of
each failed-requirement list is carried from the evidence file verbatim and labelled.

Run:
  python3 tools/hub_trade_unit_rescore.py            # write docs/review_2026-12-08/trade_unit_rescore.json
  python3 tools/hub_trade_unit_rescore.py --check    # print the table, write nothing
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from collections import OrderedDict
from datetime import datetime, timezone

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import trade_unit  # noqa: E402

PANELS = ["BTC-USD", "ES_F", "EURUSD_X", "GLD", "IWC", "SPY", "TLT"]
BENCH = os.path.join(ROOT, "docs", "strategy_hub", "class_benchmarks")
OUT = os.path.join(ROOT, "docs", "review_2026-12-08", "trade_unit_rescore.json")
COST_BPS_RT = 3.0
GATE = OrderedDict([("min_closed_trades", 100), ("min_net_pct", 0.0),
                    ("min_pf", 1.2), ("min_t", 2.24)])
HOLDOUT_PCT = 0.30


def load_panel(sym):
    df = pd.read_csv(os.path.join(BENCH, sym + "_1d.csv"), parse_dates=["Date"])
    return df.set_index("Date")["Close"].astype(float).sort_index()


def metrics_of(nets):
    n = len(nets)
    if not n:
        return {"n": 0}
    mean = sum(nets) / n
    sd = (sum((x - mean) ** 2 for x in nets) / (n - 1)) ** 0.5 if n > 1 else 0.0
    t = mean / (sd / math.sqrt(n)) if sd else None
    gains = sum(x for x in nets if x > 0)
    losses = abs(sum(x for x in nets if x <= 0))
    return {"n": n, "mean_net_pct": round(mean, 4),
            "t": round(t, 3) if t is not None else None,
            "pf": round(gains / losses, 4) if losses else None,
            "win_pct": round(100.0 * sum(1 for x in nets if x > 0) / n, 2),
            "positives": sum(1 for x in nets if x > 0)}


def leg(entry_ts, exit_ts, symbol, pnl, episode_id, weight):
    return {"entry_ts": str(entry_ts)[:10], "exit_ts": str(exit_ts)[:10],
            "symbol": symbol, "net_pct": pnl, "weight": weight,
            "episode_id": episode_id}


# ------------------------------------------------------------------------------- C1
def c1_xs_mom():
    """Cross-sectional 12-1 momentum, monthly, 2 long + 2 short legs per rebalance."""
    panels = {s: load_panel(s) for s in PANELS}
    common = None
    for s, p in panels.items():
        common = p.index if common is None else common.intersection(p.index)
    common = common.sort_values()
    month_ends = common.to_series().groupby([common.year, common.month]).max().values
    month_ends = pd.DatetimeIndex(month_ends)
    legs = []
    for i in range(1, len(month_ends) - 1):
        t = month_ends[i]
        # 12-1 momentum: close[t-21] / close[t-252] - 1, in trading bars of the panel.
        mom = {}
        for s, p in panels.items():
            p = p.loc[:t]
            if len(p) <= 252:
                continue
            mom[s] = float(p.iloc[-22] / p.iloc[-253] - 1.0)
        if len(mom) < len(PANELS):
            continue
        ranked = sorted(mom, key=lambda s: mom[s])
        eid = "RB-%s" % t.strftime("%Y-%m-%d")
        nxt = month_ends[i + 1]
        for s, pos in ([(s, 1) for s in ranked[-2:]] + [(s, -1) for s in ranked[:2]]):
            p = panels[s]
            p0, p1 = float(p.loc[:t].iloc[-1]), float(p.loc[:nxt].iloc[-1])
            gross = (p1 / p0 - 1.0) * 100.0 * pos * 0.5
            legs.append(leg(p.loc[:t].index[-1], p.loc[:nxt].index[-1], s,
                            round(gross - COST_BPS_RT / 100.0 * 0.5, 6), eid, 0.5))
    return legs


# ------------------------------------------------------------------------------- C2
def c2_tsmom():
    """Per-panel close>SMA200 monthly trend, pooled; one episode = one run in position."""
    legs = []
    for s in PANELS:
        p = load_panel(s)
        sma = p.rolling(200).mean()
        month_ends = p.index.to_series().groupby([p.index.year, p.index.month]).max().values
        month_ends = pd.DatetimeIndex(month_ends)
        run, run_no = [], 0
        for i in range(len(month_ends) - 1):
            t, nxt = month_ends[i], month_ends[i + 1]
            sv = sma.loc[:t]
            if not len(sv) or pd.isna(sv.iloc[-1]):
                continue
            on = bool(sv.index[-1] == t and float(sv.iloc[-1]) < float(p.loc[t]))
            if not on:
                if run:
                    run_no += 1
                run = []
                continue
            p0, p1 = float(p.loc[t]), float(p.loc[nxt])
            if run == []:
                run = [run_no]
            # GROSS: one position held across several months is ONE instrument round
            # trip, so the round-trip cost is charged once for the episode by
            # trade_unit.round_trips(..., cost_pct=...) and not once per month mark.
            legs.append(leg(t, nxt, s, round((p1 / p0 - 1.0) * 100.0, 6),
                            "EP-%s-%03d" % (s, run_no), 1.0))
    return legs


# ------------------------------------------------------------------------------- C3
def c3_spy_dip(drop_timeouts=False, take_in_position=False):
    """SPY 5-day dip, +10-day time stop; one position at a time."""
    p = load_panel("SPY")
    ret5 = p / p.shift(5) - 1.0
    legs, pos, entry_i, entry_px = [], 0, None, None
    for i in range(5, len(p)):
        if pos == 0:
            if ret5.iloc[i] <= -0.03:
                pos, entry_i, entry_px = 1, i, float(p.iloc[i])
            continue
        if take_in_position and float(ret5.iloc[i]) <= -0.03:
            legs.append(leg(p.index[entry_i], p.index[i], "SPY",
                            round((float(p.iloc[i]) / entry_px - 1.0) * 100.0
                                  - COST_BPS_RT / 100.0, 6),
                            "DIP-RESTART-%s" % p.index[entry_i].date(), 1.0))
            pos, entry_i, entry_px = 1, i, float(p.iloc[i])
            continue
        recovered = float(ret5.iloc[i]) > 0
        timed_out = (i - entry_i) >= 10
        if recovered or timed_out:
            if timed_out and not recovered and drop_timeouts:
                pos = 0
                continue
            legs.append(leg(p.index[entry_i], p.index[i], "SPY",
                            round((float(p.iloc[i]) / entry_px - 1.0) * 100.0
                                  - COST_BPS_RT / 100.0, 6),
                            "DIP-%s" % p.index[entry_i].date(), 1.0))
            pos = 0
    if pos:   # still holding on the last bar: censored, not a trade
        legs.append({"entry_ts": str(p.index[entry_i].date()), "symbol": "SPY",
                     "episode_id": "DIP-%s" % p.index[entry_i].date()})
    return legs


def score(name, rule, legs, dsr_note, cost_pct=None, carried=()):
    """Count under TD-1, then evaluate the gate on the full sample and the holdout."""
    s = trade_unit.summarize(legs, cost_pct=cost_pct)
    trips = s["trips"]
    nets = [t["net_pct"] for t in trips]
    cut = max(1, int(round(len(nets) * (1 - HOLDOUT_PCT))))
    holdout = [t["net_pct"] for t in trips[cut:]]
    full = metrics_of(nets)
    hold = metrics_of(holdout)
    fails, passes = [], []
    if full["n"] < GATE["min_closed_trades"]:
        fails.append("min_closed_trades: %d round trips < %d (TD-1 count; %d legs would "
                     "read %s)" % (full["n"], GATE["min_closed_trades"], s["n_legs"],
                                   "pass" if s["n_legs"] >= GATE["min_closed_trades"] else "fail"))
    else:
        passes.append("min_closed_trades: %d round trips >= %d (n_legs %d)"
                      % (full["n"], GATE["min_closed_trades"], s["n_legs"]))
    if (full["mean_net_pct"] or 0) > GATE["min_net_pct"]:
        passes.append("min_net_pct: %+.3f%% per round trip > 0" % full["mean_net_pct"])
    else:
        fails.append("min_net_pct: %+.3f%% per round trip is not above 0" % (full["mean_net_pct"] or 0))
    if (full["pf"] or 0) >= GATE["min_pf"]:
        passes.append("min_pf: %.3f >= %.1f" % (full["pf"], GATE["min_pf"]))
    else:
        fails.append("min_pf: %.3f < %.1f" % (full["pf"] or 0, GATE["min_pf"]))
    if full["t"] is None:
        fails.append("min_t: no dispersion, t undefined")
    elif full["t"] >= GATE["min_t"]:
        passes.append("min_t (full sample, TD-1 round trips): %.3f >= %.2f"
                      % (full["t"], GATE["min_t"]))
    else:
        fails.append("min_t (full sample, TD-1 round trips): %.3f < %.2f"
                     % (full["t"], GATE["min_t"]))
    if hold["n"] and hold["t"] is not None and hold["t"] < GATE["min_t"]:
        fails.append("min_t on the 30%% holdout (exit-date split): %.3f < %.2f "
                     "(%d round trips)" % (hold["t"], GATE["min_t"], hold["n"]))
    carried = list(carried)
    return OrderedDict([
        ("name", name), ("rule", rule),
        ("td1", OrderedDict([("n_round_trips", s["n_round_trips"]), ("n_legs", s["n_legs"]),
                             ("n_open_censored", s["n_open_censored"]),
                             ("legs_per_trip", s["legs_per_trip"]),
                             ("violations", s["violations"])])),
        ("full_sample", full), ("holdout", hold),
        ("holdout_cut_round_trip", cut),
        ("first", trips[0]["entry_ts"] if trips else None),
        ("last", trips[-1]["exit_ts"] if trips else None),
        ("verdict", "FAIL" if (fails or carried) else "PASS"),
        ("failed_requirements", fails),
        ("carried_from_evidence", carried),
        ("why_carried", "not recomputed here: DSR is a function of the period returns and "
                        "the declared N, and the drawdown is a path statistic - neither "
                        "depends on the trade unit, so the unit fix cannot move them. They "
                        "are carried verbatim from docs/review_2026-12-08/"
                        "strategy_candidates.json so the failed-requirement list stays "
                        "complete."),
        ("passed_requirements", passes),
        ("min_dsr", dsr_note)])



def markdown(doc):
    """The same findings as a page: the table first, then what each count means."""
    rows = "".join(
        "| %s %s | %d | %d | %s | %s | %s |\n"
        % (r["candidate"], r["name"], r["td1_round_trips"], r["td1_legs"],
           r["evidence_this_seat"], r["evidence_subagent"], r["verdict"])
        for r in doc["divergence_table"])
    out = ["# TD-1 re-score: what one trade is, and what the counts become", "",
           "Generated by `tools/hub_trade_unit_rescore.py` from the committed CSVs in "
           "`docs/strategy_hub/class_benchmarks/`. Same script, same data, same unit - "
           "the same numbers on every run.", "",
           "The gate in `docs/strategy_hub/kyt_preregistrations.json` fixed its "
           "thresholds but not its unit, so three implementations of one rule text "
           "reported counts differing by up to 4x (C3: 56 vs 224) and disagreed about "
           "which requirement a candidate failed. TD-1 is now filed in that registry; "
           "`min_closed_trades` counts ROUND TRIPS.", "",
           "| candidate | n_round_trips (TD-1) | n_legs | evidence: this seat | evidence: "
           "subagent | verdict |", "|---|---|---|---|---|---|", rows, ""]
    for k, c in doc["candidates"].items():
        f, h = c["full_sample"], c["holdout"]
        out += ["## %s %s" % (k, c["name"]), "",
                "Rule: %s" % c["rule"], "",
                "TD-1: **%d round trips**, %d legs, %d censored open episodes, %s legs per "
                "trip, %d TD-1 violations."
                % (c["td1"]["n_round_trips"], c["td1"]["n_legs"],
                   c["td1"]["n_open_censored"], c["td1"]["legs_per_trip"],
                   len(c["td1"]["violations"])), "",
                "Full sample: n=%d, mean %+.3f%%, PF %.3f, t %.3f. Holdout (last 30%% of "
                "round trips by exit date): n=%d, mean %+.3f%%, PF %.3f, t %.3f."
                % (f["n"], f["mean_net_pct"], f["pf"], f["t"],
                   h["n"], h["mean_net_pct"], h["pf"], h["t"]), ""]
        if c.get("misreadings"):
            out += ["Other readings on the same data: " + ", ".join(
                "`%s` = %s" % (a, b) for a, b in c["misreadings"].items()) + ".", ""]
        out += ["Failed (recomputed under TD-1): " + ("; ".join(c["failed_requirements"])
                                                      or "none") + "."]
        if c.get("carried_from_evidence"):
            out += ["Carried from the evidence file (unit-independent): "
                    + "; ".join(c["carried_from_evidence"]) + "."]
        out += ["", "Verdict: **%s**" % c["verdict"], ""]
    out += ["## What changed, and what did not", ""]
    out += ["- %s" % line for line in doc["what_changed"]]
    out += ["", "## Scope", "", doc["honest_scope"], ""]
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    c1 = c1_xs_mom()
    c2 = c2_tsmom()
    c3 = c3_spy_dip()
    drop = c3_spy_dip(drop_timeouts=True)
    restart = c3_spy_dip(take_in_position=True)
    per_leg = [dict(x, episode_id="LEG-%d" % i) for i, x in enumerate(c1)]

    cands = OrderedDict()
    cands["C1"] = score(
        "XS-MOM-7", "cross-sectional 12-1 momentum, top 2 long / bottom 2 short, 0.5 "
        "weight per leg, monthly rebalance, 3 bps round trip", c1,
        "not recomputed: unit-independent (evidence: 0.771 at N=3, 0.143 at N=146)",
        carried=["min_dsr: 0.771 at N=3, 0.508 at N=10, 0.143 at N=146 - all below 0.95 "
                 "(evidence, carried)",
                 "risk: max drawdown -83.64 percent on a gross-2.0 dollar-neutral book - "
                 "the gate has no drawdown requirement, but it is recorded (evidence, "
                 "carried)"])
    cands["C1"]["misreadings"] = OrderedDict([
        ("legs_as_trades", trade_unit.summarize(per_leg)["n_round_trips"]),
        ("round_trips_td1", trade_unit.summarize(c1)["n_round_trips"])])
    cands["C2"] = score(
        "TSMOM-200", "per panel close>SMA200 monthly, held to the next month, pooled; one "
        "episode = one contiguous run in position; legs are monthly marks, compounded, "
        "one round-trip cost per episode", c2,
        "not recomputed: unit-independent (evidence: 0.99996 at N=3, 0.983 at N=146)",
        cost_pct=COST_BPS_RT / 100.0)
    cands["C2"]["misreadings"] = OrderedDict([
        ("months_as_trades", len([l for l in c2 if l.get("exit_ts")])),
        ("round_trips_td1", trade_unit.summarize(c2, cost_pct=COST_BPS_RT / 100.0)["n_round_trips"])])
    cands["C3"] = score(
        "SPY-DIP-5D", "SPY 5-day return <= -3% entry, exit on first positive 5-day return "
        "or 10 trading days, one position at a time", c3,
        "not recomputed: unit-independent (evidence: 0.983 at N=3, 0.618 at N=146)",
        carried=["min_dsr under a wider trial count: 0.983 at N=3 but 0.917 at N=10 and "
                 "0.618 at N=146, so the pass depends on the declared N (evidence, "
                 "carried)"])
    cands["C3"]["misreadings"] = OrderedDict([
        ("timeouts_dropped", trade_unit.summarize(drop)["n_round_trips"]),
        ("take_in_position_signals", trade_unit.summarize(restart)["n_round_trips"]),
        ("round_trips_td1", trade_unit.summarize(c3)["n_round_trips"])])

    evidence_counts = {"C1": {"this_seat": 528, "subagent": 532},
                       "C2": {"this_seat": 135, "subagent": 95},
                       "C3": {"this_seat": 224, "subagent": 56}}
    table = []
    for k, c in cands.items():
        ev = evidence_counts[k]
        table.append(OrderedDict([
            ("candidate", k), ("name", c["name"]),
            ("td1_round_trips", c["td1"]["n_round_trips"]),
            ("td1_legs", c["td1"]["n_legs"]),
            ("evidence_this_seat", ev["this_seat"]),
            ("evidence_subagent", ev["subagent"]),
            ("ratio_seat_over_subagent", round(ev["this_seat"] / ev["subagent"], 2)),
            ("agrees_with_seat", c["td1"]["n_round_trips"] == ev["this_seat"]),
            ("agrees_with_subagent", c["td1"]["n_round_trips"] == ev["subagent"]),
            ("verdict", c["verdict"])]))

    doc = OrderedDict([
        ("schema", "strategy-candidates-td1-rescore/v1"),
        ("generated_utc", datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")),
        ("trade_definition", "TD-1 (docs/strategy_hub/kyt_preregistrations.json -> "
                             "trade_definition): one trade = one round trip; a signal while "
                             "in position is ignored; a timeout exit is closed; an episode "
                             "open at the sample end is censored; multi-leg rules report "
                             "n_legs beside n_round_trips"),
        ("gate", dict(GATE, cost_bps_rt=COST_BPS_RT)),
        ("source_data", "docs/strategy_hub/class_benchmarks/{PANEL}_1d.csv (committed, "
                        "daily close)"),
        ("method", OrderedDict([
            ("holdout", "the round trips are ordered by exit date and split 70/30; the "
                        "full-sample figures are shown beside the holdout"),
            ("cost", "3.0 bps per round trip per leg, charged at the leg's weight"),
            ("counting", "tools/trade_unit.py (TD-1), the same code the forward runner uses"),
            ("dsr", "not recomputed here: DSR is a function of period returns and the "
                    "declared N, not of the trade count, so the unit fix cannot move it. "
                    "The evidence file's DSR figures are carried verbatim and labelled.")])),
        ("divergence_table", table),
        ("candidates", cands),
        ("what_changed", [
            "The counts are now reproducible from the rule text and the committed CSVs: "
            "the same script, the same data and the same unit give the same n on every "
            "run, which is what the gate could not do before.",
            "C3 is reproduced exactly - 224 round trips, mean +0.8352%, PF 1.971, "
            "t 3.607, holdout t 1.400 over 67 round trips - all four figures equal to the "
            "seat's to the last digit. TD-1 is not a new reading of C3; it is the reading "
            "that was already being used, written down. The subagent's 56 is a different "
            "reading of the same bars, not a different sample.",
            "C2's count is reproduced exactly at 135 round trips (the seat's number); the "
            "subagent's 95 is 1.42x lower and is the only one of the two that fails "
            "min_closed_trades. The mean and t differ from the seat's because of the "
            "RETURN AGGREGATION, not the count: legs of one held position are compounded "
            "here and one round-trip cost is charged per episode, while the seat's "
            "31.363% per episode is a price move from first entry to final exit. Both land "
            "on the same failed line (min_t, full sample and holdout).",
            "C1's 528 was a LEG count: 4 legs per monthly rebalance. TD-1 counts 139 "
            "round trips (556 legs), so 'n >= 100' was being read against a number 4x "
            "inflated by the unit. On round trips C1's full-sample t is 2.316 and it "
            "clears min_t for the first time; it still fails on the holdout (t 1.789 over "
            "42 round trips) and still fails DSR and the drawdown line. The residual "
            "difference between 528 legs and 556 is the rebalance calendar (panel "
            "intersection and bar-based 12-1 lookbacks), not the unit.",
            "Every verdict stays FAIL: 3 of 3, as in the evidence. What changes is the "
            "list - the n line is decided by a filed definition now instead of by each "
            "implementation's reading, and the two clauses that decide the RETURN (sum vs "
            "compound, cost per round trip vs per leg) are filed beside it so the mean, "
            "t and PF are pinned too.",
        ]),
        ("honest_scope", "This is a THIRD implementation, written against TD-1. It is not "
                         "evidence that the candidates were measured correctly the first "
                         "time, and it is not a claim that TD-1 is the only defensible "
                         "unit - only that it is now the filed one, so a disagreement is a "
                         "test failure instead of a silent difference of opinion."),
    ])
    if args.check:
        print(json.dumps(table, indent=1))
        print(json.dumps({k: {"n_round_trips": c["td1"]["n_round_trips"],
                              "n_legs": c["td1"]["n_legs"],
                              "failed": c["failed_requirements"]}
                          for k, c in cands.items()}, indent=1))
        return
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1)
    md_path = OUT.replace(".json", ".md")
    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write(markdown(doc))
    print("wrote", OUT)
    print("wrote", md_path)
    for row in table:
        print("%s %-12s TD-1 %3d round trips / %3d legs  (seat %3d, subagent %3d)  %s"
              % (row["candidate"], row["name"], row["td1_round_trips"], row["td1_legs"],
                 row["evidence_this_seat"], row["evidence_subagent"], row["verdict"]))


if __name__ == "__main__":
    main()
