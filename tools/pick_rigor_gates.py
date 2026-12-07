#!/usr/bin/env python3
"""pick_rigor_gates.py — the backtest-rigor gates from the literature, applied to this hub's picks.

Read-only, stdlib only. Every gate below is one of the checks that López de
Prado / Bailey ("The Deflated Sharpe Ratio", "The Probability of Backtest
Overfitting", *Seven Sins of Quantitative Investing*) and the paperswithbacktest
checklist require before a backtest may be believed. Each gate is computed from
the row's own per-trade ledger (docs/strategy_hub/trade_log.csv) and its declared
evidence (docs/strategy_hub/strategies_hub.json) — never from a headline that
ships next to its own rows.

    python3 tools/pick_rigor_gates.py                  # report
    python3 tools/pick_rigor_gates.py --json PATH      # snapshot
    python3 tools/pick_rigor_gates.py --check          # exit 2 while any
                                                       # computable gate fails

Every row must declare a numeric cost_bps_rt before it may enter a gate
(COST_DECLARED). A null/absent/non-numeric cost is rejected with a named error
and the row is reported BLOCKED; it is never repriced at an assumed cost of
zero, which is what made the 2x-cost gate a no-op for un-priced rows. The
resolution order and rejection rules live in tools/cost_gate_validation.py.

What is deliberately NOT computed, because the hub's data cannot support it:

  * PBO by CSCV. It needs a variants x periods return matrix; the hub's rows are
    different symbols and periods, so a CSCV matrix would be fabricated. The
    module says so per run rather than guessing.
  * Look-ahead and live-signal parity. Both need a decision timestamp (the time
    the signal was formed) and the live order path. trade_log.csv records fills,
    not decisions, so the gate is reported N/A — an N/A is not a pass.
  * Market impact / capacity. Requires displayed size and depth. Absent.
  * Intrabar MAE. Only closed trade returns exist, so the worst single trade is
    reported as a lower bound of MAE, labelled as such.
"""
from __future__ import annotations

import collections
import csv
import json
import math
import os
import sys
from statistics import NormalDist

# Prefer the `tools.` name when the package is importable: a test session that has
# put tools/ on sys.path (many tests do) would otherwise bind a SECOND module object
# named `cost_gate_validation`, and its MissingCostError is not the one
# `tools.cost_gate_validation.MissingCostError` the caller catches. Script mode
# (python tools/pick_rigor_gates.py) cannot import `tools.` and falls back below.
try:
    from tools.cost_gate_validation import (COST_FIELD, MissingCostError,
                                            cost_for_trade, resolve_row_cost)
except ImportError:  # pragma: no cover - script layout only
    from cost_gate_validation import (COST_FIELD, MissingCostError,
                                      cost_for_trade, resolve_row_cost)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
HUB = os.path.join(ROOT, "docs", "strategy_hub")
PAYLOAD = os.path.join(HUB, "strategies_hub.json")
LEDGER = os.path.join(HUB, "trade_log.csv")
PAYLOAD_NAME = os.path.basename(PAYLOAD)

# Pre-registered thresholds. Declared once, applied uniformly, not tuned per row.
MIN_TRADES = 100          # a screening floor, not proof: 30-50 trades is noise
MIN_CLUSTERS = 30         # independent entry-date clusters
PSR_HURDLE = 0.95         # P( true SR > 0 ) required
DSR_HURDLE = 0.0          # SR must beat the expected max under N trials
COST_STRESS_MULT = 2.0    # reprice every trade at 2x the recorded cost
MAX_DD_PCT = 50.0         # risk budget for a standalone pick
MAX_WORST_TRADE_PCT = 20.0  # placeholder ruin proxy; a lower bound on MAE
MIN_YEARS = 3             # regime coverage
MIN_QUARTERS = 8
MAX_QUARTER_SHARE = 0.40  # no single quarter may carry the result
MAX_TOP_SYMBOL_SHARE = 0.50
EULER_GAMMA = 0.5772156649015329
NORM = NormalDist()


