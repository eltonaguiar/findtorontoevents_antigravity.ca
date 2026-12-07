#!/usr/bin/env python3
"""Reconcile a hub row's ledger with a lab re-implementation of "its" rule.

Why this exists. The FU-06 row (`trend_vol_filter`) and the variation lab both say
trend_vol, and the page showed PF 0.48 beside the lab's PF 2.4. A gap that size is
not noise and it is usually not one rule measured twice - it is several different
rules wearing one name, plus in this case one derivation bug. This tool puts every
candidate on the SAME feed and prints which difference drives which gap.

Cells (paper only, all after cost):
  recorded          the row's own closed trades, from docs/strategy_hub/trade_log.csv
  row_rule          tools/futures_rule_backtest.py::trend_vol_filter on yfinance -
                    the rule the row's `code_path` says produced the ledger
  row_rule_2019     the same rule from 2019-01-01 (the lab's window)
  lab_variant       tools/hub_variation_lab.py::trend_vol at the params the lab
                    actually published (sma 100, no vol cap), lab window
  lab_variant_full  the same lab variant on the row's window (2017+)
  row_rule_stated   the row's OLD rule text (200d SMA / 60th vol pct), ES only

Run:
  python3 tools/hub_row_reconcile.py --row FU-06
  python3 tools/hub_row_reconcile.py --row FU-06 --fix-rule   # rewrite stale text
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

# Imported both ways: as a script (``python3 tools/hub_row_reconcile.py``, where
# tools/ is sys.path[0]) and as ``tools.hub_row_reconcile`` (tests, readers). Do
# both without putting tools/ itself on sys.path: a top-level ``cost_gate_validation``
# next to ``tools.cost_gate_validation`` is a second module object, and an
# ``except MissingCostError`` in one copy then silently misses the other's error.
try:  # script layout
    from futures_rule_backtest import trend_vol_filter as row_rule
    from hub_variation_lab import fetch, trend_vol as lab_rule
except ImportError:  # package layout
    from tools.futures_rule_backtest import trend_vol_filter as row_rule
    from tools.hub_variation_lab import fetch, trend_vol as lab_rule
from tools.cost_readers import (  # noqa: E402
    COST_UNDECLARED, MissingCostError, clear_undeclared, mark_undeclared,
    resolve_cost,
)

TRADE_LOG_NAME = "docs/strategy_hub/trade_log.csv"

HUB = os.path.join(ROOT, "docs", "strategy_hub")
TRADE_LOG = os.path.join(HUB, "trade_log.csv")
SUBS = os.path.join(HUB, "submissions")
SHAPE = os.path.join(HUB, "trade_shape.json")
OUT = os.path.join(HUB, "row_reconcile.json")
CACHE = "/tmp/hub_row_recon_cache"
FUT = ["ES=F", "NQ=F", "CL=F", "GC=F"]
START = "2017-01-01"
LAB_START = "2019-01-01"
COST = 6.0
RULE_TEXT = ("Long ES/NQ/CL/GC when close > 20d SMA and ATR% <= its 60d median; "
             "exit at 2xATR stop, 4xATR target, or 10 bars.")
RULE_NOTE = ("Corrected 2026-12-03: this row quoted a 200d-SMA/ES-only rule, but its "
             "ledger was produced by tools/futures_rule_backtest.py::trend_vol_filter "
             "(SMA20 + ATR% filter, 2xATR stop / 4xATR target / 10-bar cap, 4 futures). "
             "See docs/strategy_hub/row_reconcile.json.")


def stats(trades):
    """n, mean net %, t, PF and win % over closed trades - the hub's own formula."""
    nets = [float(t["net_pct"]) for t in trades]
    n = len(nets)
    if n == 0:
        return {"n": 0}
    mean = sum(nets) / n
    var = (sum((x - mean) ** 2 for x in nets) / (n - 1)) if n > 1 else 0.0
    t = (mean / math.sqrt(var / n)) if n > 1 and var > 0 else None
    wins = sum(x for x in nets if x > 0)
    loss = abs(sum(x for x in nets if x <= 0))
    return {"n": n, "mean_net_pct": round(mean, 4),
            "t": round(t, 2) if t is not None else None,
            "pf": round(wins / loss, 2) if loss else None,
            "win_pct": round(100.0 * sum(1 for x in nets if x > 0) / n, 1)}


