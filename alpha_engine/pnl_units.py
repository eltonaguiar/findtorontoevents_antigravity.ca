"""Unit handling for ``pnl_pct`` values in Alpha Engine ledgers.

Why this module exists
------------------------
``pnl_pct`` has been written in two different units across the Alpha Engine:

* **fraction** — ``0.03 == +3%``. This is what the core engine has always
  used: ``outcome_resolver.compute_pnl`` / ``resolve_single_pick``,
  ``forward_validator.validate_picks``, ``database.close_pick`` (SQLite
  ``picks.pnl_pct``), ``charter_slippage``, and the SQLite export in
  ``scanner.py``.
* **percent** — ``3.0 == +3%``. Raw ``rapid_fire_data/pick_tracker.py`` rows,
  ``active_picks_sync.compute_verdict``, ``universal_price_enricher`` and
  ``force_close_breached`` used percent.

``alpha_engine/data/closed_picks.json`` is the alpha-engine closed ledger and
its canonical unit is a **FRACTION**. Merges from the percent-producing
sources (rapid_fire, dashboard_payload, active_picks_sync) must be converted
to a fraction before they are written. Readers must be able to consume legacy
mixed-unit rows.

How units are detected
------------------------
When a row carries an entry price and an exit price, the direction-aware
price-implied return is the ground truth:

    (exit - entry) / entry          for LONG / BUY
    (entry - exit) / entry          for SHORT / SELL

The stored value is compared against ``implied`` (fraction) and
``implied * 100`` (percent), and whichever magnitude is closer wins. This
handles small percent values (``0.5`` = 0.5%) and small fraction values
(``0.005`` = 0.5%) that a ``abs(v) > 1`` heuristic cannot tell apart, and it
still identifies a fraction row whose sign disagrees with its prices.

Only when prices are unusable does it fall back to ``abs(v) > 1.0 -> percent``
and then to the caller-provided default. The stored sign is always preserved
(``to_fraction`` / ``to_percent`` never flip a sign).

Ledger conventions
--------------------
=====================  ==========================================
Ledger / file        Unit
=====================  ==========================================
alpha_engine/data/closed_picks.json   fraction (canonical)
alpha_engine/data/active_picks.json   mixed (engine rows fraction,
                                        enricher rows percent)
rapid_fire_data/*.json                percent
KIMI_RISEOFTHECLAW/data/closed_picks.json  mixed (not in scope)
battleground/data/closed_picks.json   mixed (not in scope)
MySQL ``trading_picks.pnl_pct``       percent
MySQL ``at_pick_outcomes.pnl_pct``    percent
audit_trail/dashboard_payload.json    percent
=====================  ==========================================
"""
from __future__ import annotations

import math
from typing import Any, Optional

FRACTION = "fraction"
PERCENT = "percent"

# Relative/absolute tolerance when deciding which unit matches the prices.
# Stored values are rounded (often to 4-6 decimals), so exact equality is not
# expected; 0.02 * |scale| + 0.006 covers rounding at both scales.
_ABS_TOL = 0.006
_REL_TOL = 0.02


