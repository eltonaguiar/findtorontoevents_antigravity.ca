#!/usr/bin/env python3
"""TD-1: the hub's trade unit, in one place.

The gate fixed its thresholds (n >= 100 closed trades, t >= 2.24) but never fixed the
unit, so two implementations of the same rule text produced 56 and 224 trades on the
same SPY bars and disagreed about which requirement a candidate failed
(docs/review_2026-12-08/strategy_candidates.json -> corroboration). The gate text now
declares the unit in docs/strategy_hub/kyt_preregistrations.json (trade_definition TD-1)
and every forward number is counted here, so a second implementation that counts
differently produces a different number ON PURPOSE instead of silently.

TD-1 in four clauses:
  1. one trade = one entry -> exit episode with no overlap. A signal that fires while
     the rule is already in a position is IGNORED, not a second trade. An implementation
     that takes it produces overlapping episodes, which this module reports as a
     violation instead of counting them;
  2. a TIMEOUT exit is a closed trade (the exit_reason records which exit it was);
  3. an episode still open on the last bar of the sample is CENSORED: reported as
     n_open_censored, counted in no statistic (n, mean, t, PF, DSR);
  4. for a multi-leg rule one trade = ONE round trip: the legs are that trade's legs,
     counted separately as n_legs, and the gate compares n_round_trips to
     min_closed_trades - so a 4-leg rebalance is never compared to a single-leg rule on
     the same n >= 100 line.
  5. the ROUND TRIP's return is the return of the position actually held: simultaneous
     legs on different symbols are summed at their weights (they are separate instrument
     round trips), while legs of ONE held position on one symbol are compounded, because
     they are marks of the same position, not additive trades. Cost is charged once per
     instrument round trip, not once per leg.

A leg is the row a rule generator emits, and it carries the fields the hub's forward
runner already produces: entry_ts, exit_ts, net_pct (gross_pct optional), and symbol
where the runner knows it. A leg with no exit_ts is an OPEN leg: censored, never a trade.
Legs of one decision share an episode id; a leg filed without one is its own episode.
"""
from __future__ import annotations

TRADE_DEFINITION_ID = "TD-1"
TRADE_UNIT = "round_trip"
GROUP_KEY = "episode_id"

#: Violations are a diagnostic, not a payload: report the count and the first slice.
MAX_VIOLATIONS = 50

#: Fields a closed leg must carry to be counted. entry_px/exit_px are not required:
#: the count must not depend on whether the generator kept prices around.
LEG_FIELDS = ("entry_ts", "exit_ts", "net_pct")


def is_open(leg):
    """True when the leg never closed - it is censored under TD-1, not a trade."""
    return not (leg.get("exit_ts") and leg.get("entry_ts"))


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def tag_legs(legs, group_key=GROUP_KEY):
    """Return the legs with a deterministic episode id, in input order.

    A generator that emits several legs for one decision (a 4-leg rebalance) must stamp
    the same id on all of them, which is what makes n_round_trips differ from n_legs. A
    leg that arrives without an id becomes its own episode, numbered in input order so
    the result is reproducible for a given trade list.
    """
    tagged = []
    for i, leg in enumerate(legs or []):
        d = dict(leg)
        eid = d.get(group_key)
        if not eid:
            eid = "%s|%s|%d" % (d.get("symbol") or "-", d.get("entry_ts") or "-", i)
            d[group_key] = eid
        else:
            d[group_key] = str(eid)
        tagged.append(d)
    return tagged


def combine_return(group, cost_pct=None):
    """TD-1 clause 5: one round trip's return, from its legs.

    Legs on different symbols are simultaneous positions on different instruments, so
    their returns add at their weights. Legs on ONE symbol are marks of one position, so
    they compound - summing them would overstate a long hold and understate a volatile
    one. With cost_pct given, the legs are read as GROSS and one round-trip cost is
    charged for the episode; otherwise each leg's net_pct is taken as already costed.
    """
    rets = [_num(leg.get("net_pct")) for leg in group]
    symbols = {leg.get("symbol") for leg in group if leg.get("symbol")}
    if len(symbols) > 1:
        gross = sum(rets)
        kind = "sum_of_legs"
    else:
        eq = 1.0
        for r in rets:
            eq *= 1.0 + r / 100.0
        gross = (eq - 1.0) * 100.0
        kind = "compounded"
    if cost_pct is not None:
        net = gross - float(cost_pct)
    else:
        net = gross
    return round(net, 6), kind