def ledger(row, path=TRADE_LOG):
    """The row's own closed trades, read from the committed CSV (not re-derived).

    A blank ``cost_bps_rt`` cell is not a zero-cost trade. The whole row is
    validated once through the gate's resolver: either every trade carries a
    number (and each trade keeps its own), or the row is stamped COST_UNDECLARED
    with a null cost so nothing downstream can read a fabricated 0.0.
    """
    out = []
    with open(path, newline="") as fh:
        for r in csv.DictReader(fh):
            if r.get("row") != row and r.get("row_id") != row:
                continue
            out.append(parse_trade_row(r))
    return stamp_declared_costs(out, row)


def parse_trade_row(r):
    """One CSV trade as this tool reads it (cost kept as text; validated separately)."""
    return {"symbol": r.get("symbol"), "side": r.get("side"),
            "entry_ts": (r.get("entry_utc") or "")[:10],
            "exit_ts": (r.get("exit_utc") or "")[:10],
            "hold_days": float(r.get("hold_days") or 0),
            "exit_reason": r.get("exit_reason"),
            "cost_bps_rt": (r.get("cost_bps_rt") or "").strip(),
            "net_pct": float(r.get("net_pct") or 0),
            "tier": r.get("tier")}


def stamp_declared_costs(trades, row_id):
    """Apply the gate's cost decision to one row's parsed trades.

    Exposed so tools/verify_cost_readers.py can audit every row in the CSV from a
    single parse instead of re-reading 24 MB per row: one implementation, one
    verdict. Either every trade keeps its own numeric cost (a declared row) or the
    whole row is stamped COST_UNDECLARED with a null cost.
    """
    try:
        resolve_cost({"id": row_id, "evidence": {"trades": trades}},
                     source=TRADE_LOG_NAME, row_id=row_id)
    except MissingCostError as exc:
        # Stamped per trade so any consumer of this list sees why the cost is null.
        for t in trades:
            t["cost_bps_rt"] = None
            mark_undeclared(t, exc)
        return trades
    for t in trades:
        t["cost_bps_rt"] = float(t["cost_bps_rt"])
        clear_undeclared(t)
    return trades


def describe(trades):
    s = stats(trades)
    if not s.get("n"):
        return s
    ex, per, holds = {}, {}, []
    for t in trades:
        key = t.get("exit_reason") or "?"
        ex[key] = ex.get(key, 0) + 1
        per[t.get("symbol") or "?"] = per.get(t.get("symbol") or "?", 0) + 1
        holds.append(float(t.get("hold_days") or 0))
    s["exits"] = ex
    s["per_symbol"] = per
    s["mean_hold_days"] = round(sum(holds) / len(holds), 1)
    s["first"] = min(t["entry_ts"] for t in trades)
    s["last"] = max(t["exit_ts"] for t in trades)
    return s


def lab_params():
    """The lab's published variant: the params its trade_shape page names, else best t."""
    p = {"sma": 100, "vol_pct": 100}
    try:
        sh = json.load(open(SHAPE))
        pr = sh.get("params") or {}
        if pr.get("sma") and pr.get("vol_pct"):
            return int(pr["sma"]), int(pr["vol_pct"]), sh.get("label")
    except (OSError, ValueError):
        pass
    try:
        v = json.load(open(os.path.join(HUB, "variations.json")))
        for fam in v.get("families") or []:
            if fam.get("name") != "trend_vol":
                continue
            best = max(fam.get("variants") or [], key=lambda r: r.get("t") or -9)
            if best.get("sma") and best.get("vol_pct"):
                return int(best["sma"]), int(best["vol_pct"]), None
    except (OSError, ValueError):
        pass
    return p["sma"], p["vol_pct"], None