def _as_number(value: Any) -> Optional[float]:
    """Return a finite float for numeric values, else None (bools excluded)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    f = float(value)
    if not math.isfinite(f):
        return None
    return f


def implied_return(pick: dict) -> Optional[float]:
    """Direction-aware return implied by entry/exit prices, as a fraction.

    Returns ``None`` when either price is missing or non-positive.
    """
    if not isinstance(pick, dict):
        return None
    entry = _as_number(pick.get("entry_price"))
    exit_price = _as_number(
        pick.get("exit_price")
        if pick.get("exit_price") is not None
        else pick.get("close_price", pick.get("exitPrice"))
    )
    if entry is None or exit_price is None or entry <= 0 or exit_price <= 0:
        return None
    direction = str(
        pick.get("direction")
        or pick.get("signal_type")
        or pick.get("side")
        or ""
    ).upper()
    if direction in ("SHORT", "SELL"):
        return (entry - exit_price) / entry
    return (exit_price - entry) / entry


def infer_unit(pick: dict, default: str = FRACTION) -> str:
    """Infer the unit of ``pick["pnl_pct"]``.

    Order of evidence:
      1. price-implied return (direction-aware) when prices are present;
      2. ``abs(value) > 1.0`` -> percent (a fraction >1 would be a >100% move,
         only possible for a few crypto/FX trades and then prices decide);
      3. ``default``.
    """
    if not isinstance(pick, dict):
        return default
    value = _as_number(pick.get("pnl_pct"))
    if value is None:
        return default

    implied = implied_return(pick)
    if implied is not None and abs(implied) > 1e-12:
        frac_mag = abs(implied)
        pct_mag = frac_mag * 100.0
        v_mag = abs(value)
        err_frac = abs(v_mag - frac_mag)
        err_pct = abs(v_mag - pct_mag)
        # Only trust the price evidence when the value is reasonably close to
        # one of the two candidates (it may be rounded, or the sign flipped).
        tol_frac = max(_ABS_TOL, _REL_TOL * frac_mag)
        tol_pct = max(_ABS_TOL, _REL_TOL * pct_mag)
        if err_frac <= tol_frac and err_frac <= err_pct:
            return FRACTION
        if err_pct <= tol_pct and err_pct < err_frac:
            return PERCENT
        # Value outside both tolerances: still pick the closer magnitude when
        # it is clearly closer, else fall through to the magnitude heuristic.
        if min(err_frac, err_pct) <= max(tol_frac, tol_pct) * 2:
            return FRACTION if err_frac <= err_pct else PERCENT

    if abs(value) > 1.0:
        return PERCENT
    return default


def to_fraction(pick: Any, default: str = FRACTION) -> Optional[float]:
    """Return ``pick["pnl_pct"]`` as a fraction (``0.03 == 3%``).

    Returns ``None`` when the value is missing or non-numeric. The stored sign
    is preserved; use :func:`implied_return` for the price-derived sign.
    """
    if not isinstance(pick, dict):
        return None
    value = _as_number(pick.get("pnl_pct"))
    if value is None:
        return None
    unit = infer_unit(pick, default=default)
    return value / 100.0 if unit == PERCENT else value


def to_percent(pick: Any, default: str = PERCENT) -> Optional[float]:
    """Return ``pick["pnl_pct"]`` as a percent (``3.0 == 3%``).

    Returns ``None`` when the value is missing or non-numeric. The stored sign
    is preserved.
    """
    if not isinstance(pick, dict):
        return None
    value = _as_number(pick.get("pnl_pct"))
    if value is None:
        return None
    unit = infer_unit(pick, default=default)
    return value if unit == PERCENT else value * 100.0


def to_fraction_value(value: Any, pick: dict, default: str = FRACTION) -> Optional[float]:
    """Like :func:`to_fraction` but for an explicit value (not ``pick["pnl_pct"]``).

    Unit evidence comes from ``pick``'s prices; the value itself is converted.
    Useful for transition dicts or rows where the pnl was read from another
    key before conversion.
    """
    v = _as_number(value)
    if v is None:
        return None
    probe = dict(pick) if isinstance(pick, dict) else {}
    probe["pnl_pct"] = v
    unit = infer_unit(probe, default=default)
    return v / 100.0 if unit == PERCENT else v


def normalize_pick(pick: dict, target: str = FRACTION, default: str = FRACTION) -> bool:
    """Normalize ``pick["pnl_pct"]`` in place to ``target`` unit.

    Returns True when the value changed (so callers can set a ``dirty`` flag).
    Non-numeric values are left untouched.
    """
    if not isinstance(pick, dict):
        return False
    value = _as_number(pick.get("pnl_pct"))
    if value is None:
        return False
    unit = infer_unit(pick, default=default)
    if unit == target:
        return False
    if target == FRACTION:
        new_value = value / 100.0
    elif target == PERCENT:
        new_value = value * 100.0
    else:
        raise ValueError(f"unknown pnl_pct unit: {target!r}")
    pick["pnl_pct"] = round(new_value, 6)
    return True


def normalize_picks(picks: list, target: str = FRACTION,
                     default: str = FRACTION) -> int:
    """Normalize every pick in ``picks`` in place. Returns count changed."""
    changed = 0
    for pick in picks or []:
        if normalize_pick(pick, target=target, default=default):
            changed += 1
    return changed
