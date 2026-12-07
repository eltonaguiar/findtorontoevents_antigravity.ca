#!/usr/bin/env python3
"""One declared cost per row, applied to every trade before any statistic reads it.

Why this module exists
----------------------
The hub recomputes every published statistic (n, mean net %, t, PF, win rate, the
IS/OOS means, the gated holdout, the annualised figure) from per-trade
``net_pct`` values. Those values are emitted by each row's own engine, at that
engine's own cost assumption - 0 bps on one row, 8 on another, 20 on a third -
while the row declares ``cost_bps_rt`` on the hub. Nothing tied the two together,
so a declaration was routinely not the cost the evidence was measured at:

    27 rows on the 2026-12-07 board published statistics on a basis their own
    declaration contradicted (docs/review_2026-12-07/COST_BASIS_RESTATEMENT.md in
    eltonaguiar/antigravity_review_Nov192026). One of them, E1-MIMO, had applied
    a cost to only 45 of its 169 trades.

``tools/cost_gate_validation.py`` answers "what cost does this row declare?" and
``tools/cost_readers.py`` makes a missing declaration loud. Neither answers "is
the declaration the basis of the numbers?". This module does, at the single point
where the statistics are minted: ``strategy_hub.reclassify_from_trades()``.

The rule
--------
R1  basis = max(declared cost_bps_rt, cost the ledger was actually emitted at).
R2  net_pct = gross_pct - basis/100 on EVERY trade. Never a subset.
R3  measured above declared: the declaration is corrected UP to the measurement
    and the evidence keeps its numbers. Lowering the reported cost back to the
    declaration would make the row look better than the evidence measured it.
R4  declared above measured: the evidence is repriced at the declaration
    (stricter). A declared cost is never lowered to match an applied one.

So a published figure is never better than the measurement, and a declared cost
never moves down. ``max()`` makes that a one-line invariant, and
``tools/check_cost_basis.py`` fails the build when a row publishes a statistic
its declaration contradicts.

A row whose ledger carries no ``gross_pct`` cannot be measured at all: the cost it
was emitted at is unknowable from the evidence. That row is NOT silently passed -
it is stamped ``status: not_restatable_from_ledger`` with the reason, and the
check reports it as unverifiable rather than verified.

Nothing here decides a cost the gate would reject, and nothing here reads a
missing cost as zero: the declaration always comes from
``cost_gate_validation.resolve_row_cost``, which raises ``MissingCostError``.
"""
from __future__ import annotations

import math
import statistics

from tools.cost_gate_validation import MissingCostError, resolve_row_cost

#: A basis contradiction is a whole-basis-point-scale difference. Rows whose
#: gross_pct was reconstructed from prices sit up to ~0.6 bps away from the cost
#: their net_pct carries (rounding of two independently rounded columns), so the
#: identity test allows 1 bp and reports the magnitude it saw.
DECLARED_COST_IDENTITY_TOL_BPS = 1.0

STATUS_RESTATED = "restated_at_declared_cost"
STATUS_ALREADY = "already_at_declared"
STATUS_CORRECTED = "declaration_corrected"
STATUS_UNRESTATABLE = "not_restatable_from_ledger"


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def measure_applied(trades):
    """(applied_bps, source, complete) for one row's trades.

    ``gross_pct - net_pct`` is the cost the engine actually charged. It cannot be
    fooled by a wrong ``cost_bps_rt`` stamp on the trade (the defect that made the
    first audit of this class count seven innocent rows), and it is exact when
    every trade carries gross_pct. When any trade does not, the applied cost is
    unknowable and ``complete`` is False.
    """
    trades = [t for t in (trades or []) if isinstance(t, dict)]
    if not trades:
        return None, "no trades", False
    if any(not _num(t.get("gross_pct")) or not _num(t.get("net_pct")) for t in trades):
        return None, ("gross_pct absent on %d/%d trades - the applied cost is not measurable"
                      % (sum(1 for t in trades if not _num(t.get("gross_pct"))), len(trades))), False
    diffs = [(t["gross_pct"] - t["net_pct"]) * 100.0 for t in trades]
    spread = max(diffs) - min(diffs)
    source = ("gross_pct - net_pct, uniform on %d/%d trades" % (len(trades), len(trades))
              if spread <= 0.02 else
              "gross_pct - net_pct, mixed emission (spread %.2f bps over %d trades)"
              % (spread, len(trades)))
    return round(statistics.mean(diffs), 4), source, True


def basis_of(declared, applied):
    """R1. A float, or the declared figure when the applied cost is unknowable."""
    if applied is None:
        return float(declared)
    return max(float(declared), float(applied))


def _stamp(basis_bps):
    """The cost as it belongs on a trade: an int when it is a whole figure.

    The ledgers stamp ``cost_bps_rt`` as an int (6, 20) and re-serialising it as
    6.0 rewrites every line of a 106k-trade ledger for no reason. The same figure
    in a different type is the same declaration.
    """
    return int(basis_bps) if float(basis_bps).is_integer() else float(basis_bps)