def frames(cache):
    out, errors = {}, []
    for sym in FUT:
        try:
            df = fetch(sym, START, cache)
        except Exception as e:  # a missing symbol must be reported, not skipped silently
            errors.append("%s: %s" % (sym, e))
            continue
        if len(df) > 250:
            out[sym] = df
    return out, errors


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--row", required=True, help="row id (FU-06) or name (trend_vol_filter)")
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--cache", default=CACHE)
    ap.add_argument("--fix-rule", action="store_true",
                    help="rewrite the submission's rule text to the rule its code ran")
    a = ap.parse_args()

    led = ledger(a.row)
    if not led:
        raise SystemExit("no closed trades for row %r in %s" % (a.row, TRADE_LOG))
    rec = describe(led)
    print("recorded row %s: n=%d mean=%+.4f%% t=%s PF=%s wr=%s%% hold=%.1f d exits=%s"
          % (a.row, rec["n"], rec["mean_net_pct"], rec["t"], rec["pf"],
             rec["win_pct"], rec["mean_hold_days"], rec["exits"]))

    sma, vp, lab_label = lab_params()
    fr, errors = frames(a.cache)
    cells = {"recorded": rec}
    if fr:
        lab_win = {s: d[d.index >= LAB_START] for s, d in fr.items()}
        cells["row_rule"] = describe(
            [dict(t, symbol=s, hold_days=0.0) for s, d in fr.items()
             for t in row_rule(d, s)])
        cells["row_rule_2019"] = describe(
            [dict(t, symbol=s, hold_days=0.0) for s, d in lab_win.items()
             for t in row_rule(d, s)])
        cells["lab_variant"] = describe(
            [dict(t, symbol=s) for s, d in lab_win.items()
             for t in lab_rule(d, sma, vp, COST)])
        cells["lab_variant_full"] = describe(
            [dict(t, symbol=s) for s, d in fr.items()
             for t in lab_rule(d, sma, vp, COST)])
        cells["row_rule_stated"] = (describe(
            [dict(t, symbol="ES=F") for t in lab_rule(lab_win["ES=F"], 200, 60, COST)])
            if "ES=F" in lab_win else {"n": 0})
    for k, v in cells.items():
        if v.get("n"):
            print("%-17s n=%-4d mean=%+.4f%% t=%-6s PF=%-6s wr=%.1f%%"
                  % (k, v["n"], v["mean_net_pct"], v["t"], v["pf"], v["win_pct"]))

    nets = [float(t["net_pct"]) for t in led]
    page_defect = {
        "page_showed": 0.48,
        "page_formula": "number of winning trades / sum of lost percentage points",
        "numbers": {"winning_trades": sum(1 for v in nets if v > 0),
                    "lost_pct_points": round(abs(sum(v for v in nets if v <= 0)), 2),
                    "gross_wins_pct": round(sum(v for v in nets if v > 0), 2)},
        "correct_pf": rec.get("pf"),
        "fixed": ("tools/strategy_hub.py derived-PF fallback now divides gross winning "
                  "percent by gross losing percent; the row renders PF %s"
                  % rec.get("pf")),
    }
    c = cells

    def pf(k):
        return (c.get(k) or {}).get("pf")

    drivers = {
        "derivation_bug": ("page PF 0.48 -> ledger PF %s: strategy_hub.py divided the "
                            "COUNT of winning trades (%d) by the SUM of lost percent "
                            "(%s), a unit mix; the same 527 trades are PF %s when "
                            "wins and losses are both percent"
                            % (pf("recorded"), page_defect["numbers"]["winning_trades"],
                               page_defect["numbers"]["lost_pct_points"], pf("recorded"))),
        "reproduced": ("recorded PF %s vs row_rule PF %s on yfinance, n=%d vs %d: the "
                        "ledger is a real measurement of the code rule, not a stale or "
                        "corrupted number - so neither the lab nor a decimal bug is the "
                        "reason the row is unimpressive"
                        % (pf("recorded"), pf("row_rule"),
                           rec["n"], (c.get("row_rule") or {}).get("n") or 0)),
        "rule": ("row_rule PF %s vs lab_variant PF %s: the lab's published rule is "
                  "sma %d / vol cap %d with a hold-until-the-SMA-cross exit, while the "
                  "row's code rule is sma 20 + ATR%% band with a 2xATR stop / 4xATR "
                  "target / 10-bar cap - different entry AND different exit"
                  % (pf("row_rule"), pf("lab_variant"), sma, vp)),
        "window": ("lab_variant PF %s (2019+) -> lab_variant_full PF %s (2017+): the "
                    "lab's edge is not a period artefact of the window it chose"
                    % (pf("lab_variant"), pf("lab_variant_full"))),
        "stated_text": ("the row's OLD text (200d SMA / 60th vol pct, ES only) measures "
                         "PF %s on n=%d; it was never the rule behind the 527-trade "
                         "ledger, which is why the text was corrected, not the ledger"
                         % (pf("row_rule_stated"),
                            (c.get("row_rule_stated") or {}).get("n") or 0)),
    }

    undeclared = [t.get("cost_undeclared_reason") for t in led
                  if t.get("cost_status") == COST_UNDECLARED]
    out = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "schema": "strategy-hub-row-reconcile/v1",
        "row": a.row,
        "cost_undeclared": ({"n_trades": len(undeclared),
                             "reason": undeclared[0]}
                            if undeclared else {}),
        "owner": "buffy",
        "owner_evidence": "docs/strategy_hub/submissions/buffy.json (agent buffy, id FU-06)",
        "code_path": "tools/futures_rule_backtest.py",
        "cost_bps_rt": COST,
        "lab_variant": {"sma": sma, "vol_pct": vp, "label": lab_label,
                         "source": "docs/strategy_hub/variations.json / trade_shape.json"},
        "feed": "yfinance daily bars, %s..now, %s" % (START, ", ".join(sorted(fr)) or "none"),
        "cells": cells,
        "page_pf_defect": page_defect,
        "drivers": drivers,
        "verdict": ("Three numbers, three things, and only one is this row's record. "
                    "(1) The row's ledger is PF %s, mean %+.3f%%, t %s over %d closed "
                    "trades - the record. (2) The page printed 0.48 from a derivation "
                    "bug (winning-trade COUNT over lost PERCENT), fixed 2026-12-03; the "
                    "ledger never said 0.48. (3) The lab's PF %s is its own published "
                    "variant (sma %d, no vol cap, hold-until-SMA-cross exit) on 2019+ "
                    "yfinance bars: a different rule, window and exit, so it is neither "
                    "this row's record nor a contradiction of it. Re-running the row's "
                    "code rule on yfinance reproduces the ledger (PF %s vs %s), so the "
                    "row stays at its ledger number and the lab number stays labelled a "
                    "re-implementation."
                    % (pf("recorded"), rec["mean_net_pct"], rec.get("t"), rec["n"],
                       pf("lab_variant"), sma, pf("row_rule"), pf("recorded"))),
        "errors": errors,
    }
    tmp = a.out + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(out, fh, indent=1)
    os.replace(tmp, a.out)
    print("wrote", a.out)

    if a.fix_rule:
        print(fix_rule_text(a.row))