def round_trips(legs, group_key=GROUP_KEY, cost_pct=None):
    """Group closed legs into TD-1 round trips, ordered by entry date.

    Returns a list of dicts: episode_id, symbol, entry_ts, exit_ts, n_legs, net_pct,
    combine (sum_of_legs / compounded), sides, exit_reasons. An open leg is skipped: it
    is censored and its episode is excluded even if some of its other legs closed,
    because a partially closed round trip is not a completed trade.

    cost_pct: None means every leg's net_pct is already costed (the forward runner's
    generators subtract cost per leg, and one leg is one instrument round trip). Pass the
    round-trip cost in percent to read the legs as gross and charge it once per episode.
    """
    tagged = tag_legs(legs, group_key)
    groups, order = {}, []
    for leg in tagged:
        eid = leg[group_key]
        if eid not in groups:
            groups[eid] = []
            order.append(eid)
        groups[eid].append(leg)
    trips = []
    for eid in order:
        group = groups[eid]
        if any(is_open(leg) for leg in group):
            continue                      # censored: a round trip is closed only whole
        entry = min(str(leg["entry_ts"]) for leg in group)
        exit_ = max(str(leg["exit_ts"]) for leg in group)
        net, kind = combine_return(group, cost_pct)
        trips.append({
            "episode_id": eid,
            "symbol": group[0].get("symbol") if len({leg.get("symbol") for leg in group}) == 1
            else "multi",
            "entry_ts": entry,
            "exit_ts": exit_,
            "n_legs": len(group),
            "net_pct": net,
            "combine": kind,
            "sides": [leg.get("side") for leg in group],
            "exit_reasons": [leg.get("exit_reason") for leg in group],
        })
    trips.sort(key=lambda t: (t["entry_ts"], t["exit_ts"], str(t["episode_id"])))
    return trips


def overlaps(legs, group_key=GROUP_KEY):
    """TD-1 violations: episodes on one symbol whose [entry, exit] windows intersect.

    This is how the "re-enters while already holding" reading is caught. Intervals are
    built PER SYMBOL from the episode's own legs, so a staggered multi-leg book whose
    episodes overlap in time on different instruments is not flagged. Violations are
    reported, never repaired: silently merging two overlapping episodes would invent a
    trade the rule did not take.
    """
    spans = {}
    for leg in tag_legs(legs, group_key):
        if is_open(leg):
            continue
        key = (leg.get("symbol") or "-", str(leg[group_key]))
        lo, hi = spans.get(key, (None, None))
        e, x = str(leg["entry_ts"]), str(leg["exit_ts"])
        spans[key] = (e if lo is None or e < lo else lo, x if hi is None or x > hi else hi)
    by_symbol = {}
    for (sym, eid), (lo, hi) in spans.items():
        by_symbol.setdefault(sym, []).append({"episode_id": eid, "entry": lo, "exit": hi})
    bad = []
    for sym, rows in by_symbol.items():
        rows.sort(key=lambda r: (r["entry"], r["exit"]))
        for prev, nxt in zip(rows, rows[1:]):
            if nxt["entry"] < prev["exit"]:
                bad.append({"symbol": sym, "first": prev["episode_id"],
                            "second": nxt["episode_id"],
                            "first_exit": prev["exit"], "second_entry": nxt["entry"]})
    return bad


def metric_rows(trips):
    """The rows hub_variation_lab.metrics() consumes: one row per ROUND TRIP."""
    return [{"net_pct": t["net_pct"], "exit_ts": t["exit_ts"],
             "entry_ts": t["entry_ts"], "symbol": t.get("symbol")}
            for t in trips]


