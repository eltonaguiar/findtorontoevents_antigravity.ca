#!/usr/bin/env python3
"""Reader-side handling for a row's declared round-trip cost.

Why this exists
---------------
``tools/cost_gate_validation.py`` is the single place that decides whether a row
declares a cost: :func:`resolve_row_cost` returns a number or raises
:class:`MissingCostError`, and it never invents a zero. That decision is only
worth anything if the other readers honour it. Each of them used to write
``row.get("cost_bps_rt") or 0``, which turns an unpriced row into a *free*
strategy inside every number that reader publishes -- a forward mark, a
reconciled CSV, a paper close, a submission ledger.

This module gives those readers one shared way to do the honest thing:

* resolve the cost through the gate's resolver (never a second convention);
* when it cannot be resolved, stamp the record ``COST_UNDECLARED`` with the
  resolver's message and keep it out of the cost-derived number;
* on a display path, print ``Unavailable`` -- the same word ``docs/audit.js``
  uses for a non-finite value -- instead of a plausible-looking ``0.0 bps``.

Nothing here coerces a missing cost to zero, and nothing here decides a cost the
gate would reject.
"""
from __future__ import annotations

import math

from tools.cost_gate_validation import MissingCostError, resolve_row_cost

COST_UNDECLARED = "COST_UNDECLARED"
UNAVAILABLE = "Unavailable"
STATUS_KEY = "cost_status"
REASON_KEY = "cost_undeclared_reason"


def resolve_cost(record, *, source, row_id=None):
    """The record's declared cost in bps, or :class:`MissingCostError`.

    Same resolver the gate uses. ``row_id`` only fills in the name for the error
    message when the record carries none (book legs name their theory, not
    themselves, so the caller passes it).
    """
    if not isinstance(record, dict):
        raise MissingCostError(row_id or "<unnamed row>", source=source,
                               reason="absent", where="record")
    named = record
    if row_id is not None:
        has_id = any(record.get(k) not in (None, "") for k in ("id", "strategy_id", "row_id"))
        if not has_id:
            named = dict(record, id=row_id)
    return resolve_row_cost(named, source=source)


def net_after_cost(gross_pct, cost_bps, *, row_id, source, where="mark"):
    """Gross percent minus the declared round-trip cost, in percentage points.

    Raises instead of subtracting an assumed zero: an unpriced row has no net
    number, and printing its gross as net understates every downstream average.
    """
    if cost_bps is None:
        raise MissingCostError(row_id, source=source, reason="absent", where=where)
    return gross_pct - cost_bps / 100.0


def mark_undeclared(record, error, *, status_key=STATUS_KEY, reason_key=REASON_KEY):
    """Stamp a record so the missing cost is visible where its numbers are read."""
    record[status_key] = COST_UNDECLARED
    record[reason_key] = str(error)
    return record


def clear_undeclared(record, *, status_key=STATUS_KEY, reason_key=REASON_KEY):
    """Drop a stale marker after a cost is declared (the backfill's job, not ours)."""
    record.pop(status_key, None)
    record.pop(reason_key, None)
    return record


def cost_display(cost_bps, *, unit=" bps", fmt="%.1f"):
    """A cost for a page: the number, or ``Unavailable`` -- never a stand-in zero.

    Non-finite values print ``Unavailable`` for the same reason docs/audit.js
    does: a NaN that survives into a page reads as a measurement.
    """
    if (not isinstance(cost_bps, (int, float)) or isinstance(cost_bps, bool)
            or not math.isfinite(cost_bps)):
        return UNAVAILABLE
    return (fmt % cost_bps) + unit


def zero_coercion_sites(text):
    """Find ``cost_bps_rt`` defaults to zero in a module's source (for the verifier).

    Returns the 1-based line numbers of every ``cost_bps_rt`` read that supplies
    a literal 0 default, e.g. ``.get("cost_bps_rt", 0)`` or
    ``.get("cost_bps_rt") or 0``. Used by ``tools/verify_cost_readers.py`` and by
    the regression test, so a future edit cannot quietly reintroduce one.
    """
    import re

    hits = []
    patterns = (
        re.compile(r"""\.get\(\s*["']cost_bps_rt["']\s*,\s*0(?:\.0)?\s*\)"""),
        re.compile(r"""\bcost_bps_rt["']\s*\)\s*or\s*0(?:\.0)?\b"""),
    )
    for i, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("#"):
            continue
        if any(p.search(line) for p in patterns):
            hits.append(i)
    return hits
