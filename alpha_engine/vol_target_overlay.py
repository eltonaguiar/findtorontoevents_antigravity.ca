"""Vol-target sizing overlay — risk control, not alpha.

Consumes a *forecast* of forward realized volatility (bps over the holding
horizon) and scales each pick's notional so that risk per position is roughly
constant:

    w = clip(target_bps / forecast_bps, W_MIN, W_MAX)

This is the production hook for `ml_direction_honest/vol_sizing.py`, whose
out-of-sample result is: forward 6-bar realized vol is predictable
(R² ~ 0.31, Spearman IC ~ 0.62, monotone quintiles) while 4h *direction* is
not. The overlay therefore changes *risk*, never direction or pick selection.

Distinct from:
  * `charter_position_sizer.compute_position_size` — vol-targeted but uses a
    caller-supplied daily vol estimate and hard concentration caps.
  * `slippage_model.vol_targeted_multiplier` — spot vol from Binance klines,
    clamped the same way, used inside the slippage pass.

Pure functions: no network, no file I/O. Feed it forecasts from
`ml_direction_honest/vol_forecast_live.py`.
"""

from __future__ import annotations

from typing import Iterable

# Bounds mirror ml_direction_honest.vol_sizing.W_MIN/W_MAX so a model change
# in one place is visible against the same clamp in the other.
W_MIN = 0.25
W_MAX = 2.0

# Neutral fallback when no forecast exists for a symbol: never adjust.
W_NEUTRAL = 1.0

_FIELDS_USD = ("position_size_usd", "kelly_position_size_usd")
_FIELDS_FRAC = ("kelly_size_pct", "position_size_pct", "notional_pct")


def size_multiplier(
    forecast_bps: float | None,
    target_bps: float | None,
    w_min: float = W_MIN,
    w_max: float = W_MAX,
) -> float:
    """Multiplier that maps an expected vol to the target vol.

    Missing/zero/invalid inputs return 1.0 (neutral) rather than silently
    shrinking a position — a missing forecast must not look like a risk signal.
    """
    try:
        f = float(forecast_bps)  # type: ignore[arg-type]
        t = float(target_bps)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return W_NEUTRAL
    if not (f > 0) or not (t > 0):
        return W_NEUTRAL
    return float(min(w_max, max(w_min, t / f)))


def apply_to_pick(
    pick: dict,
    forecasts: dict[str, float],
    target_bps: float,
    portfolio_value: float,
    base_notional_pct: float = 0.02,
) -> dict:
    """Stamp `vol_overlay` on one pick and scale its notional fields.

    Returns a new dict; the input is not mutated. `base_notional_pct` is only
    used when the pick carries no size field at all, so the report shows a
    concrete before/after instead of a bare multiplier.
    """
    out = dict(pick)
    symbol = str(out.get("symbol", ""))
    forecast = forecasts.get(symbol)
    mult = size_multiplier(forecast, target_bps)

    pre_fields: dict[str, float] = {}
    for f in _FIELDS_USD + _FIELDS_FRAC:
        v = out.get(f)
        if isinstance(v, (int, float)) and v > 0:
            pre_fields[f] = float(v)

    if not pre_fields:
        synthetic = round(portfolio_value * base_notional_pct, 2)
        pre_fields["position_size_usd"] = synthetic
        out["position_size_usd"] = synthetic

    for f, v in pre_fields.items():
        out[f] = round(v * mult, 6)

    out["vol_overlay"] = {
        "symbol": symbol,
        "forecast_bps": None if forecast is None else round(float(forecast), 3),
        "target_bps": round(float(target_bps), 3),
        "multiplier": round(mult, 4),
        "applied": forecast is not None,
        "pre": {f: round(v, 6) for f, v in pre_fields.items()},
        "post": {f: out[f] for f in pre_fields},
    }
    return out


def apply_to_picks(
    picks: Iterable[dict],
    forecasts: dict[str, float],
    target_bps: float,
    portfolio_value: float,
    base_notional_pct: float = 0.02,
) -> list[dict]:
    """Overlay a whole book. Symbols without a forecast stay at 1.0x."""
    return [
        apply_to_pick(p, forecasts, target_bps, portfolio_value, base_notional_pct)
        for p in picks
    ]


def summarize(overlaid: list[dict]) -> dict:
    """Aggregate coverage and size impact for reporting."""
    total = len(overlaid)
    hit = [p for p in overlaid if p.get("vol_overlay", {}).get("applied")]
    mults = [p["vol_overlay"]["multiplier"] for p in hit]
    pre = [sum(p["vol_overlay"]["pre"].values()) for p in hit]
    post = [sum(p["vol_overlay"]["post"].values()) for p in hit]
    shrink = sum(1 for m in mults if m < 1.0)
    grow = sum(1 for m in mults if m > 1.0)
    return {
        "n_picks": total,
        "n_with_forecast": len(hit),
        "coverage_pct": round(100.0 * len(hit) / total, 2) if total else 0.0,
        "n_shrunk": shrink,
        "n_grown": grow,
        "n_unchanged": len(hit) - shrink - grow,
        "multiplier_min": round(min(mults), 4) if mults else None,
        "multiplier_max": round(max(mults), 4) if mults else None,
        "multiplier_mean": round(sum(mults) / len(mults), 4) if mults else None,
        "notional_pre_sum": round(sum(pre), 2),
        "notional_post_sum": round(sum(post), 2),
    }