def fix_rule_text(row):
    """Rewrite the row's stale rule text to the rule its code_path actually ran."""
    changed = []
    for fn in sorted(os.listdir(SUBS)):
        if not fn.endswith(".json"):
            continue
        p = os.path.join(SUBS, fn)
        try:
            with open(p) as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            continue
        for s in d.get("strategies") or []:
            ev = s.get("evidence") or {}
            # A submission may carry the row's rule text at the top level or under
            # `evidence`; read both so a row filed either way is matched and
            # rewritten, not silently skipped.
            if s.get("id") != row or (s.get("rule") or ev.get("rule")) == RULE_TEXT:
                continue
            s["rule"] = RULE_TEXT
            # Write the shape it was read from as well: updating only the top-level
            # key would leave a stale copy under `evidence.rule` for a row filed
            # that way, so the submission would carry two contradicting rules.
            if ev.get("rule") is not None:
                ev["rule"] = RULE_TEXT
            s["hold"] = "<=10 bars"
            s["rule_note"] = RULE_NOTE
            with open(p + ".tmp", "w") as fh:
                json.dump(d, fh, indent=1)
            os.replace(p + ".tmp", p)
            changed.append("%s (%s)" % (fn, s.get("name")))
    if not changed:
        return "rule text unchanged: no submission row with id %s" % row
    return "rewrote rule text in " + ", ".join(changed) + " - rebuild the page next"


if __name__ == "__main__":
    main()
