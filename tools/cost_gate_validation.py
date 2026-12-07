#!/usr/bin/env python3
"""Explicit-cost validation for strategy rows entering a cost gate.

Why this exists
---------------
A cost gate reprices a row's trades at some multiple of the cost the row was
charged. That computation is only meaningful if the cost is *stated*. When a
row's ``cost_bps_rt`` is null (or absent, or a non-number) and the gate reads it
as zero, the gate cannot fail: a "free" strategy always survives a 2x-cost
stress test, and the gate silently becomes a no-op. This module is the single
place that converts a row's declared cost into basis points, and it raises
:class:`MissingCostError` instead of ever inventing a zero.

Resolution order (every step must be an explicit numeric declaration)
--------------------------------------------------------------------
1. ``row["cost_bps_rt"]``            -- the hub row field (JSON: numbers only)
2. ``row["evidence"]["cost_bps_rt"]`` -- the same field inside the evidence block
3. every trade's ``cost_bps_rt``      -- per-trade stamp; only used when *every*
   trade in the row carries a numeric cost (CSV strings are accepted here
   because trade_log.csv is text)

A level that *declares* the field but declares it null is recorded and the next
level is tried; it is never treated as zero. If no level yields a numeric cost,
the row is rejected with a message naming the file, the strategy id and the
field, e.g.::

    strategies_hub.json: FU_MULTI_TREND has null cost_bps_rt; explicit
    class-appropriate cost is required

Values rejected outright: null/None, blank strings, booleans, JSON strings
(``"20"`` is a contract violation on a numeric field, so it is rejected at the
row level), NaN/Infinity, and negative costs.

This module deliberately contains no ``or 0`` and no ``.get(field, 0)``.
"""
from __future__ import annotations

import math

COST_FIELD = "cost_bps_rt"
DEFAULT_SOURCE = "strategies_hub.json"

# Verb used in the error message for each rejection reason.
_REASON_VERB = {
    "null": "has null",
    "absent": "is missing",
    "non-numeric": "has non-numeric",
    "non-finite": "has non-finite",
    "negative": "has negative",
}


class MissingCostError(ValueError):
    """A row reached a cost gate without an explicit numeric cost.

    Carries the offending strategy id, field, source and reason so a caller can
    report the row without re-parsing the message. Subclasses ValueError so a
    gate can catch it alongside other bad-input errors while still failing loudly.
    """

    def __init__(self, row_id, field=COST_FIELD, source=DEFAULT_SOURCE,
                 reason="absent", value=None, where=None):
        self.row_id = row_id
        self.field = field
        self.source = source
        self.reason = reason
        self.value = value
        self.where = where
        verb = _REASON_VERB.get(reason, "has invalid")
        msg = "%s: %s %s %s" % (source, row_id, verb, field)
        if reason in ("non-numeric", "non-finite", "negative"):
            msg += " (%r)" % (value,)
        msg += "; explicit class-appropriate cost is required"
        super().__init__(msg)


def _row_id(row):
    rid = row.get("id") or row.get("strategy_id") or row.get("row_id")
    return str(rid) if rid not in (None, "") else "<unnamed row>"


def _classify(value, allow_numeric_string=False):
    """Return (float, None) for a usable cost, else (None, rejection reason)."""
    if value is None:
        return None, "null"
    if isinstance(value, bool):          # bool is an int subclass; never a cost
        return None, "non-numeric"
    if isinstance(value, (int, float)):
        if not math.isfinite(value):
            return None, "non-finite"
        if value < 0:
            return None, "negative"
        return float(value), None
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None, "null"          # blank string == an empty declaration
        if not allow_numeric_string:
            return None, "non-numeric"   # JSON field must be a number, not "20"
        try:
            num = float(text)
        except ValueError:
            return None, "non-numeric"
        if not math.isfinite(num):
            return None, "non-finite"
        if num < 0:
            return None, "negative"
        return num, None
    return None, "non-numeric"


def resolve_row_cost(row, *, source=DEFAULT_SOURCE):
    """Resolve one row's round-trip cost in bps.

    Returns ``(cost_bps, provenance)``. ``provenance`` names the level the number
    came from (``row.cost_bps_rt``, ``evidence.cost_bps_rt`` or
    ``per-trade cost_bps_rt (mean of N)``) so a gate can print it and a missing
    row-level field stays visible instead of being silently filled in.

    Raises MissingCostError when no level declares a numeric cost. Never returns
    a default.
    """
    if not isinstance(row, dict):
        raise MissingCostError("<unnamed row>", source=source, reason="absent")

    row_reason = ev_reason = None           # kept for the error message
    for where, holder in (("row", row), ("evidence", row.get("evidence") or {})):
        if not isinstance(holder, dict):
            continue
        if COST_FIELD not in holder:
            if where == "row":
                row_reason = ("row", "absent", None)
            else:
                ev_reason = ("evidence", "absent", None)
            continue
        value, why = _classify(holder[COST_FIELD], allow_numeric_string=False)
        if why:
            if where == "row":
                row_reason = ("row", why, holder[COST_FIELD])
            else:
                ev_reason = ("evidence", why, holder[COST_FIELD])
            continue
        return value, "%s.%s" % (where, COST_FIELD)

    trades = (row.get("evidence") or {}).get("trades") or []
    per_trade, bad = [], None
    for i, trade in enumerate(trades):
        if not isinstance(trade, dict):
            bad = (i, "absent", None)
            break
        value, why = _classify(trade.get(COST_FIELD), allow_numeric_string=True)
        if why:
            bad = (i, why, trade.get(COST_FIELD))
            break
        per_trade.append(value)
    if per_trade and bad is None:
        return (sum(per_trade) / len(per_trade),
                "per-trade %s (mean of %d)" % (COST_FIELD, len(per_trade)))

    # Report the most specific rejection: a level that DECLARED the field and
    # declared it wrong is more informative than a level that never had it.
    candidates = [c for c in (row_reason, ev_reason) if c is not None]
    where, why, value = ("row", "absent", None)
    for cand in candidates:
        if cand[1] != "absent":
            where, why, value = cand
            break
    else:
        if candidates:
            where, why, value = candidates[0]
        if bad is not None and why == "absent":
            # No level declared the field at all; the closest actionable answer
            # is the trade that was stamped badly.
            where, why, value = "trade[%d]" % bad[0], bad[1], bad[2]
    raise MissingCostError(_row_id(row), source=source, reason=why,
                           value=value, where=where)


def cost_for_trade(trade, index, *, row_cost, row_id="<unnamed row>",
                   source=DEFAULT_SOURCE):
    """The cost to charge for one trade in a gate's repricing loop.

    A trade that stamps its own ``cost_bps_rt`` uses it. A trade that does not
    falls back to the row's explicit cost (``row_cost``, already resolved by
    :func:`resolve_row_cost`). If neither exists, this raises rather than
    charging zero -- that is the whole point of the module.
    """
    if isinstance(trade, dict):
        value, why = _classify(trade.get(COST_FIELD), allow_numeric_string=True)
        if why is None:
            return value
        if COST_FIELD in trade and trade.get(COST_FIELD) not in (None, ""):
            raise MissingCostError(row_id, source=source, reason=why,
                                   value=trade.get(COST_FIELD),
                                   where="trade[%d]" % index)
    if row_cost is None:
        raise MissingCostError(row_id, source=source, reason="absent",
                               where="trade[%d]" % index)
    return row_cost