def _moments(xs):
    n = len(xs)
    m = sum(xs) / n
    if n < 2:
        return m, 0.0, 0.0, 3.0
    v = sum((x - m) ** 2 for x in xs) / (n - 1)
    sd = math.sqrt(v)
    if sd == 0:
        return m, sd, 0.0, 3.0
    skew = sum(((x - m) / sd) ** 3 for x in xs) / n
    kurt = sum(((x - m) / sd) ** 4 for x in xs) / n
    return m, sd, skew, kurt


def psr(xs, sr_star=0.0):
    """Probabilistic Sharpe Ratio (Bailey & López de Prado 2012).

    P(true SR > sr_star) with SR measured per trade (not annualised) and the
    sampling variance of SR corrected for skew and kurtosis: a strategy whose
    returns have fat left tails gets less credit per unit of SR, which is the
    whole point for FX carry and short-vol books.
    """
    n = len(xs)
    m, sd, g3, g4 = _moments(xs)
    if n < 3 or sd == 0:
        return None
    sr = m / sd
    den = 1.0 - g3 * sr + (g4 - 1.0) / 4.0 * sr * sr
    if den <= 0:
        return None
    return NORM.cdf((sr - sr_star) * math.sqrt(n - 1) / math.sqrt(den))


def expected_max_sr(n_trials, sr_var):
    """E[max of N iid SR estimates] under the null (Bailey & López de Prado).

    This is the deflation term: if you tried N variants, the best one's SR is
    expected to look this large even when the true SR is zero.
    """
    if n_trials < 2:
        return 0.0
    a = NORM.inv_cdf(1.0 - 1.0 / n_trials)
    b = NORM.inv_cdf(1.0 - 1.0 / (n_trials * math.e))
    return math.sqrt(sr_var) * ((1.0 - EULER_GAMMA) * a + EULER_GAMMA * b)


def dsr(xs, n_trials):
    """Deflated Sharpe Ratio: PSR evaluated at the expected-max hurdle."""
    n = len(xs)
    if n < 3:
        return None, None
    _m, sd, _g3, _g4 = _moments(xs)
    if sd == 0:
        return None, None
    sr = _m / sd
    v_sr = (1.0 + 0.5 * sr * sr) / (n - 1)   # sampling variance of SR
    sr0 = expected_max_sr(n_trials, v_sr)
    return psr(xs, sr0), sr0


def drawdown(nets, exits):
    """Max drawdown of an equal-notional sequence, its duration, worst trade.

    The curve is built from the realised trade returns in exit order. This is the
    backtest's realised drawdown, not a stress drawdown: a short-gamma book with
    no crisis in the sample always looks smoother than it is.
    """
    eq, peak, mdd, peak_i, mdd_len = 1.0, 1.0, 0.0, -1, 0
    for i, v in enumerate(nets):
        eq *= (1.0 + v / 100.0)
        if eq > peak:
            peak, peak_i = eq, i
        dd = (eq / peak - 1.0) * 100.0
        if dd < mdd:
            mdd, mdd_len = dd, i - peak_i
    return mdd, mdd_len, min(nets) if nets else None


def load():
    with open(PAYLOAD) as fh:
        doc = json.load(fh)
    rows = {(s.get("agent"), s.get("id")): s for s in doc.get("strategies", [])}
    by = collections.defaultdict(list)
    with open(LEDGER, newline="") as fh:
        for r in csv.DictReader(fh):
            by[(r.get("agent"), r.get("row_id"))].append(r)
    return rows, by