def summarize(legs, group_key=GROUP_KEY, cost_pct=None):
    """The TD-1 count block every forward table carries.

    n_round_trips is the number the gate reads; n_legs is reported beside it so a
    multi-leg rule is never compared to a single-leg rule on one n line.
    """
    tagged = tag_legs(legs, group_key)
    trips = round_trips(tagged, group_key, cost_pct)
    closed_legs = [leg for leg in tagged if not is_open(leg)]
    return {
        "trade_definition": TRADE_DEFINITION_ID,
        "unit": TRADE_UNIT,
        "n_round_trips": len(trips),
        "n_legs": len(closed_legs),
        "n_open_censored": sum(1 for leg in tagged if is_open(leg)),
        "legs_per_trip": (round(len(closed_legs) / len(trips), 3) if trips else None),
        "violations": overlaps(tagged, group_key)[:MAX_VIOLATIONS],
        "n_violations": len(overlaps(tagged, group_key)),
        "trips": trips,
        "metric_rows": metric_rows(trips),
    }


# --------------------------------------------------------------------- registry schema
#: Clauses the registry's trade_definition block must state. A gate that declares
#: thresholds but not these can be satisfied by two different counts, which is the
#: defect this file exists to close.
REQUIRED_CLAUSES = ("entry_exit", "in_position_signal", "timeout_exit",
                    "open_at_sample_end", "multi_leg", "return_aggregation",
                    "cost_basis")


def validate_registry(d):
    """Schema errors for the registry's TD-1 declaration, or [] when conformant.

    Called by hub_prereg_forward.load_defs (so the forward runner refuses to measure
    under an undeclared unit) and by tests/test_trade_unit_conformance.py.
    """
    errors = []
    td = (d or {}).get("trade_definition")
    if not isinstance(td, dict):
        return ["registry has no trade_definition block: the gate would fix thresholds "
                "without fixing the unit"]
    if td.get("id") != TRADE_DEFINITION_ID:
        errors.append("trade_definition.id is %r, expected %r"
                      % (td.get("id"), TRADE_DEFINITION_ID))
    if td.get("unit") != TRADE_UNIT:
        errors.append("trade_definition.unit is %r, expected %r"
                      % (td.get("unit"), TRADE_UNIT))
    for clause in REQUIRED_CLAUSES:
        if not str(td.get(clause) or "").strip():
            errors.append("trade_definition.%s is missing: TD-1 must state it" % clause)
    promo = str((d or {}).get("promotion_rule") or "")
    if TRADE_DEFINITION_ID not in promo:
        errors.append("promotion_rule does not name %s" % TRADE_DEFINITION_ID)
    for word, why in (("round trip", "the unit"), ("timeout", "clause 2"),
                      ("censored", "clause 3"), ("n_legs", "clause 4"),
                      ("compounded", "clause 5 (return aggregation)")):
        if word not in promo:
            errors.append("promotion_rule does not state %s (%s)" % (why, word))
    for t in (d or {}).get("tests") or []:
        got = t.get("trade_definition")
        if got != TRADE_DEFINITION_ID:
            errors.append("test %s carries trade_definition=%r, expected %r"
                          % (t.get("id"), got, TRADE_DEFINITION_ID))
    conf = td.get("conformance")
    if not isinstance(conf, dict) or not conf.get("cases"):
        errors.append("trade_definition.conformance has no pinned cases: a second "
                      "implementation could diverge from the pinned n silently")
    else:
        for c in conf["cases"]:
            for k in ("n_round_trips", "n_legs"):
                if not isinstance(c.get(k), int):
                    errors.append("conformance case %s pins no integer %s"
                                  % (c.get("id"), k))
            if not isinstance(c.get("false_counts"), dict) or not c["false_counts"]:
                errors.append("conformance case %s pins no false count, so the test "
                              "cannot show it would catch a different reading"
                              % (c.get("id")))
    return errors