def restate(trades, basis_bps):
    """R2: net = gross - basis/100 on every trade. Returns new dicts."""
    stamp = _stamp(basis_bps)
    out = []
    for t in trades or []:
        if not isinstance(t, dict):
            out.append(t)
            continue
        w = dict(t)
        if _num(t.get("gross_pct")):
            w["net_pct"] = round(t["gross_pct"] - basis_bps / 100.0, 4)
        if t.get("cost_bps_rt") != stamp:
            w["cost_bps_rt"] = stamp
        out.append(w)
    return out


def restate_row(trades, row, *, source="strategies_hub.json", existing=None):
    """Restate one row's trades at its declared cost. Returns (trades, record).

    ``existing`` is the row's previous ``evidence.cost_basis`` block, when it has
    one. It makes the call idempotent: a second render reads the adjudicated basis
    back instead of re-measuring the already-restated values and concluding the
    declaration needs correcting again.

    Raises :class:`MissingCostError` when the row declares no cost - an undeclared
    row must not be published as if it were measured at zero.
    """
    trades = [t for t in (trades or []) if isinstance(t, dict)]
    declared, provenance = resolve_row_cost(row, source=source)
    existing = existing if isinstance(existing, dict) else {}

    applied, applied_source, complete = measure_applied(trades)
    basis = basis_of(declared, applied)
    preserved = False
    if (existing.get("basis_bps_rt") is not None
            and existing.get("measured_applied_bps") is not None
            and abs(float(existing["basis_bps_rt"])
                    - basis_of(existing.get("declared_bps_rt", declared),
                               existing["measured_applied_bps"])) < 1e-9):
        # already adjudicated in this render (or a previous one)
        declared = float(existing.get("declared_bps_rt", declared))
        applied = float(existing["measured_applied_bps"])
        applied_source = existing.get("applied_source") or applied_source
        complete = bool(existing.get("gross_available", complete))
        basis = float(existing["basis_bps_rt"])
        preserved = True

    if not complete:
        status = STATUS_UNRESTATABLE
    elif abs(basis - applied) < 1e-9 and abs(declared - applied) < 1e-9:
        status = STATUS_ALREADY
    elif basis > declared + 1e-9:
        status = STATUS_CORRECTED
    else:
        status = STATUS_RESTATED

    restated = trades if preserved else restate(trades, basis)
    if preserved:
        restated = [dict(t, cost_bps_rt=_stamp(basis)) if isinstance(t, dict)
                    and t.get("cost_bps_rt") != _stamp(basis) else t for t in restated]
    if not complete and not preserved:
        # keep the evidence exactly as emitted; stamp only the disclosure
        restated = [dict(t, cost_bps_rt=t.get("cost_bps_rt")) if isinstance(t, dict) else t
                    for t in restated]

    record = {
        "basis_bps_rt": basis,
        "declared_bps_rt": declared,
        "declared_from": provenance,
        "measured_applied_bps": applied,
        "applied_source": applied_source,
        "status": status,
        "gross_available": bool(complete),
        "restatement": ("net_pct = gross_pct - %g/100 on every trade (%d trades)"
                        % (basis, len(trades))),
    }
    if not complete:
        record["not_restatable_reason"] = applied_source
        record["checked_by"] = "tools/check_cost_basis.py --check"
    return restated, record


def audit_rows(rows, *, source="strategies_hub.json"):
    """(records, violations) for every row that carries a trade list.

    A violation is a row that publishes statistics while its declaration is not
    the basis of its evidence and no disclosure says so. Undeclared rows raise;
    the caller decides whether that fails (a gate) or is rendered (a page).
    """
    records, violations = [], []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        trades = (row.get("evidence") or {}).get("trades") or []
        if not trades:
            continue
        declared, _prov = resolve_row_cost(row, source=source)
        applied, applied_source, complete = measure_applied(trades)
        if not complete:
            records.append({"id": row.get("id"), "status": STATUS_UNRESTATABLE,
                            "declared_bps_rt": declared, "reason": applied_source})
            continue
        basis = basis_of(declared, applied)
        worst = max(abs((t["gross_pct"] - basis / 100.0) - t["net_pct"]) * 100.0
                    for t in trades if _num(t.get("gross_pct")))
        rec = {"id": row.get("id"), "declared_bps_rt": declared,
               "measured_applied_bps": applied, "basis_bps_rt": basis,
               "max_trade_offset_bps": round(worst, 4),
               "status": STATUS_ALREADY if abs(basis - declared) < 1e-9 else STATUS_RESTATED}
        records.append(rec)
        if abs(declared - applied) > DECLARED_COST_IDENTITY_TOL_BPS:
            violations.append(rec)
    return records, violations