def gates_for(key, s, trs, n_trials_in_class):
    ev = s.get("evidence") or {}
    out = {}

    def put(name, ok, detail):
        out[name] = {"pass": ok, "detail": detail}

    # ---- G0: the row must declare its cost before any gate may use it ---------
    # Validation runs FIRST, on every row entering the gate, including rows with
    # no ledger. A null/absent/non-numeric cost_bps_rt raises MissingCostError
    # naming the row and the field instead of letting the cost stress below
    # reprice the row at an assumed cost of zero (which is how this gate was a
    # no-op: a free strategy always survives a 2x-cost stress). Resolution order
    # and the rejection rules live in tools/cost_gate_validation.py.
    row_cost, cost_source = resolve_row_cost(s, source=PAYLOAD_NAME)
    put("COST_DECLARED", True,
        "%.2f bps from %s" % (row_cost, cost_source))

    # A row with no ledger rows at all has no evidence to test. Say that once,
    # and mark the ledger-derived gates N/A: reporting "mean mismatch" or
    # "net > gross" on zero rows invents a finding the data does not support.
    if not trs:
        out["HAS_LEDGER"] = {"pass": False,
                             "detail": "no rows in trade_log.csv"}
        for g in ("ROW_COUNT_MATCHES_DECLARED", "MEAN_MATCHES_DECLARED",
                  "STAMPS_PRESENT", "NO_DUPLICATE_TRADES", "NET_LE_GROSS",
                  "MIN_TRADES", "MIN_CLUSTERS", "PSR_GT_HURDLE", "DSR_GT_ZERO",
                  "COST_STRESS_2X", "DRAWDOWN_WITHIN_BUDGET",
                  "WORST_TRADE_WITHIN_BUDGET", "REGIME_COVERAGE",
                  "NO_QUARTER_DOMINANCE", "NO_SYMBOL_DOMINANCE"):
            out[g] = {"pass": None, "detail": "N/A: no ledger rows"}
        out["LIVE_SIGNAL_PARITY"] = {"pass": None, "detail": "N/A: no ledger rows"}
        out["LOOKAHEAD_FREE"] = {"pass": None, "detail": "N/A: no ledger rows"}
        out["CAPACITY_MEASURED"] = {"pass": None, "detail": "N/A: no ledger rows"}
        return out
    out["HAS_LEDGER"] = {"pass": True, "detail": "%d row(s)" % len(trs)}

    # ---- G1-G3 ledger vs declaration: the row cannot have two truths ----------
    nets = []
    for t in trs:
        try:
            nets.append(float(t["net_pct"]))
        except (TypeError, ValueError):
            continue
    put("ROW_COUNT_MATCHES_DECLARED", len(nets) == ev.get("n"),
        "rows=%d declared n=%s" % (len(nets), ev.get("n")))
    if nets:
        m = sum(nets) / len(nets)
        dm = ev.get("mean_net_pct")
        put("MEAN_MATCHES_DECLARED",
            isinstance(dm, (int, float)) and abs(dm - m) <= 1e-3,
            "ledger mean=%.4f declared=%s" % (m, dm))
    else:
        # Rows exist but carry no numeric net_pct: nothing to reconcile, and
        # nothing to score. Not-evaluable is the honest answer.
        put("MEAN_MATCHES_DECLARED", None, "no numeric net_pct in the ledger")

    # ---- G4 stamps: a trade nobody can place in time cannot be clustered ------
    unstamped = sum(1 for t in trs if not (t.get("entry_utc") or "").strip())
    put("STAMPS_PRESENT", unstamped == 0, "%d row(s) without entry_utc" % unstamped)

    # ---- G5 duplicate ids ----------------------------------------------------
    tk = collections.Counter(t.get("trade_id") for t in trs)
    dups = sum(c - 1 for c in tk.values() if c > 1)
    put("NO_DUPLICATE_TRADES", dups == 0, "%d duplicate trade_id(s)" % dups)

    # ---- G6 gross >= net: a ledger where net > gross has no cost in it ---------
    # Blank gross_pct is a separate finding (the row cannot be repriced at any
    # cost) and is reported as not-evaluable, not as an inverted-cost failure.
    bad, blank = 0, 0
    for t in trs:
        g, nt = (t.get("gross_pct") or "").strip(), (t.get("net_pct") or "").strip()
        if not g or not nt:
            blank += 1
            continue
        if float(nt) > float(g) + 1e-9:
            bad += 1
    put("NET_LE_GROSS", (bad == 0) if not blank else None,
        "%d row(s) with net > gross; %d without a gross figure" % (bad, blank))

    # ---- G7/G8 sample size: the two floors the literature insists on ----------
    clusters = len({(t.get("entry_utc") or "")[:10] for t in trs})
    put("MIN_TRADES", len(nets) >= MIN_TRADES,
        "n=%d needs >= %d" % (len(nets), MIN_TRADES))
    put("MIN_CLUSTERS", clusters >= MIN_CLUSTERS,
        "%d entry-date cluster(s), needs >= %d" % (clusters, MIN_CLUSTERS))

    # ---- G9/G10 selection-aware significance ---------------------------------
    p = psr(nets) if len(nets) >= 3 else None
    put("PSR_GT_HURDLE", p is not None and p >= PSR_HURDLE,
        "PSR=%s hurdle %.2f (n=%d)" % ("%.3f" % p if p is not None else "n/a",
                                       PSR_HURDLE, len(nets)))
    d, sr0 = dsr(nets, n_trials_in_class) if len(nets) >= 3 else (None, None)
    put("DSR_GT_ZERO", d is not None and d >= DSR_HURDLE,
        "DSR=%s expected-max SR=%s over %d trial(s) in class"
        % ("%.3f" % d if d is not None else "n/a",
           "%.3f" % sr0 if sr0 is not None else "n/a", n_trials_in_class))

    # ---- G11 cost stress: the edge must survive 2x what was charged -----------
    # Every trade is repriced at 2x its own cost, falling back to the row's own
    # explicit cost -- never to zero. A trade that has neither raises; G0 above
    # already guarantees the row declares one, so this is a belt-and-braces check
    # for a trade that overrides the row with garbage.
    stressed = []
    for i, t in enumerate(trs):
        try:
            net = float(t["net_pct"])
        except (TypeError, ValueError):
            continue
        cost_bps = cost_for_trade(t, i, row_cost=row_cost,
                                  row_id=s.get("id") or key[1],
                                  source=PAYLOAD_NAME)
        stressed.append(net - (COST_STRESS_MULT - 1.0) * cost_bps / 100.0)
    sm = sum(stressed) / len(stressed) if stressed else None
    put("COST_STRESS_2X", (sm > 0) if sm is not None else None,
        "mean %s at %gx cost (base %s) using %s"
        % ("%+.4f%%" % sm if sm is not None else "n/a", COST_STRESS_MULT,
           "%+.4f%%" % (sum(nets) / len(nets)) if nets else "n/a", cost_source))

    # ---- G12/G13 drawdown and ruin plausibility -------------------------------
    if nets:
        ordered = sorted(zip([t.get("exit_utc") or "" for t in trs], nets),
                         key=lambda x: x[0])
        mdd, mdd_len, worst = drawdown([v for _, v in ordered], None)
        put("DRAWDOWN_WITHIN_BUDGET", mdd >= -MAX_DD_PCT,
            "max DD %.2f%% (budget -%.0f%%), %d trade(s) peak-to-trough"
            % (mdd, MAX_DD_PCT, mdd_len))
        put("WORST_TRADE_WITHIN_BUDGET", worst >= -MAX_WORST_TRADE_PCT,
            "worst trade %.2f%% is a lower bound on MAE (budget -%.0f%%)"
            % (worst, MAX_WORST_TRADE_PCT))
    else:
        put("DRAWDOWN_WITHIN_BUDGET", False, "no rows")
        put("WORST_TRADE_WITHIN_BUDGET", False, "no rows")

    # ---- G14/G15 regime coverage and concentration ----------------------------
    qs = collections.Counter()
    ys = set()
    for t in trs:
        d = (t.get("entry_utc") or t.get("entry_et") or "")[:10]
        if len(d) >= 7:
            ys.add(d[:4])
            qs["%s-Q%d" % (d[:4], (int(d[5:7]) - 1) // 3 + 1)] += 1
    tot_q = sum(qs.values()) or 1
    top_q_share = max(qs.values()) / tot_q if qs else 0.0
    put("REGIME_COVERAGE", len(ys) >= MIN_YEARS and len(qs) >= MIN_QUARTERS,
        "%d year(s), %d quarter(s); needs >= %d / >= %d"
        % (len(ys), len(qs), MIN_YEARS, MIN_QUARTERS))
    put("NO_QUARTER_DOMINANCE", top_q_share <= MAX_QUARTER_SHARE,
        "largest quarter carries %.0f%% of rows (max %.0f%%)"
        % (100 * top_q_share, 100 * MAX_QUARTER_SHARE))
    sy = collections.Counter(t.get("symbol") for t in trs)
    top_sym_share = (max(sy.values()) / sum(sy.values())) if sy else 0.0
    put("NO_SYMBOL_DOMINANCE", top_sym_share <= MAX_TOP_SYMBOL_SHARE,
        "largest symbol %s carries %.0f%% of rows (max %.0f%%)"
        % (max(sy, key=sy.get) if sy else "n/a", 100 * top_sym_share,
           100 * MAX_TOP_SYMBOL_SHARE))

    # ---- G16 forward vs backtest divergence, when both exist ------------------
    fw = ev.get("forward") or {}
    if (fw.get("n") or 0) >= MIN_TRADES and nets:
        fm = fw.get("mean_net_pct")
        bm = sum(nets) / len(nets)
        if isinstance(fm, (int, float)):
            same_sign = (fm >= 0) == (bm >= 0)
            put("FORWARD_SIGN_AGREES", same_sign,
                "backtest %+.4f%% vs forward %+.4f%% (n=%d)"
                % (bm, fm, fw.get("n")))
    # ---- reported N/A on purpose ---------------------------------------------
    out["LIVE_SIGNAL_PARITY"] = {"pass": None,
                                 "detail": "N/A: no decision timestamp in the ledger"}
    out["LOOKAHEAD_FREE"] = {"pass": None,
                             "detail": "N/A: signal time is not recorded, only fills"}
    out["CAPACITY_MEASURED"] = {"pass": None,
                               "detail": "N/A: no displayed size / depth in the ledger"}
    return out


def main(argv):
    rows, by = load()
    by_class = collections.Counter(s.get("asset_class") for s in rows.values())
    results = {}
    cost_blocked = []
    for key, s in rows.items():
        trs = by.get(key) or []
        try:
            g = gates_for(key, s, trs, by_class.get(s.get("asset_class"), 1))
        except MissingCostError as exc:
            # Fail closed: the row never reaches a gate, and the CLI exits
            # non-zero under --check. The message names the file, the strategy
            # id and the field, so the fix is obvious without reading the code.
            cost_blocked.append(str(exc))
            results["%s:%s" % key] = {
                "agent": key[0], "row_id": key[1],
                "asset_class": s.get("asset_class"), "status": s.get("status"),
                "gates": {"COST_DECLARED": {"pass": False, "detail": str(exc)}},
                "computable": 1, "na": 0,
                "failed": ["COST_DECLARED"], "unverified": [],
                "verdict": "BLOCKED", "cost_error": str(exc),
            }
            continue
        decided = {k: v for k, v in g.items() if v["pass"] is not None}
        failed = sorted(k for k, v in decided.items() if not v["pass"])
        unverified = sorted(k for k, v in g.items() if v["pass"] is None)
        results["%s:%s" % key] = {
            "agent": key[0], "row_id": key[1], "asset_class": s.get("asset_class"),
            "status": s.get("status"), "gates": g,
            "computable": len(decided), "na": len(g) - len(decided),
            "failed": failed, "unverified": unverified,
            "verdict": ("HARDENED" if not failed else "BLOCKED"),
        }
    out = {
        "protocol": "pick-rigor-gates/v1",
        "source": "docs/strategy_hub/trade_log.csv + strategies_hub.json",
        "thresholds": {
            "MIN_TRADES": MIN_TRADES, "MIN_CLUSTERS": MIN_CLUSTERS,
            "PSR_HURDLE": PSR_HURDLE, "DSR_HURDLE": DSR_HURDLE,
            "COST_STRESS_MULT": COST_STRESS_MULT, "MAX_DD_PCT": MAX_DD_PCT,
            "MAX_WORST_TRADE_PCT": MAX_WORST_TRADE_PCT,
            "MIN_YEARS": MIN_YEARS, "MIN_QUARTERS": MIN_QUARTERS,
            "MAX_QUARTER_SHARE": MAX_QUARTER_SHARE,
            "MAX_TOP_SYMBOL_SHARE": MAX_TOP_SYMBOL_SHARE,
        },
        "not_computed": {
            "PBO_CSCV": "needs a variants x periods matrix; the hub's rows are "
                        "different symbols/periods, so a CSCV matrix would be fabricated",
            "lookahead": "no decision timestamp, only fills",
            "live_parity": "no live order path in the ledger",
            "capacity": "no displayed size or depth",
            "intrabar_mae": "closed returns only; worst trade is a lower bound",
        },
        "trials_per_class": dict(by_class),
        "cost_undeclared": cost_blocked,
        "rows": results,
    }
    hard = [r for r in results.values() if r["verdict"] == "HARDENED"]
    blocked = [r for r in results.values() if r["verdict"] == "BLOCKED"]
    print("# Pick rigor gates\n")
    print("rows %d · HARDENED %d · BLOCKED %d" % (len(results), len(hard), len(blocked)))
    if cost_blocked:
        print("\n## COST_UNDECLARED — rejected before any gate (%d row(s))\n"
              % len(cost_blocked))
        print("A null/absent/non-numeric cost_bps_rt is not a zero-cost strategy; "
              "these rows never enter a gate until the cost is stated.\n")
        for msg in cost_blocked[:40]:
            print("- %s" % msg)
        if len(cost_blocked) > 40:
            print("- ... and %d more" % (len(cost_blocked) - 40))
    print("trials per class (the DSR deflation term): %s\n"
          % ", ".join("%s=%d" % kv for kv in sorted(by_class.items())))
    why = collections.Counter(f for r in blocked for f in r["failed"])
    print("## gate failure counts\n")
    for k, v in why.most_common():
        print("| %-28s | %4d |" % (k, v))
    # ---- per asset class: the unit a decision is actually made in -------------
    by_class = collections.defaultdict(list)
    for r in results.values():
        by_class[r["asset_class"]].append(r)
    print("\n## Per asset class\n")
    print("| class | rows | hardened | no ledger | top blocker | best PSR |")
    print("|---|---|---|---|---|---|")
    class_rows = {}
    for cls in sorted(by_class, key=lambda c: -len(by_class[c])):
        rs = by_class[cls]
        hard_c = sum(1 for r in rs if r["verdict"] == "HARDENED")
        noled = sum(1 for r in rs
                    if not (r["gates"].get("HAS_LEDGER") or {}).get("pass")
                    and not r.get("cost_error"))
        why_c = collections.Counter(f for r in rs for f in r["failed"]
                                    if f != "HAS_LEDGER")
        top = why_c.most_common(1)[0][0] if why_c else "-"
        psrs = []
        for r in rs:
            d = r["gates"].get("PSR_GT_HURDLE", {}).get("detail", "")
            if d.startswith("PSR="):
                try:
                    psrs.append((float(d.split()[0][4:]), r["row_id"]))
                except ValueError:
                    pass
        best = max(psrs) if psrs else (None, "-")
        print("| %s | %d | %d | %d | %s | %s |"
              % (cls, len(rs), hard_c, noled, top,
                 "%s (%.3f)" % (best[1], best[0]) if best[0] is not None else "-"))
        class_rows[cls] = {
            "rows": len(rs), "hardened": hard_c, "no_ledger": noled,
            "blockers": dict(why_c), "best_psr": {
                "row": best[1], "psr": best[0]},
        }
    out["by_class"] = class_rows

    print("\n## HARDENED rows\n")
    print("Passing every computable gate. Every row here still has live-signal "
          "parity, look-ahead and capacity unverified — those need a decision "
          "timestamp and a live order path the ledger does not carry.\n")
    for r in sorted(hard, key=lambda x: -x["computable"]):
        print("- %s/%s (%s, %s) — unverified: %s"
              % (r["agent"], r["row_id"], r["asset_class"], r["status"],
                 ", ".join(x for x in r["unverified"]
                           if x not in ("LIVE_SIGNAL_PARITY", "LOOKAHEAD_FREE",
                                        "CAPACITY_MEASURED")) or "none"))
    print("\n## BLOCKED rows — first failure each\n")
    for r in sorted(blocked, key=lambda x: x["failed"][0]):
        g = r["failed"][0]
        print("- %-5s %-30s %-24s %s" % (r["row_id"], (r["agent"] or "")[:5],
                                         r["asset_class"], r["failed"][:3]))
    if "--check" in argv:
        return 2 if blocked else 0
    if "--json" in argv:
        path = argv[argv.index("--json") + 1]
        with open(path, "w") as fh:
            json.dump(out, fh, indent=1, sort_keys=True)
            fh.write("\n")
        print("\nwrote %s" % os.path.relpath(path, ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
